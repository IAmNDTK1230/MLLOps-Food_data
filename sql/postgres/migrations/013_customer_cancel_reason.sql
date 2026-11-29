-- Optional additive storage for customer cancellation reason. Owner must approve
-- applying to an accepted database; this task applies it only to isolated tests.
ALTER TABLE order_status_history ADD COLUMN IF NOT EXISTS cancellation_reason TEXT;
