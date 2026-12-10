CREATE TABLE stock_dispatches (
    company TEXT NOT NULL,
    transfer TEXT NOT NULL,
    PRIMARY KEY(company,transfer),
    FOREIGN KEY(company,transfer) REFERENCES stock_transfers(company,id)
);

CREATE TABLE stock_dispatch_movements (
    company TEXT NOT NULL,
    id TEXT NOT NULL,
    transfer TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('receive','recover')),
    qty INTEGER NOT NULL CHECK(qty>0),
    actor TEXT NOT NULL,
    note TEXT NOT NULL CHECK(length(note)<=250),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,transfer) REFERENCES stock_dispatches(company,transfer),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE INDEX stock_dispatch_movement_transfer ON stock_dispatch_movements(company,transfer,kind);

CREATE VIEW stock_dispatch_progress AS
SELECT t.company,t.id,t.rep,t.product,t.qty,
       COALESCE(SUM(CASE WHEN m.kind='receive' THEN m.qty END),0) AS received,
       COALESCE(SUM(CASE WHEN m.kind='recover' THEN m.qty END),0) AS recovered,
       t.qty-COALESCE(SUM(m.qty),0) AS remaining
  FROM stock_dispatches d JOIN stock_transfers t ON t.company=d.company AND t.id=d.transfer
  LEFT JOIN stock_dispatch_movements m ON m.company=d.company AND m.transfer=d.transfer
 GROUP BY t.company,t.id;

CREATE VIEW stock_in_transit AS
SELECT company,product,SUM(remaining) AS qty
  FROM stock_dispatch_progress WHERE remaining>0 GROUP BY company,product;

DROP VIEW main_stock;

CREATE VIEW main_stock AS
SELECT p.company,p.id AS product,
       p.stock-COALESCE(c.stock,0)-COALESCE(t.qty,0) AS stock,
       p.reserved-COALESCE(c.reserved,0) AS reserved
  FROM products p LEFT JOIN (
      SELECT company,product,SUM(stock) AS stock,SUM(reserved) AS reserved
        FROM stock_custody GROUP BY company,product
  ) c ON c.company=p.company AND c.product=p.id
  LEFT JOIN stock_in_transit t ON t.company=p.company AND t.product=p.id;
