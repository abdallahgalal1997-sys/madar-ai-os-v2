INSERT INTO users(id,email,password,master)
VALUES('system:dispatch-overdue','system:dispatch-overdue','',0);

CREATE TABLE stock_dispatch_overdue_alerts (
    company TEXT NOT NULL,
    transfer TEXT NOT NULL,
    schedule_revision INTEGER NOT NULL CHECK(schedule_revision>=0),
    event_id INTEGER NOT NULL UNIQUE,
    PRIMARY KEY (company,transfer,schedule_revision),
    FOREIGN KEY (company,transfer) REFERENCES stock_dispatches(company,transfer),
    FOREIGN KEY (company,event_id) REFERENCES audit(company,id)
);

CREATE INDEX stock_transfers_expected_date ON stock_transfers(expected_on,company,id)
WHERE expected_on IS NOT NULL;
