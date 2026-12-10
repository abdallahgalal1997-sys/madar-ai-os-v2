CREATE TABLE commercial_products (
 company TEXT NOT NULL, product TEXT NOT NULL, pack_size INTEGER NOT NULL CHECK(pack_size BETWEEN 1 AND 10000),
 wholesale_price INTEGER CHECK(wholesale_price BETWEEN 1 AND 1000000000), retail_price INTEGER CHECK(retail_price BETWEEN 1 AND 1000000000),
 revision INTEGER NOT NULL DEFAULT 1, PRIMARY KEY(company,product), FOREIGN KEY(company,product) REFERENCES products(company,id)
);
CREATE TABLE commercial_customers (
 company TEXT NOT NULL, customer TEXT NOT NULL, price_tier TEXT NOT NULL CHECK(price_tier IN ('standard','wholesale','retail')),
 PRIMARY KEY(company,customer), FOREIGN KEY(company,customer) REFERENCES customers(company,id)
);
CREATE TABLE commercial_policies (
 company TEXT PRIMARY KEY REFERENCES companies(id), rep_discount_bps INTEGER NOT NULL CHECK(rep_discount_bps BETWEEN 0 AND 10000),
 rep_bonus_bps INTEGER NOT NULL CHECK(rep_bonus_bps BETWEEN 0 AND 10000)
);
ALTER TABLE sales_document_lines ADD COLUMN sale_unit TEXT NOT NULL DEFAULT 'piece' CHECK(sale_unit IN ('piece','carton'));
ALTER TABLE sales_document_lines ADD COLUMN pack_size INTEGER NOT NULL DEFAULT 1 CHECK(pack_size>0);
ALTER TABLE sales_document_lines ADD COLUMN paid_qty INTEGER CHECK(paid_qty>0);
ALTER TABLE sales_document_lines ADD COLUMN bonus_qty INTEGER NOT NULL DEFAULT 0 CHECK(bonus_qty>=0);
ALTER TABLE sales_document_lines ADD COLUMN allocated_discount INTEGER NOT NULL DEFAULT 0 CHECK(allocated_discount>=0);
ALTER TABLE sales_document_lines ADD COLUMN price_tier TEXT NOT NULL DEFAULT 'standard' CHECK(price_tier IN ('standard','wholesale','retail'));
ALTER TABLE quotations ADD COLUMN commercial_total INTEGER CHECK(commercial_total>0);
