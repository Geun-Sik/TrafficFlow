"""Nationwide HTTPS request using the documented all-roads scope; accept only official highway IDs."""
import os, gzip, hashlib, json, time
from pathlib import Path
from datetime import datetime,timezone
import xml.etree.ElementTree as ET
import requests
from app.db import connect
from app.pipeline import publish
ENDPOINT="https://openapi.its.go.kr:9443/newTrafficInfo"
def collect_national():
    key=os.environ.get("ITS_API_KEY")
    if not key:raise RuntimeError("ITS API key missing")
    raw=Path("/srv/data/raw/live");raw.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path=raw/(stamp+"-national.xml.gz");total_bytes=0; digest=hashlib.sha256()
    try:
        with requests.get(ENDPOINT,params={"apiKey":key,"type":"all","minX":"124","maxX":"132","minY":"32","maxY":"40","getType":"xml"},stream=True,timeout=(10,120)) as res:
            res.raise_for_status()
            with gzip.open(path,"wb",compresslevel=3) as f:
                for chunk in res.iter_content(1024*1024):
                    total_bytes+=len(chunk)
                    if total_bytes>512*1024*1024:raise ValueError("Response size limit exceeded")
                    digest.update(chunk); f.write(chunk)
    except requests.RequestException as exc:
        raise RuntimeError("ITS nationwide request failed: "+type(exc).__name__) from None
    with connect() as conn,conn.cursor() as cur:
        cur.execute("SELECT link_id FROM silver.road"); valid={r[0] for r in cur}
    count=0;items=[];code=None;msg=None;expected=None
    with gzip.open(path,"rb") as f:
        parent=None
        for event,el in ET.iterparse(f,events=("start","end")):
            tag=el.tag.rsplit("}",1)[-1]
            if event=="start":
                if tag=="items":parent=el
                continue
            if tag=="resultCode":code=el.text
            elif tag=="resultMsg":msg=el.text
            elif tag=="totalCount":expected=int(el.text)
            elif tag=="item":
                count+=1
                if el.findtext("linkId") in valid:
                    items.append({c.tag:c.text for c in el})
                if parent is not None:parent.remove(el)
                else:el.clear()
    if code!="0" or expected!=count or not items:
        raise ValueError(f"Nationwide response did not validate: code={code}, message={msg}, expected={expected}, received={count}")
    with connect() as conn:
        result=publish(conn,items,"live",path.name)
        with conn.cursor() as q:
            q.execute("UPDATE audit.ingestion SET total=%s,unmatched=%s,detail=%s WHERE id=(SELECT max(id) FROM audit.ingestion WHERE raw_name=%s)",(count,count-len(items),json.dumps({"scope":"all-roads -> highway rank 101","sha256":digest.hexdigest(),"response_bytes":total_bytes}),path.name))
    result.update(source_total=count,non_highway_or_unmapped=count-len(items),response_bytes=total_bytes,raw_sha256=digest.hexdigest())
    print(json.dumps(result),flush=True)
    return result
if __name__=="__main__":collect_national()
