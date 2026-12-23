from datetime import timedelta
import pendulum
from airflow.decorators import dag, task
@dag(dag_id="trafficflow_its_poll",schedule="*/10 * * * *",start_date=pendulum.datetime(2026,12,23,tz="Asia/Seoul"),catchup=False,max_active_runs=1,default_args={"retries":1,"retry_delay":timedelta(minutes=2)},tags=["trafficflow","its"])
def traffic_dag():
    @task(execution_timeout=timedelta(minutes=8))
    def collect():
        from app.national import collect_national
        from app.db import connect
        from pathlib import Path
        import time
        try: result=collect_national()
        except Exception as exc:
            with connect() as conn,conn.cursor() as q:
                q.execute("INSERT INTO audit.ingestion(source,status,detail) VALUES ('live','failure',%s)",(type(exc).__name__,))
            raise
        with connect() as conn,conn.cursor() as q:
            q.execute("DELETE FROM silver.speed WHERE source='live' AND observed_at<now()-interval '7 days'")
        root=Path("/srv/data/raw/live")
        for file in root.glob("*-national.xml.gz"):
            if file.is_file() and time.time()-file.stat().st_mtime>72*3600:file.unlink()
        return result
    collect()
traffic_dag()
