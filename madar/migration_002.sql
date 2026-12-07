ALTER TABLE flows ADD COLUMN fulfillment INTEGER NOT NULL DEFAULT 0 CHECK (fulfillment IN (0,1));
ALTER TABLE products ADD COLUMN reserved INTEGER NOT NULL DEFAULT 0 CHECK (reserved >= 0 AND reserved <= stock);
ALTER TABLE orders ADD COLUMN stage TEXT CHECK (stage IN ('preparing','ready','shipped','delivered','cancelled'));
CREATE TABLE workflow_drafts (
    company TEXT PRIMARY KEY REFERENCES companies(id), id TEXT NOT NULL UNIQUE,
    base_version INTEGER NOT NULL, approval INTEGER NOT NULL CHECK (approval IN (0,1)),
    fulfillment INTEGER NOT NULL CHECK (fulfillment IN (0,1)), actor TEXT NOT NULL REFERENCES users(id),
    FOREIGN KEY(company,base_version) REFERENCES flows(company,version)
);
