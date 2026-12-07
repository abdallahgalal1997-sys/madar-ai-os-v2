CREATE TABLE customer_contacts (
    company TEXT NOT NULL, customer TEXT NOT NULL,
    phone TEXT NOT NULL CHECK(length(phone)<=16), address TEXT NOT NULL CHECK(length(address)<=250),
    revision INTEGER NOT NULL CHECK(revision>0),
    PRIMARY KEY(company,customer),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id)
);
