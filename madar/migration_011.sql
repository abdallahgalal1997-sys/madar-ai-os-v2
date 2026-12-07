CREATE TABLE followup_policies (
    company TEXT PRIMARY KEY REFERENCES companies(id),
    enabled INTEGER NOT NULL CHECK(enabled IN (0,1))
);
CREATE TABLE customer_followups (
    company TEXT NOT NULL, id TEXT NOT NULL, customer TEXT NOT NULL, actor TEXT NOT NULL,
    due_date TEXT NOT NULL, reason TEXT NOT NULL CHECK(reason IN ('general','collection','visit')),
    note TEXT NOT NULL CHECK(length(trim(note)) BETWEEN 1 AND 250),
    source TEXT NOT NULL CHECK(source IN ('manual','missed_visit')),
    plan_item TEXT, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TEXT, completed_by TEXT, outcome TEXT,
    PRIMARY KEY(company,id), UNIQUE(company,plan_item),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id),
    FOREIGN KEY(company,completed_by) REFERENCES members(company,user_id),
    FOREIGN KEY(company,plan_item) REFERENCES plan_items(company,id),
    CHECK((source='missed_visit') = (plan_item IS NOT NULL)),
    CHECK((completed_at IS NULL AND completed_by IS NULL AND outcome IS NULL)
       OR (completed_at IS NOT NULL AND completed_by IS NOT NULL AND length(trim(outcome)) BETWEEN 1 AND 250 AND outcome IS NOT NULL))
);
CREATE INDEX customer_followups_scope ON customer_followups(company,customer,completed_at,due_date);
