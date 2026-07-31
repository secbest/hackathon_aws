# Implementation Plan: ATM Cash Replenishment Trip Planner

## Overview

This plan implements a Python CLI pipeline that forecasts cash demand across 350+ ATMs, scores cash-out risk, and generates an optimized next-day replenishment schedule as a CSV. The implementation proceeds module-by-module following the pipeline's data flow: project scaffolding → synthetic data → ingestion → forecasting → risk scoring → optimization → output → CLI wiring.

## Tasks

- [ ] 1. Set up project structure and dependencies
  - [ ] 1.1 Create directory structure and package initialization
    - Create all directories: `src/data_generator/`, `src/ingestion/`, `src/forecasting/`, `src/scoring/`, `src/scheduling/`, `src/output/`, `data/`, `output/`, `tests/`
    - Add `__init__.py` files to `src/` and all subpackages
    - Add `tests/__init__.py`
    - _Requirements: 6.1_

  - [ ] 1.2 Create requirements.txt and shared types
    - Write `requirements.txt` with pinned versions: pandas, numpy, ortools, prophet (optional), xgboost (optional), pytest
    - Create `src/config.py` with `PipelineConfig` dataclass and `PipelineError` exception class
    - _Requirements: 6.1_

- [ ] 2. Implement synthetic data generator
  - [ ] 2.1 Implement ATM profile generation
    - Create `src/data_generator/generator.py` with `GeneratorConfig` dataclass
    - Implement `generate_atm_profiles()` producing 350+ ATMs with ID, lat/lon, cassette capacity, denomination config, operating hours, and cluster assignment
    - Write generated profiles to `data/atm_profiles.csv`
    - _Requirements: 1.1_

  - [ ] 2.2 Implement cash positions and transactions generation
    - Implement `generate_cash_positions()` producing hourly snapshots for 30+ days with weekday/weekend variation
    - Implement `generate_transactions()` producing daily records for 90+ days with payday spikes and location-based demand differences
    - Write to `data/cash_positions.csv` and `data/atm_transactions.csv`
    - _Requirements: 1.2, 1.3, 1.5_

  - [ ] 2.3 Implement vendor reports generation
    - Implement `generate_vendor_reports()` producing daily refill records for 30+ days
    - Write to `data/vendor_reports.csv`
    - _Requirements: 1.4_

  - [ ]* 2.4 Write property test for synthetic data temporal patterns
    - **Property 1: Synthetic data temporal patterns**
    - Verify weekday vs. weekend transaction volume is statistically different (p < 0.05) and different clusters have different mean demand levels
    - **Validates: Requirements 1.5**

- [ ] 3. Implement data ingestion and validation
  - [ ] 3.1 Implement data loader with malformed row handling
    - Create `src/ingestion/loader.py` with `PipelineData` dataclass and `DataValidationError`
    - Implement `load_csv_with_skip()` that loads CSV, skips malformed rows, logs warning with skipped row count
    - Implement `load_and_validate()` that loads all four data files (atm_profiles, cash_positions, transactions, vendor_reports)
    - Raise `PipelineError` with file name if a required file is missing
    - _Requirements: 7.1, 7.2, 7.3_

  - [ ] 3.2 Implement data freshness validation
    - Implement `validate_freshness()` ensuring Cash Position data is available for T-0, ATM Transactions for T-2 or more recent, Vendor Reports for T-1 or more recent
    - Raise `PipelineError` if freshness check fails
    - _Requirements: 7.4, 7.5_

  - [ ]* 3.3 Write property tests for data ingestion
    - **Property 20: Malformed row resilience** — loader skips exactly N malformed rows, logs count, returns only valid rows
    - **Property 21: Data freshness validation** — validator passes only when freshness constraints are met
    - **Property 19: Error exit code** — missing file results in non-zero exit and error log
    - **Validates: Requirements 7.2, 7.3, 7.4, 7.5**

- [ ] 4. Implement forecasting engine
  - [ ] 4.1 Implement baseline threshold model
    - Create `src/forecasting/baseline.py` with `ATMForecast` dataclass
    - Implement `baseline_forecast()`: compute average daily demand from history, project remaining cash, flag below_threshold and below_zero
    - Implement `has_sufficient_history()` checking for >= 14 days of transaction data
    - Implement `forecast_all()` that iterates all active ATMs, falls back to baseline for ATMs with <14 days history
    - _Requirements: 2.1, 2.2, 2.3, 2.5_

  - [ ] 4.2 Implement optional ML forecasting stub
    - Create `src/forecasting/ml_model.py` with a `ml_forecast()` function stub
    - When `use_ml=True` and ATM has sufficient history, call ML model; otherwise fall back to baseline
    - _Requirements: 2.4_

  - [ ]* 4.3 Write property tests for forecasting
    - **Property 2: Forecast completeness** — exactly one prediction per ATM, no skips, no duplicates
    - **Property 3: Threshold baseline correctness** — below_threshold flag matches whether projected remaining < threshold
    - **Property 4: Insufficient history fallback** — ATMs with <14 days history always use baseline model
    - **Validates: Requirements 2.1, 2.3, 2.5**

- [ ] 5. Checkpoint - Verify data pipeline stages
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 6. Implement risk scorer
  - [ ] 6.1 Implement risk scoring and priority assignment
    - Create `src/scoring/risk_scorer.py` with `Priority` enum and `ScoredATM` dataclass
    - Implement `compute_risk_score()` returning a value in [0, 100]
    - Implement `assign_priority()` applying P0/P1/P2 classification rules including forced refill (14-day rule)
    - Implement `score_all()` that processes all forecasts, computes days since last refill from vendor reports, and assigns priorities
    - P2 is assigned to non-P0/non-P1 ATMs only when remaining trip capacity allows
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

  - [ ]* 6.2 Write property tests for risk scorer
    - **Property 5: Risk score bounds** — all scores in [0, 100]
    - **Property 6: Exclusive priority classification** — exactly one priority per ATM
    - **Property 7: P0 classification rule** — predicted cash < 0 implies P0
    - **Property 8: P1 classification rule** — below threshold but not below zero implies P1
    - **Property 9: Forced refill classification** — 14+ days since refill implies P2
    - **Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5**

- [ ] 7. Implement trip schedule optimizer
  - [ ] 7.1 Implement CP-SAT optimizer with constraints
    - Create `src/scheduling/optimizer.py` with `ScheduleEntry` dataclass
    - Implement `build_model()` creating a CP-SAT model with: max 190 trips, priority mix (65/25/10), once-per-day uniqueness, forced refill inclusion
    - Implement `handle_p0_overflow()` to include all P0 ATMs when they exceed 124 and reduce P1/P2 proportionally
    - Implement `optimize_schedule()` that solves the model and returns a list of ScheduleEntry
    - Select ATMs by descending risk score within each tier when candidates exceed slots
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8_

  - [ ]* 7.2 Write property tests for optimizer
    - **Property 10: Trip count invariant** — total trips <= 190
    - **Property 11: Priority mix approximation** — within ±5% of 65/25/10 when sufficient candidates
    - **Property 12: Once-a-day replenishment uniqueness** — no duplicate ATM IDs
    - **Property 13: P0 overflow guarantee** — all P0 ATMs included when >124
    - **Property 14: Risk-score-based selection under overflow** — selected ATMs have higher scores than unselected in same tier
    - **Property 15: Forced refill inclusion guarantee** — all forced refill ATMs appear with P2
    - **Validates: Requirements 4.2, 4.3, 4.4, 4.6, 4.7, 4.8**

- [ ] 8. Implement CSV output writer
  - [ ] 8.1 Implement schedule writer
    - Create `src/output/writer.py` with `write_schedule()` and `format_filename()`
    - Write schedule to `output/schedule_YYYY-MM-DD.csv` with columns: atm_id, schedule_date, refill_period
    - Sort rows by refill_period in order: P0, P1, P2, N
    - Create output directory if it does not exist
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_

  - [ ]* 8.2 Write property tests for CSV writer
    - **Property 16: CSV output structure and sorting** — correct columns and sort order
    - **Property 17: Output filename and schedule date** — filename matches schedule date (D+1)
    - **Validates: Requirements 5.2, 5.3, 5.4, 5.5**

- [ ] 9. Checkpoint - Verify all module implementations
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 10. Implement CLI entry point and pipeline wiring
  - [ ] 10.1 Implement main.py with argument parsing and pipeline orchestration
    - Create `main.py` with argparse: `--date` (optional YYYY-MM-DD), `--generate-data` flag
    - Wire all pipeline stages sequentially: generate data (if flag) → load/validate → forecast → score → optimize → write CSV
    - Print summary to stdout with trip counts per priority level and output file path
    - Handle errors with logging and non-zero exit codes
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6_

  - [ ]* 10.2 Write property tests for CLI behavior
    - **Property 18: CLI date override** — `--date` argument overrides default next-day scheduling
    - **Property 19: Error exit code** — unrecoverable errors produce non-zero exit
    - **Property 22: Summary output completeness** — stdout contains trip counts and output path
    - **Validates: Requirements 6.3, 6.4, 6.5**

- [ ] 11. Final checkpoint - Full pipeline verification
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests validate universal correctness properties from the design document
- Unit tests validate specific examples and edge cases
- The ML forecasting module (4.2) is a stub; full Prophet/XGBoost integration is future work
- All inter-module data flows use pandas DataFrames or typed dataclasses as specified in the design

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2"] },
    { "id": 2, "tasks": ["2.1", "3.1"] },
    { "id": 3, "tasks": ["2.2", "2.3", "3.2"] },
    { "id": 4, "tasks": ["2.4", "3.3", "4.1"] },
    { "id": 5, "tasks": ["4.2", "4.3"] },
    { "id": 6, "tasks": ["6.1"] },
    { "id": 7, "tasks": ["6.2", "7.1"] },
    { "id": 8, "tasks": ["7.2", "8.1"] },
    { "id": 9, "tasks": ["8.2", "10.1"] },
    { "id": 10, "tasks": ["10.2"] }
  ]
}
```
