-- Isolated staging schema only; no production runtime or data import.
-- SQLite migration 051
CREATE TABLE field_target_defaults (
 company TEXT NOT NULL REFERENCES companies(id), week TEXT NOT NULL, target INTEGER NOT NULL CHECK(target BETWEEN 0 AND 10000),
 PRIMARY KEY(company,week)
);
CREATE TABLE field_target_overrides (
 company TEXT NOT NULL, rep TEXT NOT NULL, week TEXT NOT NULL, target INTEGER CHECK(target BETWEEN 0 AND 10000),
 PRIMARY KEY(company,rep,week), FOREIGN KEY(company,rep) REFERENCES members(company,user_id)
);
CREATE TABLE field_prospects (
 company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL, rep TEXT NOT NULL, name TEXT NOT NULL,
 region TEXT NOT NULL, phone TEXT NOT NULL, note TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('new','contacted','qualified','lost','converted')),
 customer TEXT, created TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP, updated TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(company,id), FOREIGN KEY(company,rep) REFERENCES members(company,user_id), FOREIGN KEY(company,customer) REFERENCES customers(company,id)
);
CREATE INDEX field_prospects_scope ON field_prospects(company,rep,status);

-- SQLite migration 052
CREATE TABLE field_performance_policies (
 company TEXT NOT NULL REFERENCES companies(id), scope TEXT NOT NULL, week TEXT NOT NULL,
 sales BIGINT, collections BIGINT, customers INTEGER, commission_bps INTEGER, bonus BIGINT,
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
 config TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id), created TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(company,version)
);
CREATE TABLE workspace_drafts (
 company TEXT PRIMARY KEY REFERENCES companies(id), id TEXT NOT NULL UNIQUE, base_version BIGINT NOT NULL CHECK(base_version >= 0),
 config TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id)
);

-- SQLite migration 054
CREATE TABLE access_releases (
 company TEXT NOT NULL REFERENCES companies(id), version BIGINT NOT NULL CHECK(version>0),
 config TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id), created TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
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
 receipt TEXT, created TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(company,id), UNIQUE(company,receipt), CHECK(source<>destination)
);
CREATE INDEX financial_allocations_company ON financial_allocations(company,created);

-- SQLite migration 056
CREATE TABLE automation_rules (
 company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL,
 event TEXT NOT NULL CHECK(event IN ('invoice.posted','receipt.posted','visit.recorded')),
 assigned_only INTEGER NOT NULL CHECK(assigned_only IN (0,1)),
 due_days INTEGER NOT NULL CHECK(due_days BETWEEN 0 AND 30),
 reason TEXT NOT NULL CHECK(reason IN ('general','collection','visit')),
 note TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
 cursor BIGINT NOT NULL CHECK(cursor >= 0), actor TEXT NOT NULL REFERENCES users(id),
 created TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(company,id)
);
CREATE UNIQUE INDEX automation_one_active_event ON automation_rules(company,event) WHERE enabled=1;
CREATE INDEX automation_audit_scan ON audit(company,action,id);
CREATE TABLE automation_runs (
 company TEXT NOT NULL, rule TEXT NOT NULL, event_id BIGINT NOT NULL,
 result TEXT NOT NULL CHECK(result IN ('created','skipped')),
 detail TEXT NOT NULL, followup TEXT, created TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(company,rule,event_id),
 FOREIGN KEY(company,rule) REFERENCES automation_rules(company,id),
 FOREIGN KEY(company,event_id) REFERENCES audit(company,id),
 FOREIGN KEY(company,followup) REFERENCES customer_followups(company,id)
);

-- SQLite migration 057
ALTER TABLE field_prospects ADD COLUMN phase TEXT CHECK(phase IN ('visited','negotiating','ready'));
ALTER TABLE field_prospects ADD COLUMN next_followup TEXT;
ALTER TABLE field_prospects ADD COLUMN followup_note TEXT NOT NULL DEFAULT '';
ALTER TABLE field_prospects ADD COLUMN loss_reason TEXT NOT NULL DEFAULT '';
ALTER TABLE field_prospects ADD COLUMN latitude DOUBLE PRECISION CHECK(latitude BETWEEN -90 AND 90);
ALTER TABLE field_prospects ADD COLUMN longitude DOUBLE PRECISION CHECK(longitude BETWEEN -180 AND 180);
ALTER TABLE field_prospects ADD COLUMN accuracy DOUBLE PRECISION CHECK(accuracy>0 AND accuracy<=50);
ALTER TABLE field_prospects ADD COLUMN location_at BIGINT;
ALTER TABLE field_prospects ADD COLUMN proposal TEXT NOT NULL DEFAULT '';
CREATE INDEX field_prospects_due ON field_prospects(company,rep,next_followup);
CREATE VIEW field_prospect_first_sale WITH (security_invoker=true) AS
 SELECT p.company,p.id AS prospect,MIN(COALESCE(j.posted_at,(SELECT MIN(a.created) FROM audit a WHERE a.company=j.company AND a.action='invoice.posted' AND a.subject=j.ref))) AS acquired_at
 FROM field_prospects p JOIN orders o ON o.company=p.company AND o.customer=p.customer
 JOIN journal j ON j.company=o.company AND j.kind='invoice' AND j.ref=o.id
 WHERE p.status='converted' GROUP BY p.company,p.id;

CREATE UNIQUE INDEX field_territories_name_ascii ON field_territories(company,translate(name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'));

CREATE UNIQUE INDEX financial_wallets_name_ascii ON financial_wallets(company,translate(name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'));

-- Preserve commercial quote totals; legacy pilot execution remains version-locked.
ALTER TABLE quotations ADD COLUMN commercial_total BIGINT CHECK(commercial_total>0);

-- No tenant grants or policies until the corresponding server services are ported.
ALTER TABLE access_drafts ENABLE ROW LEVEL SECURITY;
ALTER TABLE access_releases ENABLE ROW LEVEL SECURITY;
ALTER TABLE automation_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE automation_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE field_performance_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE field_prospects ENABLE ROW LEVEL SECURITY;
ALTER TABLE field_target_defaults ENABLE ROW LEVEL SECURITY;
ALTER TABLE field_target_overrides ENABLE ROW LEVEL SECURITY;
ALTER TABLE field_territories ENABLE ROW LEVEL SECURITY;
ALTER TABLE financial_allocations ENABLE ROW LEVEL SECURITY;
ALTER TABLE financial_wallets ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace_drafts ENABLE ROW LEVEL SECURITY;
ALTER TABLE workspace_releases ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON access_drafts,access_releases,automation_rules,automation_runs,field_performance_policies,field_prospects,field_target_defaults,field_target_overrides,field_territories,financial_allocations,financial_wallets,workspace_drafts,workspace_releases,field_prospect_first_sale FROM PUBLIC;
