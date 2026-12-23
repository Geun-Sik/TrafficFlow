from pathlib import Path
from datetime import datetime
from fastapi import FastAPI, Query, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.gzip import GZipMiddleware
from psycopg2.extras import RealDictCursor
from app.db import connect
import json
app=FastAPI(title="TrafficFlow")
app.add_middleware(GZipMiddleware, minimum_size=1000)
ROOT=Path("/srv/frontend")
@app.get("/")
def home(): return FileResponse(ROOT/"index.html")
@app.get("/api/meta")
def meta():
    with connect() as c,c.cursor(cursor_factory=RealDictCursor) as q:
        q.execute("SELECT count(*) AS links,count(DISTINCT road_no) AS routes FROM silver.road"); geom=q.fetchone()
        q.execute("SELECT road_no, mode() WITHIN GROUP (ORDER BY road_name) AS name,count(*) AS links FROM silver.road GROUP BY road_no ORDER BY road_no::integer"); routes=q.fetchall()
        q.execute("SELECT source,observed_at,count(*) AS links,round(avg(speed)::numeric,1)::float AS avg_speed, count(*) FILTER(WHERE speed<40) AS congested FROM silver.speed WHERE source='archive' OR observed_at >= now()-interval '24 hours' GROUP BY source,observed_at ORDER BY observed_at")
        times=q.fetchall()
        q.execute("SELECT source,status,retrieved_at,total,accepted,unmatched,rejected,raw_name FROM audit.ingestion ORDER BY id DESC LIMIT 10")
        return {"geometry":geom,"routes":routes,"times":times,"audit":q.fetchall(),"source":"ITS National Transport Information Center"}
@app.get("/api/map")
def map_data(west:float=Query(124,ge=120,le=133),south:float=Query(33,ge=30,le=44),east:float=Query(132,ge=120,le=133),north:float=Query(39,ge=30,le=44),zoom:int=Query(7,ge=4,le=20),route:str=Query("",max_length=10),source:str=Query("archive",pattern="^(archive|live)$"),ts:datetime|None=None):
    if west>=east or south>=north: raise HTTPException(400,"Invalid bounds")
    simplify=0.004 if zoom<8 else 0.0009 if zoom<11 else 0.00015
    with connect() as c,c.cursor(cursor_factory=RealDictCursor) as q:
        if ts is None:
            q.execute("SELECT max(observed_at) AS ts FROM silver.speed WHERE source=%s",(source,)); ts=q.fetchone()["ts"]
        q.execute("""SELECT r.link_id,r.road_name,r.road_no,r.length_m,s.speed,s.travel_time,
          ST_AsGeoJSON(ST_SimplifyPreserveTopology(r.geom,%s),5)::json geom
          FROM silver.road r LEFT JOIN silver.speed s ON r.link_id=s.link_id AND s.source=%s AND s.observed_at=%s
          WHERE r.geom && ST_MakeEnvelope(%s,%s,%s,%s,4326) AND (%s='' OR r.road_no=%s)
          ORDER BY r.length_m DESC,r.link_id LIMIT 35001""",(simplify,source,ts,west,south,east,north,route,route))
        result=q.fetchall()
        truncated=len(result)>35000
        features=[{"type":"Feature","geometry":r.pop("geom"),"properties":r} for r in result[:35000]]
        return {"type":"FeatureCollection","features":features,"observed_at":ts,"source":source,"truncated":truncated}
@app.get("/api/history/{link_id}")
def history(link_id:str,source:str=Query("archive",pattern="^(archive|live)$")):
    if not link_id.isdigit() or len(link_id)>16: raise HTTPException(400,"Invalid link")
    with connect() as c,c.cursor(cursor_factory=RealDictCursor) as q:
        q.execute("SELECT observed_at,speed,travel_time FROM silver.speed WHERE link_id=%s AND source=%s ORDER BY observed_at DESC LIMIT 288",(link_id,source))
        return list(reversed(q.fetchall()))
app.mount("/assets",StaticFiles(directory=ROOT),name="assets")
