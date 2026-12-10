-- Staging DDL for the existing C44 commercial and document engines.
-- No production grants, imports, or live runtime routing in this checkpoint.
CREATE TABLE commercial_products (
    company TEXT NOT NULL, product TEXT NOT NULL,
    pack_size INTEGER NOT NULL CHECK (pack_size BETWEEN 1 AND 10000),
    wholesale_price BIGINT CHECK (wholesale_price BETWEEN 1 AND 1000000000),
    retail_price BIGINT CHECK (retail_price BETWEEN 1 AND 1000000000),
    revision BIGINT NOT NULL DEFAULT 1,
    PRIMARY KEY(company,product), FOREIGN KEY(company,product) REFERENCES products(company,id)
);
CREATE TABLE commercial_customers (
    company TEXT NOT NULL, customer TEXT NOT NULL,
    price_tier TEXT NOT NULL CHECK (price_tier IN ('standard','wholesale','retail')),
    PRIMARY KEY(company,customer), FOREIGN KEY(company,customer) REFERENCES customers(company,id)
);
CREATE TABLE commercial_policies (
    company TEXT PRIMARY KEY REFERENCES companies(id),
    rep_discount_bps INTEGER NOT NULL CHECK (rep_discount_bps BETWEEN 0 AND 10000),
    rep_bonus_bps INTEGER NOT NULL CHECK (rep_bonus_bps BETWEEN 0 AND 10000)
);
CREATE TABLE sales_documents (
    company TEXT NOT NULL, id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('orders','quotations')),
    number BIGINT NOT NULL CHECK (number>0), customer TEXT NOT NULL, actor TEXT NOT NULL,
    created TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP, source_quote TEXT, receipt_id TEXT,
    PRIMARY KEY(company,id), UNIQUE(company,kind,number),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id),
    FOREIGN KEY(company,source_quote) REFERENCES sales_documents(company,id),
    FOREIGN KEY(company,receipt_id) REFERENCES receipts(company,id)
);
CREATE TABLE sales_document_lines (
    company TEXT NOT NULL, document TEXT NOT NULL, position INTEGER NOT NULL CHECK (position>0),
    order_id TEXT, quote_id TEXT, list_price BIGINT NOT NULL CHECK (list_price>0),
    discount_per_unit BIGINT NOT NULL DEFAULT 0 CHECK (discount_per_unit>=0 AND discount_per_unit<list_price),
    sale_unit TEXT NOT NULL DEFAULT 'piece' CHECK (sale_unit IN ('piece','carton')),
    pack_size INTEGER NOT NULL DEFAULT 1 CHECK (pack_size>0),
    paid_qty BIGINT CHECK (paid_qty>0), bonus_qty BIGINT NOT NULL DEFAULT 0 CHECK (bonus_qty>=0),
    allocated_discount BIGINT NOT NULL DEFAULT 0 CHECK (allocated_discount>=0),
    price_tier TEXT NOT NULL DEFAULT 'standard' CHECK (price_tier IN ('standard','wholesale','retail')),
    PRIMARY KEY(company,document,position), UNIQUE(company,order_id), UNIQUE(company,quote_id),
    FOREIGN KEY(company,document) REFERENCES sales_documents(company,id),
    FOREIGN KEY(company,order_id) REFERENCES orders(company,id),
    FOREIGN KEY(company,quote_id) REFERENCES quotations(company,id),
    CHECK ((order_id IS NOT NULL AND quote_id IS NULL) OR (quote_id IS NOT NULL AND order_id IS NULL))
);
-- Deliberate deny-by-default for tenant DB principals until runtime authorization is ported.
ALTER TABLE commercial_products ENABLE ROW LEVEL SECURITY;
ALTER TABLE commercial_customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE commercial_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE sales_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE sales_document_lines ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON commercial_products,commercial_customers,commercial_policies,sales_documents,sales_document_lines FROM PUBLIC;
