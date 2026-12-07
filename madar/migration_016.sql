CREATE UNIQUE INDEX audit_company_event ON audit(company,id);
CREATE TABLE notification_reads (
    company TEXT NOT NULL, user_id TEXT NOT NULL, event_id INTEGER NOT NULL,
    read_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,user_id,event_id),
    FOREIGN KEY(company,user_id) REFERENCES members(company,user_id),
    FOREIGN KEY(company,event_id) REFERENCES audit(company,id)
);
