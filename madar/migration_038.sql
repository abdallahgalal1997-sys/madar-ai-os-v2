ALTER TABLE purchase_documents ADD COLUMN expected_on TEXT;
ALTER TABLE purchase_documents ADD COLUMN schedule_revision INTEGER NOT NULL DEFAULT 0 CHECK(schedule_revision>=0);
ALTER TABLE purchase_orders ADD COLUMN expected_on TEXT;
ALTER TABLE purchase_orders ADD COLUMN schedule_revision INTEGER NOT NULL DEFAULT 0 CHECK(schedule_revision>=0);
