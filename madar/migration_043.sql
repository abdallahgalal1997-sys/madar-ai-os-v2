CREATE TABLE stock_dispatch_incidents (
    company TEXT NOT NULL,
    id TEXT NOT NULL,
    transfer TEXT NOT NULL,
    qty INTEGER NOT NULL CHECK(qty>0),
    reason TEXT NOT NULL CHECK(length(reason) BETWEEN 1 AND 250),
    reporter TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','dismissed')),
    settled_qty INTEGER NOT NULL DEFAULT 0 CHECK(settled_qty BETWEEN 0 AND qty),
    review_reason TEXT CHECK(length(review_reason) BETWEEN 1 AND 250),
    reviewer TEXT,
    reviewed_at TEXT,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,transfer) REFERENCES stock_dispatches(company,transfer),
    FOREIGN KEY(company,reporter) REFERENCES members(company,user_id),
    FOREIGN KEY(company,reviewer) REFERENCES members(company,user_id),
    CHECK((status='approved' AND settled_qty>0) OR (status<>'approved' AND settled_qty=0)),
    CHECK((status='pending' AND reviewer IS NULL AND review_reason IS NULL AND reviewed_at IS NULL)
       OR (status<>'pending' AND reviewer IS NOT NULL AND review_reason IS NOT NULL AND reviewed_at IS NOT NULL))
);
CREATE UNIQUE INDEX stock_dispatch_incident_pending ON stock_dispatch_incidents(company,transfer) WHERE status='pending';
CREATE INDEX stock_dispatch_incident_history ON stock_dispatch_incidents(company,transfer,status);

DROP VIEW stock_dispatch_progress;

CREATE VIEW stock_dispatch_progress AS
WITH movements AS (
    SELECT company,transfer,
           SUM(CASE WHEN kind='receive' THEN qty ELSE 0 END) AS received,
           SUM(CASE WHEN kind='recover' THEN qty ELSE 0 END) AS recovered
      FROM stock_dispatch_movements GROUP BY company,transfer
), losses AS (
    SELECT company,transfer,SUM(settled_qty) AS lost
      FROM stock_dispatch_incidents WHERE status='approved' GROUP BY company,transfer
)
SELECT t.company,t.id,t.rep,t.product,t.qty,
       COALESCE(m.received,0) AS received,COALESCE(m.recovered,0) AS recovered,COALESCE(l.lost,0) AS lost,
       t.qty-COALESCE(m.received,0)-COALESCE(m.recovered,0)-COALESCE(l.lost,0) AS remaining
  FROM stock_dispatches d JOIN stock_transfers t ON t.company=d.company AND t.id=d.transfer
  LEFT JOIN movements m ON m.company=d.company AND m.transfer=d.transfer
  LEFT JOIN losses l ON l.company=d.company AND l.transfer=d.transfer;
