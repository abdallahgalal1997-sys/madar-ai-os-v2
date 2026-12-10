CREATE TABLE automation_rules (
 company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL,
 event TEXT NOT NULL CHECK(event IN ('invoice.posted','receipt.posted','visit.recorded')),
 assigned_only INTEGER NOT NULL CHECK(assigned_only IN (0,1)),
 due_days INTEGER NOT NULL CHECK(due_days BETWEEN 0 AND 30),
 reason TEXT NOT NULL CHECK(reason IN ('general','collection','visit')),
 note TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
 cursor INTEGER NOT NULL CHECK(cursor >= 0), actor TEXT NOT NULL REFERENCES users(id),
 created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(company,id)
);
CREATE UNIQUE INDEX automation_one_active_event ON automation_rules(company,event) WHERE enabled=1;
CREATE INDEX automation_audit_scan ON audit(company,action,id);
CREATE TABLE automation_runs (
 company TEXT NOT NULL, rule TEXT NOT NULL, event_id INTEGER NOT NULL REFERENCES audit(id),
 result TEXT NOT NULL CHECK(result IN ('created','skipped')),
 detail TEXT NOT NULL, followup TEXT, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(company,rule,event_id),
 FOREIGN KEY(company,rule) REFERENCES automation_rules(company,id),
 FOREIGN KEY(company,followup) REFERENCES customer_followups(company,id)
);
