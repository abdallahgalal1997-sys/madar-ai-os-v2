CREATE TABLE supplier_invoice_receipts (
    company TEXT NOT NULL,
    receipt TEXT NOT NULL,
    invoice_receipt TEXT NOT NULL,
    PRIMARY KEY(company,receipt),
    FOREIGN KEY(company,receipt) REFERENCES supplier_receipts(company,id),
    FOREIGN KEY(company,invoice_receipt) REFERENCES supplier_invoices(company,receipt)
);
INSERT INTO supplier_invoice_receipts (company,receipt,invoice_receipt)
    SELECT company,receipt,receipt FROM supplier_invoices;
CREATE INDEX supplier_invoice_receipts_invoice ON supplier_invoice_receipts(company,invoice_receipt);
