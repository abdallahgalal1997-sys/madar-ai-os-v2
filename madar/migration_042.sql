ALTER TABLE stock_transfers ADD COLUMN expected_on TEXT;
ALTER TABLE stock_transfers ADD COLUMN schedule_revision INTEGER NOT NULL DEFAULT 0 CHECK(schedule_revision>=0);
