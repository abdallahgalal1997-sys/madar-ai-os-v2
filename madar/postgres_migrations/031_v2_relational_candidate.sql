-- V2 relational schema candidate; deliberately not enabled for operational runtime.
-- Session tokens are not transferred; users must authenticate again after cutover.
CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
    expires BIGINT NOT NULL
);

-- SQLite migration 049
CREATE TABLE sales_documents (
 company TEXT NOT NULL, id TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('orders','quotations')),
 number BIGINT NOT NULL CHECK(number>0), customer TEXT NOT NULL, actor TEXT NOT NULL,
 created TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(), source_quote TEXT, receipt_id TEXT,
 PRIMARY KEY(company,id), UNIQUE(company,kind,number),
 FOREIGN KEY(company,customer) REFERENCES customers(company,id),
 FOREIGN KEY(company,actor) REFERENCES members(company,user_id),
 FOREIGN KEY(company,source_quote) REFERENCES sales_documents(company,id),
 FOREIGN KEY(company,receipt_id) REFERENCES receipts(company,id)
);
CREATE TABLE sales_document_lines (
 company TEXT NOT NULL, document TEXT NOT NULL, position BIGINT NOT NULL CHECK(position>0),
 order_id TEXT, quote_id TEXT, list_price BIGINT NOT NULL CHECK(list_price>0),
 discount_per_unit BIGINT NOT NULL DEFAULT 0 CHECK(discount_per_unit>=0 AND discount_per_unit<list_price),
 PRIMARY KEY(company,document,position), UNIQUE(company,order_id), UNIQUE(company,quote_id),
 FOREIGN KEY(company,document) REFERENCES sales_documents(company,id),
 FOREIGN KEY(company,order_id) REFERENCES orders(company,id),
 FOREIGN KEY(company,quote_id) REFERENCES quotations(company,id),
 CHECK((order_id IS NOT NULL AND quote_id IS NULL) OR (quote_id IS NOT NULL AND order_id IS NULL))
);

-- SQLite migration 050
CREATE TABLE commercial_products (
 company TEXT NOT NULL, product TEXT NOT NULL, pack_size BIGINT NOT NULL CHECK(pack_size BETWEEN 1 AND 10000),
 wholesale_price BIGINT CHECK(wholesale_price BETWEEN 1 AND 1000000000), retail_price BIGINT CHECK(retail_price BETWEEN 1 AND 1000000000),
 revision BIGINT NOT NULL DEFAULT 1, PRIMARY KEY(company,product), FOREIGN KEY(company,product) REFERENCES products(company,id)
);
CREATE TABLE commercial_customers (
 company TEXT NOT NULL, customer TEXT NOT NULL, price_tier TEXT NOT NULL CHECK(price_tier IN ('standard','wholesale','retail')),
 PRIMARY KEY(company,customer), FOREIGN KEY(company,customer) REFERENCES customers(company,id)
);
CREATE TABLE commercial_policies (
 company TEXT PRIMARY KEY REFERENCES companies(id), rep_discount_bps BIGINT NOT NULL CHECK(rep_discount_bps BETWEEN 0 AND 10000),
 rep_bonus_bps BIGINT NOT NULL CHECK(rep_bonus_bps BETWEEN 0 AND 10000)
);
ALTER TABLE sales_document_lines ADD COLUMN sale_unit TEXT NOT NULL DEFAULT 'piece' CHECK(sale_unit IN ('piece','carton'));
ALTER TABLE sales_document_lines ADD COLUMN pack_size BIGINT NOT NULL DEFAULT 1 CHECK(pack_size>0);
ALTER TABLE sales_document_lines ADD COLUMN paid_qty BIGINT CHECK(paid_qty>0);
ALTER TABLE sales_document_lines ADD COLUMN bonus_qty BIGINT NOT NULL DEFAULT 0 CHECK(bonus_qty>=0);
ALTER TABLE sales_document_lines ADD COLUMN allocated_discount BIGINT NOT NULL DEFAULT 0 CHECK(allocated_discount>=0);
ALTER TABLE sales_document_lines ADD COLUMN price_tier TEXT NOT NULL DEFAULT 'standard' CHECK(price_tier IN ('standard','wholesale','retail'));
ALTER TABLE quotations ADD COLUMN commercial_total BIGINT CHECK(commercial_total>0);

-- SQLite migration 051
CREATE TABLE field_target_defaults (
 company TEXT NOT NULL REFERENCES companies(id), week TEXT NOT NULL, target BIGINT NOT NULL CHECK(target BETWEEN 0 AND 10000),
 PRIMARY KEY(company,week)
);
CREATE TABLE field_target_overrides (
 company TEXT NOT NULL, rep TEXT NOT NULL, week TEXT NOT NULL, target BIGINT CHECK(target BETWEEN 0 AND 10000),
 PRIMARY KEY(company,rep,week), FOREIGN KEY(company,rep) REFERENCES members(company,user_id)
);
CREATE TABLE field_prospects (
 company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL, rep TEXT NOT NULL, name TEXT NOT NULL,
 region TEXT NOT NULL, phone TEXT NOT NULL, note TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('new','contacted','qualified','lost','converted')),
 customer TEXT, created TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(), updated TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(company,id), FOREIGN KEY(company,rep) REFERENCES members(company,user_id), FOREIGN KEY(company,customer) REFERENCES customers(company,id)
);
CREATE INDEX field_prospects_scope ON field_prospects(company,rep,status);

-- SQLite migration 052
CREATE TABLE field_performance_policies (
 company TEXT NOT NULL REFERENCES companies(id), scope TEXT NOT NULL, week TEXT NOT NULL,
 sales BIGINT, collections BIGINT, customers BIGINT, commission_bps BIGINT, bonus BIGINT,
 PRIMARY KEY(company,scope,week),
 CHECK ((sales IS NULL AND collections IS NULL AND customers IS NULL AND commission_bps IS NULL AND bonus IS NULL AND scope<>'') OR
 (sales IS NOT NULL AND collections IS NOT NULL AND customers IS NOT NULL AND commission_bps IS NOT NULL AND bonus IS NOT NULL AND sales>=0 AND collections>=0 AND customers>=0 AND commission_bps BETWEEN 0 AND 10000 AND bonus>=0))
);
CREATE TABLE field_territories (
 company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL, name TEXT NOT NULL,
 rep TEXT, PRIMARY KEY(company,id), FOREIGN KEY(company,rep) REFERENCES members(company,user_id)
);

-- SQLite migration 053
CREATE TABLE workspace_releases (
 company TEXT NOT NULL REFERENCES companies(id), version BIGINT NOT NULL CHECK(version > 0),
 config TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id), created TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(company,version)
);
CREATE TABLE workspace_drafts (
 company TEXT PRIMARY KEY REFERENCES companies(id), id TEXT NOT NULL UNIQUE, base_version BIGINT NOT NULL CHECK(base_version >= 0),
 config TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id)
);

-- SQLite migration 054
CREATE TABLE access_releases (
 company TEXT NOT NULL REFERENCES companies(id), version BIGINT NOT NULL CHECK(version>0),
 config TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id), created TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(company,version)
);
CREATE TABLE access_drafts (
 company TEXT PRIMARY KEY REFERENCES companies(id), id TEXT NOT NULL UNIQUE, base_version BIGINT NOT NULL,
 config TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id)
);

-- SQLite migration 055
CREATE TABLE financial_wallets (
 company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL,
 name TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('cash','bank','wallet')),
 PRIMARY KEY(company,id)
);
CREATE TABLE financial_allocations (
 company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL,
 source TEXT NOT NULL, destination TEXT NOT NULL, amount BIGINT NOT NULL CHECK(amount>0),
 actor TEXT NOT NULL REFERENCES users(id), reason TEXT NOT NULL,
 receipt TEXT, created TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(company,id), UNIQUE(company,receipt), CHECK(source<>destination)
);
CREATE INDEX financial_allocations_company ON financial_allocations(company,created);

-- SQLite NOCASE folds ASCII only. Do not use locale-dependent lower() or citext.
CREATE UNIQUE INDEX field_territories_name_nocase ON field_territories
    (company, (translate(name, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz') COLLATE "C"));
CREATE UNIQUE INDEX financial_wallets_name_nocase ON financial_wallets
    (company, (translate(name, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz') COLLATE "C"));

-- No new grants or tenant policies until read/write authorization and business parity are tested.
-- RLS default-deny for non-owners; sessions are global and must never be exposed to tenant roles.
DO $v2_lockdown$
DECLARE
    relation text;
    grantee_name name;
BEGIN
    FOREACH relation IN ARRAY ARRAY[
        'sessions','sales_documents','sales_document_lines','commercial_products',
        'commercial_customers','commercial_policies','field_target_defaults',
        'field_target_overrides','field_prospects','field_performance_policies',
        'field_territories','workspace_releases','workspace_drafts','access_releases',
        'access_drafts','financial_wallets','financial_allocations'
    ] LOOP
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY', current_schema(), relation);
        EXECUTE format('REVOKE ALL ON TABLE %I.%I FROM PUBLIC', current_schema(), relation);
        -- Remove explicit default grants too (e.g. TRUNCATE, which RLS does not cover).
        FOR grantee_name IN
            SELECT DISTINCT r.rolname
            FROM pg_catalog.pg_class c
            JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
            CROSS JOIN LATERAL pg_catalog.aclexplode(c.relacl) a
            JOIN pg_catalog.pg_roles r ON r.oid=a.grantee
            WHERE n.nspname=current_schema() AND c.relname=relation AND a.grantee<>c.relowner
        LOOP
            EXECUTE format('REVOKE ALL ON TABLE %I.%I FROM %I', current_schema(), relation, grantee_name);
        END LOOP;
    END LOOP;
END;
$v2_lockdown$;
