# TrafficFlow | 전국 고속도로 교통 관제

Official ITS traffic observations + standard road link geometry. Public demo: https://gsleelab.com/trafficflow/

## Data pipeline
- Source: [ITS 신규 교통소통정보](https://www.its.go.kr/opendata/opendataList?service=newTraffic) and [표준노드링크](https://www.its.go.kr/opendata/opendataList?service=nodelink).
- Standard geometry snapshot 2026-12-17: 1,583,936 source links, road rank 101 highway links 29,420, 46 route numbers; original ITRF2000 central belt CRS transformed to EPSG:4326. Zero invalid geometry.
- National live API: documented type=all bbox, validated XML resultCode and totalCount, raw response gzip + SHA256, filter to highway link IDs. Initial 599,870 source observations -> 27,985 unique highway observations across 44 route numbers (95.1% geometry coverage), 1,435 highway links unobserved. Source timestamps are Korea time; DB uses timestamptz.
- Archival data: official 2026-12-22 ZIP (1,780,656,739 bytes; 12.78 GB uncompressed), streamed to EOF with ZIP CRC verification; 07:00-07:55 KST 12 five-minute frames, 308,172 matched observations; 12,382,692 out of highway scope, 0 invalid/conflicts. Archive and live remain separate.
- PostGIS spatial index and composite PK (source, observed_at, link_id). Reinsert 25,681 real archive rows produced 0 duplicates. First live 13:20 KST and scheduled follow-up 13:25 KST verified. Full national API ~152MB XML before compression. Airflow DAG collects every 10 minutes, with retries, 7-day rolling live DB retention and 72h raw national gzip retention; archive retained independently.
- FastAPI + Leaflet, viewport-simplified actual road geometry, route filter, detailed link speed history, time playback, live freshness indicator. Color thresholds 40/80 are demonstration thresholds, not official navigation guidance.

## Run
Use Docker Compose on a local Windows or Linux machine. Provide your own approved ITS_API_KEY in ignored .env; never commit it. Raw archives are excluded from git.
- docker compose up -d db api
- Official geometry ZIP into data/raw/nodelink-2026-12-17.zip; extract MOCT_LINK.* to data/derived/nodelink; then docker compose exec -T api python -m app.geometry.
- Official traffic ZIP into data/raw/traffic-2026-12-22.zip; docker compose exec -T api python -m app.archive --hour 07.
- Set up isolated Airflow metadata database airflow in local Postgres, then docker compose --profile airflow up -d airflow, unpause trafficflow_its_poll. Ensure raw/live is group-writable for Airflow's uid. Keep the separate collector profile off when Airflow is enabled to avoid redundant collection.
- Local API/dashboard: http://localhost:8096/ ; Airflow: http://localhost:8086/ (local only).
- Public overlay docker-compose.public.yml uses an existing marketatlas_public_edge network and only serves read-only allowlisted paths through nonroot Nginx and existing Caddy HTTPS. No new host ports. No API docs, credentials, DB, or Airflow public.
- Tests: docker compose run --rm --no-deps -v "${PWD}/tests:/srv/tests:ro" api python -m unittest discover -s /srv/tests -v; node --check frontend/app.js.


## Public portfolio
- Live demo: https://gsleelab.com/trafficflow/
- Reviewed source snapshot; deployment credentials and machine-specific infrastructure settings are excluded. Raw bulk source datasets are not included. See the documented official data sources.

Local Compose credentials are demonstration-only. Use unique credentials and private database networks for any real deployment.
