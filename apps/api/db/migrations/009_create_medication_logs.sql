CREATE TABLE IF NOT EXISTS medication_logs (
  id VARCHAR(36) PRIMARY KEY,
  medication_id VARCHAR(36) NOT NULL,
  user_id VARCHAR(36) NOT NULL,
  date VARCHAR(20) NOT NULL,
  action VARCHAR(20) NOT NULL CHECK (action IN ('taken', 'skipped')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_medication_logs_medication_id ON medication_logs(medication_id);
CREATE INDEX IF NOT EXISTS idx_medication_logs_user_id ON medication_logs(user_id);
CREATE INDEX IF NOT EXISTS idx_medication_logs_date ON medication_logs(date);
