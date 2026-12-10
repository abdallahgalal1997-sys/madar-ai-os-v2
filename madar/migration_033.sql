CREATE TABLE purchase_documents (
    company TEXT NOT NULL,
    id TEXT NOT NULL,
    supplier TEXT NOT NULL,
    actor TEXT NOT NULL,
    note TEXT NOT NULL CHECK(length(note)<=250),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,supplier) REFERENCES suppliers(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE TABLE purchase_document_lines (
    company TEXT NOT NULL,
    document TEXT NOT NULL,
    order_id TEXT NOT NULL,
    line_no INTEGER NOT NULL CHECK(line_no>0),
    PRIMARY KEY(company,order_id),
    UNIQUE(company,document,line_no),
    FOREIGN KEY(company,document) REFERENCES purchase_documents(company,id),
    FOREIGN KEY(company,order_id) REFERENCES purchase_orders(company,id)
);
