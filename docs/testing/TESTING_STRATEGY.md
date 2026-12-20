# Testing Strategy

## Data tests
Archive integrity, supported file types, schema, required fields, duplicate IDs, referential integrity, numeric/time ranges and annotation-media references.

## Transformation tests
Unit tests for parsers and metrics, hand-checked golden samples, idempotent reruns, source-to-output lineage.

## Cricket analytics tests
Reconcile score totals; cover extras, wickets, innings boundaries, super overs, phase definitions, missing values and small samples.

## ML tests
Leakage checks, reproducible configuration, baseline comparison, metrics, calibration, error analysis and inference input validation.

## API tests
Request validation, filters, pagination, auth, error formats and response schema stability.

## Frontend tests
Navigation, search, loading/empty/error states, responsive layouts, keyboard accessibility and chart/filter correctness.

Use small synthetic fixtures in Git; do not commit large source datasets or copyrighted media. Record date, code revision, command, pass/fail counts, failures and skipped tests for each run.
