CREATE TABLE sales_documents (
 company TEXT NOT NULL, id TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('orders','quotations')),
 number INTEGER NOT NULL CHECK(number>0), customer TEXT NOT NULL, actor TEXT NOT NULL,
 created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, source_quote TEXT, receipt_id TEXT,
 PRIMARY KEY(company,id), UNIQUE(company,kind,number),
 FOREIGN KEY(company,customer) REFERENCES customers(company,id),
 FOREIGN KEY(company,actor) REFERENCES members(company,user_id),
 FOREIGN KEY(company,source_quote) REFERENCES sales_documents(company,id),
 FOREIGN KEY(company,receipt_id) REFERENCES receipts(company,id)
);
CREATE TABLE sales_document_lines (
 company TEXT NOT NULL, document TEXT NOT NULL, position INTEGER NOT NULL CHECK(position>0),
 order_id TEXT, quote_id TEXT, list_price INTEGER NOT NULL CHECK(list_price>0),
 discount_per_unit INTEGER NOT NULL DEFAULT 0 CHECK(discount_per_unit>=0 AND discount_per_unit<list_price),
 PRIMARY KEY(company,document,position), UNIQUE(company,order_id), UNIQUE(company,quote_id),
 FOREIGN KEY(company,document) REFERENCES sales_documents(company,id),
 FOREIGN KEY(company,order_id) REFERENCES orders(company,id),
 FOREIGN KEY(company,quote_id) REFERENCES quotations(company,id),
 CHECK((order_id IS NOT NULL AND quote_id IS NULL) OR (quote_id IS NOT NULL AND order_id IS NULL))
);
