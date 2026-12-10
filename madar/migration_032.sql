CREATE TABLE purchase_orders (
    company TEXT NOT NULL,
    id TEXT NOT NULL,
    supplier TEXT NOT NULL,
    product TEXT NOT NULL,
    actor TEXT NOT NULL,
    qty INTEGER NOT NULL CHECK(qty>0),
    note TEXT NOT NULL CHECK(length(note)<=250),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    cancelled_at TEXT,
    cancel_reason TEXT CHECK(cancel_reason IS NULL OR length(trim(cancel_reason)) BETWEEN 1 AND 250),
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,supplier) REFERENCES suppliers(company,id),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id),
    CHECK((cancelled_at IS NULL) = (cancel_reason IS NULL))
);
CREATE TABLE purchase_order_receipts (
    company TEXT NOT NULL,
    purchase_order TEXT NOT NULL,
    receipt TEXT NOT NULL,
    PRIMARY KEY(company,receipt),
    FOREIGN KEY(company,purchase_order) REFERENCES purchase_orders(company,id),
    FOREIGN KEY(company,receipt) REFERENCES supplier_receipts(company,id)
);
CREATE INDEX purchase_order_receipts_order ON purchase_order_receipts(company,purchase_order);
