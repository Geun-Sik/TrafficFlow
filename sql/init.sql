CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA IF NOT EXISTS silver;
CREATE SCHEMA IF NOT EXISTS audit;
CREATE TABLE IF NOT EXISTS silver.road(
 link_id text PRIMARY KEY, road_name text NOT NULL, road_no text NOT NULL, length_m double precision NOT NULL CHECK(length_m>0), geom geometry(MultiLineString,4326) NOT NULL
);
CREATE INDEX IF NOT EXISTS road_geom ON silver.road USING gist(geom);
CREATE TABLE IF NOT EXISTS silver.speed(
 link_id text NOT NULL REFERENCES silver.road, observed_at timestamptz NOT NULL, source text NOT NULL CHECK(source IN ('archive','live')), speed real NOT NULL CHECK(speed BETWEEN 0 AND 200), travel_time real CHECK(travel_time>=0),
 PRIMARY KEY(source,observed_at,link_id)
);
CREATE INDEX IF NOT EXISTS speed_link_time ON silver.speed(link_id,observed_at DESC);
CREATE TABLE IF NOT EXISTS audit.ingestion(
 id bigserial PRIMARY KEY, source text NOT NULL, status text NOT NULL, retrieved_at timestamptz NOT NULL DEFAULT now(), raw_name text, total integer NOT NULL DEFAULT 0, accepted integer NOT NULL DEFAULT 0, unmatched integer NOT NULL DEFAULT 0, rejected integer NOT NULL DEFAULT 0, detail text
);
