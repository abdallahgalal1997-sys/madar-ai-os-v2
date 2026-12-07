ALTER TABLE orders ADD COLUMN stock_rep TEXT REFERENCES users(id);
ALTER TABLE sales_returns ADD COLUMN stock_rep TEXT REFERENCES users(id);

CREATE TABLE stock_custody (
    company TEXT NOT NULL,
    product TEXT NOT NULL,
    rep TEXT NOT NULL,
    stock INTEGER NOT NULL CHECK(stock>=0),
    reserved INTEGER NOT NULL DEFAULT 0 CHECK(reserved BETWEEN 0 AND stock),
    PRIMARY KEY(company,product,rep),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,rep) REFERENCES members(company,user_id)
);
CREATE INDEX stock_custody_rep ON stock_custody(company,rep,product);

CREATE VIEW main_stock AS
SELECT p.company,p.id AS product,
       p.stock-COALESCE(c.stock,0) AS stock,
       p.reserved-COALESCE(c.reserved,0) AS reserved
  FROM products p LEFT JOIN (
      SELECT company,product,SUM(stock) AS stock,SUM(reserved) AS reserved
        FROM stock_custody GROUP BY company,product
  ) c ON c.company=p.company AND c.product=p.id;

CREATE TABLE stock_transfer_settings (
    company TEXT PRIMARY KEY REFERENCES companies(id),
    approval INTEGER NOT NULL CHECK(approval IN (0,1))
);

CREATE TABLE stock_transfers (
    company TEXT NOT NULL,
    id TEXT NOT NULL,
    product TEXT NOT NULL,
    rep TEXT NOT NULL,
    direction TEXT NOT NULL CHECK(direction IN ('issue','return')),
    qty INTEGER NOT NULL CHECK(qty>0),
    status TEXT NOT NULL CHECK(status IN ('pending','posted','rejected')),
    actor TEXT NOT NULL REFERENCES users(id),
    reviewer TEXT REFERENCES users(id),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_at TEXT,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,rep) REFERENCES members(company,user_id)
);
CREATE INDEX stock_transfer_product ON stock_transfers(company,product,status,rep);
CREATE INDEX stock_transfer_rep ON stock_transfers(company,rep,status);
