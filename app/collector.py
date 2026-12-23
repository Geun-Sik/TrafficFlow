"""Collect explicitly configured highway routes from the official ITS API."""
import os,time,json,hashlib,gzip
from pathlib import Path
from datetime import datetime,timezone
import xml.etree.ElementTree as ET
import requests
from app.db import connect
from app.pipeline import publish
ENDPOINT="https://openapi.its.go.kr:9443/newTrafficInfo"

def fetch_route(key,route):
    try:
        res=requests.get(ENDPOINT,params={"apiKey":key,"type":"ex","routeNo":route,"drcType":"all","getType":"xml"},timeout=(10,45))
        res.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError("ITS request failed: "+type(exc).__name__) from None
    payload=res.content
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    root=Path("/srv/data/raw/live");root.mkdir(parents=True,exist_ok=True)
    path=root/(stamp+"-"+route+"-"+hashlib.sha256(payload).hexdigest()[:12]+".xml.gz")
    with gzip.open(path,"wb") as f:f.write(payload)
    doc=ET.fromstring(payload)
    if doc.findtext("./header/resultCode")!="0":
        raise RuntimeError("ITS returned error "+str(doc.findtext("./header/resultMsg"))[:60])
    items=doc.findall("./body/items/item")
    if int(doc.findtext("./body/totalCount","-1"))!=len(items) or not items:raise ValueError("Incomplete or empty response")
    return [{el.tag:el.text for el in item} for item in items],path.name

def collect():
    key=os.environ.get("ITS_API_KEY")
    if not key:raise RuntimeError("ITS_API_KEY is required")
    routes=[r.strip() for r in os.getenv("ITS_ROUTES",os.getenv("ITS_ROUTE","0010")).split(",") if r.strip()]
    ok=[];fail=[]
    for route in routes:
        if not route.isdigit() or len(route)!=4:raise ValueError("Bad route code")
        try:
            records,name=fetch_route(key,route)
            with connect() as conn:
                result=publish(conn,records,"live",name)
            result["route"]=route;ok.append(result)
        except Exception as exc:
            detail=type(exc).__name__+": "+str(exc)[:150]
            fail.append({"route":route,"error":detail})
            with connect() as conn,conn.cursor() as q:
                q.execute("INSERT INTO audit.ingestion(source,status,detail) VALUES ('live','failure',%s)",(route+": "+detail,))
            if "4001" in detail:break
        time.sleep(.3)
    result={"routes_ok":ok,"failures":fail}
    print(json.dumps(result),flush=True)
    if not ok:raise RuntimeError("No route successfully collected")
    return result

if __name__=="__main__":
    if not os.environ.get("ITS_API_KEY"):raise SystemExit("ITS_API_KEY missing")
    while True:
        start=time.monotonic()
        try:collect()
        except Exception as exc:print("collection failed:",type(exc).__name__,str(exc)[:100],flush=True)
        time.sleep(max(1,300-(time.monotonic()-start)))
