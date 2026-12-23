from datetime import datetime
from zoneinfo import ZoneInfo
import math
from psycopg2.extras import execute_values
KST=ZoneInfo("Asia/Seoul")
def normalize(record):
    lid=str(record["linkId"]).strip()
    t=datetime.strptime(str(record["createdDate"]),"%Y%m%d%H%M%S").replace(tzinfo=KST)
    speed=float(record["speed"])
    travel=float(record["travelTime"]) if record.get("travelTime") not in (None,"") else None
    if not lid.isdigit() or len(lid)!=10 or not math.isfinite(speed) or not 0<=speed<=200 or (travel is not None and (not math.isfinite(travel) or travel<0)):
        raise ValueError("invalid observation")
    return lid,t,speed,travel

def publish(conn,records,source,raw_name):
    with conn.cursor() as cur:
        cur.execute("SELECT link_id FROM silver.road")
        valid={r[0] for r in cur}
        rows={}; rejected=unmatched=total=0
        for record in records:
            total+=1
            try: lid,t,speed,travel=normalize(record)
            except (KeyError,TypeError,ValueError,OverflowError):
                rejected+=1;continue
            if lid not in valid:
                unmatched+=1;continue
            row=(lid,t,source,speed,travel)
            key=(lid,t)
            if key in rows and rows[key]!=row:
                raise ValueError("conflicting duplicate observation")
            rows[key]=row
        if not rows:
            raise ValueError("No matched valid observations; existing data retained")
        execute_values(cur,"INSERT INTO silver.speed(link_id, observed_at, source, speed, travel_time) VALUES %s ON CONFLICT(source,observed_at,link_id) DO UPDATE SET speed=EXCLUDED.speed, travel_time=EXCLUDED.travel_time",list(rows.values()),page_size=3000)
        cur.execute("INSERT INTO audit.ingestion(source,status,raw_name,total,accepted,unmatched,rejected) VALUES (%s,'success',%s,%s,%s,%s,%s)",(source,raw_name,total,len(rows),unmatched,rejected))
    return dict(total=total,accepted=len(rows),unmatched=unmatched,rejected=rejected,duplicates=total-len(rows)-unmatched-rejected)
