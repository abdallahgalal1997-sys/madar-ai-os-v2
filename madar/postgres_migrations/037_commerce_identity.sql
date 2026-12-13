-- Additive disposable C14 identity extension; no historical credential import.
DO $guard$
BEGIN
    IF EXISTS (SELECT 1 FROM tenant_bindings) THEN
        RAISE EXCEPTION 'Migration 037 requires fresh staging staff bindings';
    END IF;
END;
$guard$;
CREATE TABLE commerce_store_policies (
    company TEXT PRIMARY KEY REFERENCES companies(id),
    signup_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    revision BIGINT NOT NULL CHECK(revision>0),
    actor TEXT NOT NULL, FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE TABLE commerce_identities (
    company TEXT NOT NULL REFERENCES companies(id), user_id TEXT NOT NULL REFERENCES users(id),
    kind TEXT NOT NULL CHECK(kind IN ('customer','partner','both')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','active','disabled')),
    name TEXT NOT NULL CHECK(length(btrim(name)) BETWEEN 1 AND 120),
    phone TEXT NOT NULL CHECK(length(phone) BETWEEN 7 AND 16),
    address TEXT NOT NULL CHECK(length(address)<=250),
    customer TEXT, revision BIGINT NOT NULL DEFAULT 1 CHECK(revision>0),
    created TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,user_id), UNIQUE(user_id), UNIQUE(company,customer),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id),
    CHECK(kind<>'partner' OR customer IS NULL),
    CHECK(status<>'active' OR kind='partner' OR customer IS NOT NULL)
);
CREATE TABLE commerce_auth_limits (
    company TEXT NOT NULL REFERENCES companies(id), bucket TEXT NOT NULL CHECK(length(bucket)=64),
    window_start BIGINT NOT NULL, attempts INTEGER NOT NULL CHECK(attempts>0),
    PRIMARY KEY(company,bucket,window_start)
);
ALTER TABLE commerce_store_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE commerce_identities ENABLE ROW LEVEL SECURITY;
ALTER TABLE commerce_auth_limits ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON commerce_store_policies,commerce_identities,commerce_auth_limits FROM PUBLIC;
