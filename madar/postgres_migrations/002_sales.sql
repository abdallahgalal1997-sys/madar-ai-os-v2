CREATE TABLE members (
    company TEXT NOT NULL REFERENCES companies(id), user_id TEXT NOT NULL REFERENCES users(id),
    role TEXT NOT NULL CHECK (role IN ('owner','accountant','rep')),
    PRIMARY KEY(company,user_id)
);
CREATE TABLE flows (
    company TEXT NOT NULL REFERENCES companies(id), version BIGINT NOT NULL CHECK (version>0),
    approval INTEGER NOT NULL CHECK (approval IN (0,1)), actor TEXT NOT NULL REFERENCES users(id),
    created TIMESTAMPTZ NOT NULL, fulfillment INTEGER NOT NULL CHECK (fulfillment IN (0,1)),
    PRIMARY KEY(company,version)
);
CREATE TABLE customers (
    company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL, name TEXT NOT NULL,
    rep TEXT REFERENCES users(id), PRIMARY KEY(company,id),
    FOREIGN KEY(company,rep) REFERENCES members(company,user_id)
);
CREATE TABLE products (
    company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL, name TEXT NOT NULL,
    price BIGINT NOT NULL CHECK (price>0), stock BIGINT NOT NULL CHECK (stock>=0),
    reserved BIGINT NOT NULL CHECK (reserved BETWEEN 0 AND stock), PRIMARY KEY(company,id)
);
CREATE TABLE inventory_openings (
    company TEXT NOT NULL, product TEXT NOT NULL, quantity BIGINT NOT NULL CHECK (quantity>=0),
    PRIMARY KEY(company,product), FOREIGN KEY(company,product) REFERENCES products(company,id)
);
CREATE TABLE product_reference_costs (
    company TEXT NOT NULL, product TEXT NOT NULL, unit_cost BIGINT CHECK (unit_cost BETWEEN 0 AND 1000000000),
    revision BIGINT NOT NULL CHECK (revision>=0),
    PRIMARY KEY(company,product), FOREIGN KEY(company,product) REFERENCES products(company,id)
);
CREATE TABLE orders (
    company TEXT NOT NULL, id TEXT NOT NULL, customer TEXT NOT NULL, product TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id), version BIGINT NOT NULL,
    qty BIGINT NOT NULL CHECK (qty>0), total BIGINT NOT NULL CHECK (total>0),
    status TEXT NOT NULL CHECK (status IN ('waiting','invoiced')),
    stage TEXT CHECK (stage IN ('preparing','ready','shipped','delivered','cancelled')),
    stock_rep TEXT CHECK (stock_rep IS NULL), expected_delivery_on DATE,
    delivery_schedule_revision BIGINT NOT NULL CHECK (delivery_schedule_revision>=0),
    source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,version) REFERENCES flows(company,version)
);
CREATE INDEX orders_customer ON orders(company,customer);
CREATE INDEX orders_inventory_product ON orders(company,product);
CREATE TABLE order_reference_costs (
    company TEXT NOT NULL, order_id TEXT NOT NULL,
    unit_cost BIGINT NOT NULL CHECK (unit_cost BETWEEN 0 AND 1000000000),
    PRIMARY KEY(company,order_id), FOREIGN KEY(company,order_id) REFERENCES orders(company,id)
);
CREATE TABLE order_delivery_details (
    company TEXT NOT NULL, order_id TEXT NOT NULL,
    recipient TEXT NOT NULL CHECK (length(recipient)<=120), note TEXT NOT NULL CHECK (length(note)<=250),
    PRIMARY KEY(company,order_id), FOREIGN KEY(company,order_id) REFERENCES orders(company,id),
    CHECK (recipient<>'' OR note<>'')
);
CREATE TABLE moves (
    company TEXT NOT NULL, order_id TEXT NOT NULL, qty BIGINT NOT NULL CHECK (qty<0),
    source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,order_id), FOREIGN KEY(company,order_id) REFERENCES orders(company,id)
);
CREATE TABLE receipts (
    company TEXT NOT NULL, id TEXT NOT NULL, customer TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id),
    amount BIGINT NOT NULL CHECK (amount>0), created TIMESTAMPTZ NOT NULL, source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id), FOREIGN KEY(company,customer) REFERENCES customers(company,id)
);
CREATE INDEX receipts_customer ON receipts(company,customer);
CREATE TABLE operating_accounts (
    code TEXT PRIMARY KEY, standard_name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('asset','liability','revenue','contra_revenue','expense')),
    normal_side TEXT NOT NULL CHECK (normal_side IN ('debit','credit')), display_order BIGINT NOT NULL UNIQUE
);
CREATE TABLE journal (
    company TEXT NOT NULL REFERENCES companies(id), kind TEXT NOT NULL CHECK (kind IN ('invoice','receipt')),
    ref TEXT NOT NULL, debit TEXT NOT NULL, credit TEXT NOT NULL,
    amount BIGINT NOT NULL CHECK (amount>0), posted_at TIMESTAMPTZ, source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,kind,ref),
    CHECK ((kind='invoice' AND debit='AR' AND credit='SALES') OR (kind='receipt' AND debit='CASH' AND credit='AR'))
);
CREATE VIEW sales_account_entries AS
    SELECT j.company,o.customer,j.source_sequence,j.ref,j.kind,j.amount AS debit,0::BIGINT AS credit,
           COALESCE(j.posted_at,(SELECT MIN(a.created) FROM audit a WHERE a.company=j.company
                     AND a.action='invoice.posted' AND a.subject=j.ref)) AS posted_at
    FROM journal j JOIN orders o ON o.company=j.company AND o.id=j.ref WHERE j.kind='invoice'
    UNION ALL
    SELECT j.company,r.customer,j.source_sequence,j.ref,j.kind,0::BIGINT,j.amount,COALESCE(j.posted_at,r.created)
    FROM journal j JOIN receipts r ON r.company=j.company AND r.id=j.ref WHERE j.kind='receipt';

CREATE VIEW sales_stock_check AS
    WITH sold AS (
        SELECT o.company,o.product,SUM(m.qty) AS qty
        FROM moves m JOIN orders o ON o.company=m.company AND o.id=m.order_id GROUP BY o.company,o.product
    ), pending AS (
        SELECT company,product,SUM(qty) AS qty FROM orders
        WHERE status='waiting' AND stage IN ('preparing','ready','shipped') GROUP BY company,product
    )
    SELECT p.company,p.id,o.quantity+COALESCE(s.qty,0) AS stock,COALESCE(r.qty,0) AS reserved
    FROM products p JOIN inventory_openings o ON o.company=p.company AND o.product=p.id
    LEFT JOIN sold s ON s.company=p.company AND s.product=p.id
    LEFT JOIN pending r ON r.company=p.company AND r.product=p.id;
