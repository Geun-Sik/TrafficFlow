"""Ingest complete one-hour slices from ITS daily ZIP; stream the entire file and verify ZIP CRC.
Source archive may group agencies rather than sorting globally by timestamp.
"""
import argparse,json,re
from pathlib import Path
from zipfile import ZipFile
from psycopg2.extras import execute_values
from app.db import connect
from app.pipeline import normalize

def load(path,hour="07",date="20261222"):
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3])",hour) or not re.fullmatch(r"\d{8}",date):
        raise ValueError("Invalid archive hour/date")
    with connect() as conn,conn.cursor() as cur:
        cur.execute("SELECT link_id FROM silver.road")
        valid={r[0].encode("ascii") for r in cur}
        if not valid:raise ValueError("Load road network first")
        rows={}; conflicts=set(); outside=bad=duplicates=total=0; detected=set(); scanned=0
        prefix=(date+","+hour).encode()
        pattern=re.compile(prefix+rb'[^\n]*')
        with ZipFile(path) as z:
            names=[n for n in z.namelist() if n.lower().endswith(".csv")]
            if len(names)!=1:raise ValueError("Expected one CSV")
            with z.open(names[0]) as f:
                header=f.readline().decode("utf-8-sig").strip()
                if header!="CREATDE,CREATHM,LINKID,ROADINSTTCD,PASNGSPED,PASNGTIME":raise ValueError("Unexpected header "+header)
                tail=b""
                while block:=f.read(16*1024*1024):
                    scanned+=len(block)
                    data=tail+block
                    pos=data.rfind(b"\n")
                    if pos<0:raise ValueError("Unexpected line length")
                    tail=data[pos+1:];data=data[:pos+1]
                    for m in pattern.finditer(data):
                        if m.start() and data[m.start()-1]!=10:continue
                        total+=1
                        parts=m.group().strip().split(b",")
                        if len(parts)!=6:bad+=1;continue
                        day,minute,lid,agency,speed,travel=parts
                        detected.add(minute.decode())
                        if lid not in valid:outside+=1;continue
                        try:
                            link,stamp,kmh,seconds=normalize(dict(linkId=lid.decode(),createdDate=(day+minute+b"00").decode(),speed=speed.decode(),travelTime=travel.decode()))
                        except (ValueError,TypeError,KeyError):bad+=1;continue
                        key=(link,stamp);row=(link,stamp,"archive",kmh,seconds)
                        if key in conflicts:duplicates+=1;continue
                        if key in rows:
                            duplicates+=1
                            if rows[key]!=row:
                                conflicts.add(key);del rows[key]
                            continue
                        rows[key]=row
                if tail.strip():
                    raise ValueError("Unexpected archive without final newline")
        if detected!={hour+f"{minute:02d}" for minute in range(0,60,5)}:
            raise ValueError("Missing five-minute frames: "+str(sorted(detected)))
        if not rows:raise ValueError("No valid highway observations")
        execute_values(cur,"INSERT INTO silver.speed(link_id,observed_at,source,speed,travel_time) VALUES %s ON CONFLICT(source,observed_at,link_id) DO UPDATE SET speed=EXCLUDED.speed,travel_time=EXCLUDED.travel_time",list(rows.values()),page_size=5000)
        detail=dict(hour=hour,duplicates=duplicates,conflicts=len(conflicts),frames=sorted(detected),uncompressed_bytes=scanned)
        cur.execute("INSERT INTO audit.ingestion(source,status,raw_name,total,accepted,unmatched,rejected,detail) VALUES ('archive','success',%s,%s,%s,%s,%s,%s)",(path.name,total,len(rows),outside,bad+len(conflicts),json.dumps(detail)))
        result=dict(total=total,accepted=len(rows),out_of_scope=outside,invalid=bad,duplicates=duplicates,conflicts=len(conflicts),**{k:v for k,v in detail.items() if k not in ('duplicates','conflicts')})
    return result
if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--path",default="/srv/data/raw/traffic-2026-12-22.zip");p.add_argument("--hour",default="07");p.add_argument("--date",default="20261222")
    a=p.parse_args();print(json.dumps(load(Path(a.path),a.hour,a.date)),flush=True)
