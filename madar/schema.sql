CREATE TABLE users (
    id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, password TEXT NOT NULL,
    master INTEGER NOT NULL DEFAULT 0 CHECK (master IN (0,1))
);
CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
    expires INTEGER NOT NULL
);
CREATE TABLE companies (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE members (
    company TEXT NOT NULL REFERENCES companies(id), user_id TEXT NOT NULL REFERENCES users(id),
    role TEXT NOT NULL CHECK (role IN ('owner','accountant','rep')),
    PRIMARY KEY (company,user_id)
);
CREATE TABLE flows (
    company TEXT NOT NULL REFERENCES companies(id), version INTEGER NOT NULL CHECK (version > 0),
    approval INTEGER NOT NULL CHECK (approval IN (0,1)), actor TEXT NOT NULL REFERENCES users(id),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(company,version)
);
CREATE TABLE customers (
    company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL, name TEXT NOT NULL,
    rep TEXT REFERENCES users(id), PRIMARY KEY(company,id),
    FOREIGN KEY(company,rep) REFERENCES members(company,user_id)
);
CREATE TABLE products (
    company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL, name TEXT NOT NULL,
    price INTEGER NOT NULL CHECK(price > 0), stock INTEGER NOT NULL CHECK(stock >= 0),
    PRIMARY KEY(company,id)
);
CREATE TABLE orders (
    company TEXT NOT NULL, id TEXT NOT NULL, customer TEXT NOT NULL, product TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id), version INTEGER NOT NULL,
    qty INTEGER NOT NULL CHECK(qty > 0), total INTEGER NOT NULL CHECK(total > 0),
    status TEXT NOT NULL CHECK(status IN ('waiting','invoiced','paid')),
    PRIMARY KEY(company,id),
    FOREIGN KEY(company, customer) REFERENCES customers(company,id),
    FOREIGN KEY(company, product) REFERENCES products(company,id),
    FOREIGN KEY(company, version) REFERENCES flows(company,version)
);
CREATE TABLE moves (
    company TEXT NOT NULL, order_id TEXT NOT NULL, qty INTEGER NOT NULL CHECK(qty < 0),
    PRIMARY KEY(company,order_id), FOREIGN KEY(company,order_id) REFERENCES orders(company,id)
);
CREATE TABLE receipts (
    company TEXT NOT NULL, id TEXT NOT NULL, order_id TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id), amount INTEGER NOT NULL CHECK(amount > 0),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,id), FOREIGN KEY(company,order_id) REFERENCES orders(company,id)
);
CREATE INDEX receipt_order ON receipts(company,order_id);
CREATE TABLE journal (
    company TEXT NOT NULL REFERENCES companies(id), kind TEXT NOT NULL CHECK(kind IN ('invoice','receipt')),
    ref TEXT NOT NULL, debit TEXT NOT NULL, credit TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK(amount > 0), CHECK(debit <> credit),
    PRIMARY KEY(company,kind,ref)
);
CREATE TABLE commands (
    company TEXT NOT NULL REFERENCES companies(id), command_key TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id), fingerprint TEXT NOT NULL, result TEXT NOT NULL,
    PRIMARY KEY(company,command_key)
);
CREATE TABLE audit (
    id INTEGER PRIMARY KEY, company TEXT REFERENCES companies(id), actor TEXT NOT NULL REFERENCES users(id),
    action TEXT NOT NULL, subject TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE outbox (
    id INTEGER PRIMARY KEY REFERENCES audit(id), event TEXT NOT NULL,
    payload TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
