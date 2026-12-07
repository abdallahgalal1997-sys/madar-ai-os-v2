CREATE TABLE cash_counts (
    company TEXT NOT NULL REFERENCES companies(id),
    id TEXT NOT NULL,
    actor TEXT NOT NULL,
    expected INTEGER NOT NULL,
    counted INTEGER NOT NULL CHECK(counted>=0),
    journal_revision INTEGER NOT NULL CHECK(journal_revision>=0),
    note TEXT NOT NULL CHECK(length(note)<=250),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
