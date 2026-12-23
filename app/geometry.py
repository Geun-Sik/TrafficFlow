"""Import official highway link geometry; verify CRS and stage atomically."""
import json,math,shutil
from pathlib import Path
import shapefile
from pyproj import CRS,Transformer
from psycopg2.extras import execute_values
from app.db import connect

def load():
    source=Path("/srv/data/derived/nodelink"); tmp=Path("/tmp/traffic-geometry");tmp.mkdir(exist_ok=True)
    for ext in ("dbf","shp","shx","prj"):
        shutil.copyfile(source/f"MOCT_LINK.{ext}",tmp/f"MOCT_LINK.{ext}")
    r=shapefile.Reader(str(tmp/"MOCT_LINK"),encoding="cp949",encodingErrors="replace")
    transformer=Transformer.from_crs(CRS.from_wkt((tmp/"MOCT_LINK.prj").read_text()),4326,always_xy=True)
    rows=[];seen=set(); invalid=0; highway=0
    for i,rec in enumerate(r.iterRecords(fields=["LINK_ID","ROAD_RANK","ROAD_NO","ROAD_NAME","LENGTH"])):
        v=rec.as_dict()
        if v["ROAD_RANK"]!="101":continue
        highway+=1
        lid=v["LINK_ID"]; name=v["ROAD_NAME"] or "고속도로"; number=v["ROAD_NO"];length=float(v["LENGTH"])
        s=r.shape(i)
        bounds=list(s.parts)+[len(s.points)]
        pts=[transformer.transform(*pt[:2]) for pt in s.points]
        if not pts or any(not (124<=x<=132 and 32<=y<=40) for x,y in pts) or length<=0 or lid in seen:
            invalid+=1;continue
        parts=[pts[a:b] for a,b in zip(bounds,bounds[1:]) if b-a>=2]
        if not parts: invalid+=1;continue
        seen.add(lid)
        geom=json.dumps({"type":"MultiLineString","coordinates":parts},separators=(",",":"))
        rows.append((lid,name,number,length,geom))
    if invalid: raise ValueError(f"{invalid} invalid/duplicate highway links; review before publish")
    if not rows: raise ValueError("No highway records")
    with connect() as conn,conn.cursor() as q:
        execute_values(q,"INSERT INTO silver.road(link_id,road_name,road_no,length_m,geom) VALUES %s ON CONFLICT(link_id) DO UPDATE SET road_name=excluded.road_name,road_no=excluded.road_no,length_m=excluded.length_m,geom=excluded.geom",rows,template="(%s,%s,%s,%s,ST_SetSRID(ST_GeomFromGeoJSON(%s),4326))",page_size=1000)
        q.execute("SELECT count(*),count(DISTINCT road_no),ST_Extent(geom),count(*) FILTER(WHERE NOT ST_IsValid(geom)) FROM silver.road")
        result=q.fetchone()
        if result[3]:raise ValueError("Invalid geometry")
    print(json.dumps(dict(source_records=len(r),highway=highway,loaded=result[0],routes=result[1],bounds=result[2],invalid=result[3])),flush=True)
if __name__=="__main__":load()
