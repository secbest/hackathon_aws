# Requirements Document

## Introduction

The ATM Cash Replenishment Trip Planner is a CLI-based pipeline for UOB's Operations Planning & Analytics (OPA) team. The system forecasts cash demand across 350+ ATMs in Singapore, identifies ATMs at risk of running below threshold, and generates an optimized next-day replenishment schedule as a CSV file. The schedule respects operational constraints including daily trip limits, priority mix ratios, once-a-day replenishment rules, and 14-day forced refill policies. The vendor receives the schedule by 4:30 PM daily.

## Glossary

- **Planner**: The ATM Cash Replenishment Trip Planner system
- **ATM Profile**: Static reference data describing each ATM (ID, location, cassette capacity, denomination mix, operating hours)
- **Cash Position**: Hourly snapshots of remaining cash levels per ATM
- **Vendor Report**: Daily operational report from the cash-in-transit vendor, available at T-1
- **ATM Transaction**: Daily aggregated withdrawal and deposit transaction data per ATM, available at T-2
- **Forecasting Engine**: The subsystem that predicts next-day cash demand per ATM
- **Risk Scorer**: The subsystem that assigns cash-out risk scores and priority labels to ATMs
- **Optimizer**: The subsystem that produces an optimized replenishment schedule using constraint programming
- **Priority P0**: Critical priority — ATM predicted to cash out before next replenishment window
- **Priority P1**: High priority — ATM predicted to fall below safety threshold within 24 hours
- **Priority P2**: Routine priority — ATM due for scheduled or 14-day forced refill
- **Refill Period**: The assigned replenishment slot: N (Night), P0, P1, or P2
- **Trip**: A single vendor visit to replenish one ATM
- **Forced Refill**: A mandatory replenishment triggered when an ATM has not been refilled for 14 consecutive days
- **Schedule Date**: The date for which the replenishment schedule applies (next business day)
- **Threshold**: The minimum acceptable cash level below which an ATM is considered at risk

## Requirements

### Requirement 1: Synthetic Data Generation

**User Story:** As a developer, I want the system to include realistic synthetic data generators, so that the pipeline is runnable end-to-end as a demo without real production data.

#### Acceptance Criteria

1. THE Planner SHALL generate synthetic ATM Profile data for a minimum of 350 ATMs including ATM ID, location coordinates, cassette capacity, denomination configuration, and operating hours.
2. THE Planner SHALL generate synthetic Cash Position snapshots at hourly intervals covering a minimum of 30 days of historical data.
3. THE Planner SHALL generate synthetic ATM Transaction records at daily granularity covering a minimum of 90 days of historical data.
4. THE Planner SHALL generate synthetic Vendor Report records at daily granularity covering a minimum of 30 days of historical data.
5. WHEN synthetic data is generated, THE Planner SHALL produce realistic patterns including weekday/weekend variation, payday spikes, and location-based demand differences.

### Requirement 2: Demand Forecasting

**User Story:** As an OPA analyst, I want the system to forecast next-day cash demand per ATM, so that I can proactively identify ATMs that need replenishment.

#### Acceptance Criteria

1. WHEN the pipeline executes, THE Forecasting Engine SHALL produce a next-day cash demand prediction for each active ATM.
2. THE Forecasting Engine SHALL use historical ATM Transaction data and Cash Position snapshots as input features.
3. THE Forecasting Engine SHALL implement a threshold-based baseline model that triggers replenishment when projected remaining cash falls below the configured Threshold.
4. WHERE the ML forecasting upgrade is enabled, THE Forecasting Engine SHALL use time-series models (Prophet or XGBoost) trained on historical transaction patterns.
5. WHEN insufficient historical data exists for an ATM (fewer than 14 days), THE Forecasting Engine SHALL fall back to the threshold-based baseline model for that ATM.

### Requirement 3: Cash-Out Risk Scoring

**User Story:** As an OPA analyst, I want the system to score each ATM's risk of running out of cash, so that high-risk ATMs are prioritized for replenishment.

#### Acceptance Criteria

1. WHEN the Forecasting Engine completes predictions, THE Risk Scorer SHALL assign a numeric risk score between 0 and 100 to each ATM.
2. THE Risk Scorer SHALL classify each ATM into exactly one priority level: P0, P1, or P2 based on the computed risk score.
3. WHEN an ATM's predicted cash level falls below zero before the next replenishment window, THE Risk Scorer SHALL assign Priority P0 to that ATM.
4. WHEN an ATM's predicted cash level falls below the configured Threshold within 24 hours, THE Risk Scorer SHALL assign Priority P1 to that ATM.
5. WHEN an ATM has not been refilled for 14 consecutive days, THE Risk Scorer SHALL assign Priority P2 (Forced Refill) to that ATM regardless of predicted cash level.
6. WHEN an ATM does not meet P0, P1, or Forced Refill criteria, THE Risk Scorer SHALL assign Priority P2 to that ATM only if remaining trip capacity allows.

### Requirement 4: Trip Schedule Optimization

**User Story:** As an OPA analyst, I want the system to produce an optimized daily replenishment schedule, so that vendor trips are allocated efficiently within operational constraints.

#### Acceptance Criteria

1. WHEN the Risk Scorer completes scoring, THE Optimizer SHALL produce a replenishment schedule for the next day.
2. THE Optimizer SHALL limit the total number of scheduled trips to a maximum of 190 per day.
3. THE Optimizer SHALL allocate trips respecting the priority mix: approximately 65% P0, 25% P1, and 10% P2 of total daily trips.
4. THE Optimizer SHALL schedule each ATM for replenishment at most once per day.
5. THE Optimizer SHALL use the OR-Tools CP-SAT solver for constraint satisfaction.
6. WHEN the number of P0 ATMs exceeds the 65% allocation (approximately 124 trips), THE Optimizer SHALL prioritize all P0 ATMs and reduce P1 and P2 allocations proportionally.
7. WHEN the total number of ATMs requiring replenishment exceeds 190, THE Optimizer SHALL select ATMs by descending risk score within each priority tier.
8. THE Optimizer SHALL include all ATMs due for Forced Refill (14-day rule) in the schedule with Priority P2 designation.

### Requirement 5: Schedule Output

**User Story:** As an OPA analyst, I want the system to output the replenishment schedule as a CSV file, so that the vendor can receive it in a standardized format.

#### Acceptance Criteria

1. WHEN the Optimizer completes scheduling, THE Planner SHALL write the schedule to a CSV file.
2. THE Planner SHALL include the following columns in the output CSV: ATM ID, Schedule Date, and Refill Period (N/P0/P1/P2).
3. THE Planner SHALL name the output file using the pattern `schedule_YYYY-MM-DD.csv` where the date is the Schedule Date.
4. THE Planner SHALL sort the output CSV by Refill Period in the order P0, P1, P2, N.
5. THE Planner SHALL output the schedule for the next calendar day including weekends and public holidays.

### Requirement 6: CLI Pipeline Execution

**User Story:** As a developer or operator, I want the system to run as a single CLI command, so that it can be executed manually or scheduled via cron.

#### Acceptance Criteria

1. THE Planner SHALL execute as a single command via `python main.py`.
2. WHEN invoked, THE Planner SHALL run the pipeline stages sequentially: data loading → forecasting → risk scoring → optimization → CSV output.
3. WHEN the pipeline completes successfully, THE Planner SHALL print a summary to stdout including the number of trips scheduled per priority level and the output file path.
4. IF an unrecoverable error occurs during pipeline execution, THEN THE Planner SHALL log the error with sufficient context and exit with a non-zero status code.
5. WHEN invoked with a `--date` argument, THE Planner SHALL generate the schedule for the specified date instead of the default next calendar day.
6. WHEN invoked with a `--generate-data` flag, THE Planner SHALL regenerate synthetic data before running the pipeline.

### Requirement 7: Data Ingestion

**User Story:** As a developer, I want the system to load and validate input data from local files, so that the pipeline operates on consistent and complete datasets.

#### Acceptance Criteria

1. WHEN the pipeline starts, THE Planner SHALL load ATM Profile, Cash Position, Vendor Report, and ATM Transaction data from local CSV or Parquet files.
2. IF a required data file is missing, THEN THE Planner SHALL log an error identifying the missing file and terminate with a non-zero exit code.
3. IF a data file contains malformed rows, THEN THE Planner SHALL skip the malformed rows, log a warning with row count, and continue processing valid data.
4. THE Planner SHALL validate that Cash Position data is available for T-0 (current day) and ATM Transaction data is available for T-2 or more recent.
5. THE Planner SHALL validate that Vendor Report data is available for T-1 or more recent.
