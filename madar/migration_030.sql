CREATE TABLE suppliers (
    company TEXT NOT NULL REFERENCES companies(id),
    id TEXT NOT NULL,
    name TEXT NOT NULL COLLATE NOCASE CHECK(length(trim(name)) BETWEEN 1 AND 120),
    phone TEXT NOT NULL CHECK(length(phone)<=50),
    PRIMARY KEY(company,id),
    UNIQUE(company,name)
);
CREATE TABLE supplier_receipts (
    company TEXT NOT NULL,
    id TEXT NOT NULL,
    supplier TEXT NOT NULL,
    product TEXT NOT NULL,
    actor TEXT NOT NULL,
    qty INTEGER NOT NULL CHECK(qty>0),
    unit_cost INTEGER NOT NULL CHECK(unit_cost BETWEEN 0 AND 1000000000),
    supplier_ref TEXT NOT NULL CHECK(length(supplier_ref)<=120),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,supplier) REFERENCES suppliers(company,id),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE INDEX supplier_receipts_product ON supplier_receipts(company,product);
