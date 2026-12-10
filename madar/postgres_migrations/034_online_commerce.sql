-- Isolated checkout rehearsal; no tenant-principal grants or public HTTP.
CREATE TABLE online_products (
    company TEXT NOT NULL, product TEXT NOT NULL,
    published BOOLEAN NOT NULL DEFAULT FALSE,
    online_price BIGINT NOT NULL CHECK (online_price BETWEEN 1 AND 1000000000),
    collection TEXT NOT NULL CHECK (length(collection)<=80),
    description TEXT NOT NULL CHECK (length(description)<=2000),
    image_url TEXT NOT NULL CHECK (length(image_url)<=1000),
    revision BIGINT NOT NULL CHECK (revision>0),
    PRIMARY KEY(company,product), FOREIGN KEY(company,product) REFERENCES products(company,id)
);
CREATE TABLE online_offers (
    company TEXT NOT NULL REFERENCES companies(id), code TEXT NOT NULL,
    published BOOLEAN NOT NULL DEFAULT FALSE, title TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 120),
    quantity INTEGER NOT NULL CHECK (quantity BETWEEN 2 AND 30),
    fixed_total BIGINT NOT NULL CHECK (fixed_total BETWEEN 1 AND 1000000000),
    collection TEXT NOT NULL CHECK (length(collection)<=80),
    revision BIGINT NOT NULL CHECK (revision>0), PRIMARY KEY(company,code)
);
CREATE TABLE online_orders (
    company TEXT NOT NULL, document TEXT NOT NULL,
    channel TEXT NOT NULL DEFAULT 'ONLINE_STORE' CHECK (channel='ONLINE_STORE'),
    acquisition_source TEXT NOT NULL CHECK (acquisition_source IN ('ORGANIC','DIRECT_REFERRAL','AFFILIATE')),
    referral TEXT CHECK (length(referral) BETWEEN 1 AND 128),
    offer_code TEXT, offer_revision BIGINT CHECK (offer_revision>0),
    created TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,document), FOREIGN KEY(company,document) REFERENCES sales_documents(company,id),
    FOREIGN KEY(company,offer_code) REFERENCES online_offers(company,code),
    CHECK ((offer_code IS NULL) = (offer_revision IS NULL)),
    CHECK ((acquisition_source='ORGANIC') = (referral IS NULL))
);
ALTER TABLE online_products ENABLE ROW LEVEL SECURITY;
ALTER TABLE online_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE online_offers ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON online_products,online_orders,online_offers FROM PUBLIC;
