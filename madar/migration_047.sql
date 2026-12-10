ALTER TABLE orders ADD COLUMN expected_delivery_on TEXT;
ALTER TABLE orders ADD COLUMN delivery_schedule_revision INTEGER NOT NULL DEFAULT 0
    CHECK(delivery_schedule_revision>=0);
