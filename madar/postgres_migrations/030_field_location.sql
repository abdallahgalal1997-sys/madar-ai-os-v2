CREATE TABLE location_policies (
    company TEXT NOT NULL REFERENCES companies(id),
    version INTEGER NOT NULL CHECK(version > 0),
    settings TEXT NOT NULL,
    PRIMARY KEY(company,version)
);

CREATE TABLE location_devices (
    company TEXT NOT NULL,
    id TEXT NOT NULL,
    rep TEXT NOT NULL,
    credential_hash TEXT NOT NULL,
    revoked_at BIGINT,
    PRIMARY KEY(company,id),
    UNIQUE(company,id,rep),
    UNIQUE(company,credential_hash),
    FOREIGN KEY(company,rep) REFERENCES members(company,user_id)
);

CREATE TABLE tracking_sessions (
    company TEXT NOT NULL,
    id TEXT NOT NULL,
    rep TEXT NOT NULL,
    device TEXT NOT NULL,
    policy_version INTEGER NOT NULL,
    started_at BIGINT NOT NULL,
    expires_at BIGINT NOT NULL CHECK(expires_at > started_at),
    ended_at BIGINT CHECK(ended_at BETWEEN started_at AND expires_at),
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,device,rep) REFERENCES location_devices(company,id,rep),
    FOREIGN KEY(company,policy_version) REFERENCES location_policies(company,version)
);
CREATE UNIQUE INDEX tracking_one_open_session ON tracking_sessions(company,rep) WHERE ended_at IS NULL;

CREATE TABLE location_events (
    company TEXT NOT NULL,
    id TEXT NOT NULL,
    session TEXT NOT NULL,
    captured_at BIGINT NOT NULL,
    received_at BIGINT NOT NULL CHECK(captured_at <= received_at),
    elapsed_ms BIGINT CHECK(elapsed_ms >= 0),
    kind TEXT NOT NULL CHECK(kind IN ('point','gps_disabled','permission_lost','tracking_resumed','restarted')),
    latitude DOUBLE PRECISION CHECK(latitude BETWEEN -90 AND 90),
    longitude DOUBLE PRECISION CHECK(longitude BETWEEN -180 AND 180),
    accuracy DOUBLE PRECISION CHECK(accuracy > 0 AND accuracy <= 10000),
    mock INTEGER CHECK(mock IN (0,1)),
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,session) REFERENCES tracking_sessions(company,id),
    CHECK((kind='point' AND latitude IS NOT NULL AND longitude IS NOT NULL AND accuracy IS NOT NULL AND mock IS NOT NULL)
        OR (kind<>'point' AND latitude IS NULL AND longitude IS NULL AND accuracy IS NULL AND mock IS NULL))
);
CREATE INDEX location_session_capture ON location_events(company,session,captured_at,id);

CREATE TABLE customer_tracking_sites (
    company TEXT NOT NULL,
    customer TEXT NOT NULL,
    id TEXT NOT NULL,
    version INTEGER NOT NULL CHECK(version > 0),
    label TEXT NOT NULL,
    latitude DOUBLE PRECISION NOT NULL CHECK(latitude BETWEEN -90 AND 90),
    longitude DOUBLE PRECISION NOT NULL CHECK(longitude BETWEEN -180 AND 180),
    active INTEGER NOT NULL CHECK(active IN (0,1)),
    actor TEXT NOT NULL,
    changed_at BIGINT NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY(company,customer,id,version),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE INDEX tracking_sites_latitude ON customer_tracking_sites(company,latitude) WHERE active=1;

-- No access is granted to PostgreSQL tenant logins before the field tracking pilot.
ALTER TABLE location_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE location_devices ENABLE ROW LEVEL SECURITY;
ALTER TABLE tracking_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE location_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE customer_tracking_sites ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON location_policies,location_devices,tracking_sessions,
    location_events,customer_tracking_sites FROM PUBLIC;
