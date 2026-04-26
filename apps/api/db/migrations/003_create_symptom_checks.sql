CREATE TABLE IF NOT EXISTS symptom_checks (
  id VARCHAR(36) PRIMARY KEY,
  user_id VARCHAR(36) NOT NULL,
  symptoms TEXT NOT NULL,
  duration VARCHAR(40) NOT NULL,
  severity VARCHAR(20) NOT NULL,
  result_level VARCHAR(20) NOT NULL CHECK (result_level IN ('EMERGENCY', 'CONSULT', 'SELF_CARE')),
  possible_explanation TEXT NOT NULL,
  recommended_next_steps TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_symptom_checks_user_id ON symptom_checks(user_id);
