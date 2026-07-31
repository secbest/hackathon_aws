# Design Document: ATM Cash Replenishment Trip Planner

## Architecture Overview

The system is a Python CLI pipeline (`main.py`) that executes five sequential stages to produce a next-day ATM replenishment schedule. Each stage is a module with clear input/output contracts, enabling independent testing and future replacement (e.g., swapping the baseline forecasting model for Prophet/XGBoost).

```
┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│  Data Ingest │───▶│  Forecasting │───▶│ Risk Scoring │───▶│  Optimizer   │───▶│  CSV Output  │
│   (loader)   │    │   (engine)   │    │   (scorer)   │    │  (CP-SAT)    │    │   (writer)   │
└──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘
       ▲                                                                               │
       │                                                                               ▼
┌──────────────┐                                                              ┌──────────────┐
│  Synthetic   │                                                              │  output/     │
│  Data Gen    │                                                              │  schedule_   │
└──────────────┘                                                              │  YYYY-MM-DD  │
                                                                              └──────────────┘
```

## Project Structure

```
hackathon_aws/
├── main.py                       # CLI entry point
├── requirements.txt              # Python dependencies
├── data/                         # Input data (synthetic or real)
│   ├── atm_profiles.csv
│   ├── cash_positions.csv
│   ├── atm_transactions.csv
│   └── vendor_reports.csv
├── output/                       # Generated schedules
│   └── schedule_YYYY-MM-DD.csv
├── src/
│   ├── __init__.py
│   ├── data_generator/
│   │   ├── __init__.py
│   │   └── generator.py          # Synthetic data generators
│   ├── ingestion/
│   │   ├── __init__.py
│   │   └── loader.py             # Data loading and validation
│   ├── forecasting/
│   │   ├── __init__.py
│   │   ├── baseline.py           # Threshold-based baseline model
│   │   └── ml_model.py           # Optional Prophet/XGBoost model
│   ├── scoring/
│   │   ├── __init__.py
│   │   └── risk_scorer.py        # Risk scoring and priority assignment
│   ├── scheduling/
│   │   ├── __init__.py
│   │   └── optimizer.py          # OR-Tools CP-SAT optimizer
│   └── output/
│       ├── __init__.py
│       └── writer.py             # CSV schedule writer
├── tests/
│   ├── __init__.py
│   ├── test_generator.py
│   ├── test_loader.py
│   ├── test_forecasting.py
│   ├── test_risk_scorer.py
│   ├── test_optimizer.py
│   └── test_writer.py
└── notebooks/                    # Exploratory analysis
    └── exploration.ipynb
```

## Components

### 1. CLI Entry Point (`main.py`)

Parses command-line arguments and orchestrates the pipeline stages sequentially.

```python
import argparse
import sys
from datetime import date, timedelta

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ATM Cash Replenishment Trip Planner")
    parser.add_argument("--date", type=str, default=None,
                        help="Schedule date (YYYY-MM-DD). Defaults to next calendar day.")
    parser.add_argument("--generate-data", action="store_true",
                        help="Regenerate synthetic data before running pipeline.")
    return parser.parse_args()

def main() -> int:
    args = parse_args()
    schedule_date = (
        date.fromisoformat(args.date) if args.date
        else date.today() + timedelta(days=1)
    )
    try:
        if args.generate_data:
            generate_synthetic_data()
        data = load_and_validate(schedule_date)
        forecasts = forecast_demand(data)
        scored_atms = score_risk(forecasts, data)
        schedule = optimize_schedule(scored_atms, schedule_date)
        output_path = write_schedule(schedule, schedule_date)
        print_summary(schedule, output_path)
        return 0
    except PipelineError as e:
        logging.error(f"Pipeline failed: {e}")
        return 1
```

### 2. Synthetic Data Generator (`src/data_generator/generator.py`)

Generates realistic ATM data with temporal patterns and location-based variation.

```python
from dataclasses import dataclass
from typing import List
import numpy as np
import pandas as pd

@dataclass
class GeneratorConfig:
    num_atms: int = 350
    history_days_transactions: int = 90
    history_days_cash_positions: int = 30
    history_days_vendor_reports: int = 30
    payday_dates: List[int] = None  # Days of month with spikes

def generate_atm_profiles(config: GeneratorConfig) -> pd.DataFrame:
    """Generate ATM profile data with location clusters and varying capacities."""
    ...

def generate_cash_positions(profiles: pd.DataFrame, config: GeneratorConfig) -> pd.DataFrame:
    """Generate hourly cash position snapshots with weekday/weekend variation."""
    ...

def generate_transactions(profiles: pd.DataFrame, config: GeneratorConfig) -> pd.DataFrame:
    """Generate daily transactions with payday spikes and location variation."""
    ...

def generate_vendor_reports(profiles: pd.DataFrame, config: GeneratorConfig) -> pd.DataFrame:
    """Generate daily vendor refill reports."""
    ...
```

### 3. Data Ingestion (`src/ingestion/loader.py`)

Loads and validates input data files, enforcing freshness and structural requirements.

```python
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Optional
import pandas as pd

@dataclass
class PipelineData:
    atm_profiles: pd.DataFrame
    cash_positions: pd.DataFrame
    transactions: pd.DataFrame
    vendor_reports: pd.DataFrame

class DataValidationError(Exception):
    """Raised when data validation fails."""
    pass

def load_and_validate(schedule_date: date, data_dir: Path = Path("data")) -> PipelineData:
    """Load all required data files and validate freshness/structure."""
    ...

def validate_freshness(
    cash_positions: pd.DataFrame,
    transactions: pd.DataFrame,
    vendor_reports: pd.DataFrame,
    reference_date: date
) -> None:
    """Validate data freshness: Cash Position T-0, Transactions T-2, Vendor T-1."""
    ...

def load_csv_with_skip(filepath: Path, required_columns: List[str]) -> pd.DataFrame:
    """Load CSV, skip malformed rows, log warning with skipped row count."""
    ...
```

### 4. Forecasting Engine (`src/forecasting/baseline.py`)

Implements the threshold-based baseline model and optional ML upgrade path.

```python
from dataclasses import dataclass
from typing import List
import pandas as pd

@dataclass
class ATMForecast:
    atm_id: str
    predicted_demand: float        # Predicted next-day withdrawal amount
    projected_remaining: float     # Current cash - predicted demand
    below_threshold: bool          # Whether projected remaining < threshold
    below_zero: bool               # Whether projected remaining < 0
    model_used: str                # "baseline" or "ml"

MINIMUM_HISTORY_DAYS = 14
DEFAULT_THRESHOLD = 0.2  # 20% of cassette capacity

def forecast_all(
    data: "PipelineData",
    threshold_pct: float = DEFAULT_THRESHOLD,
    use_ml: bool = False
) -> List[ATMForecast]:
    """Produce a forecast for each active ATM."""
    ...

def baseline_forecast(
    atm_id: str,
    transactions: pd.DataFrame,
    current_cash: float,
    capacity: float,
    threshold_pct: float
) -> ATMForecast:
    """Threshold-based model: average daily demand projected forward."""
    ...

def has_sufficient_history(atm_id: str, transactions: pd.DataFrame) -> bool:
    """Check if ATM has >= 14 days of transaction history."""
    ...
```

### 5. Risk Scorer (`src/scoring/risk_scorer.py`)

Assigns numeric risk scores and priority classifications to each ATM.

```python
from dataclasses import dataclass
from enum import Enum
from typing import List

class Priority(Enum):
    P0 = "P0"  # Critical: predicted cash-out
    P1 = "P1"  # High: below threshold within 24h
    P2 = "P2"  # Routine: forced refill or capacity-based

@dataclass
class ScoredATM:
    atm_id: str
    risk_score: float              # 0-100
    priority: Priority
    forced_refill: bool            # True if 14-day rule triggered
    days_since_refill: int
    projected_remaining: float

def score_all(
    forecasts: List["ATMForecast"],
    vendor_reports: "pd.DataFrame",
    max_trips: int = 190
) -> List[ScoredATM]:
    """Score all ATMs and assign priorities."""
    ...

def compute_risk_score(forecast: "ATMForecast", days_since_refill: int) -> float:
    """Compute numeric risk score in [0, 100]."""
    ...

def assign_priority(
    risk_score: float,
    forecast: "ATMForecast",
    days_since_refill: int,
    remaining_capacity: int
) -> Priority:
    """Assign exactly one priority level based on scoring rules."""
    ...
```

### 6. Optimizer (`src/scheduling/optimizer.py`)

Uses OR-Tools CP-SAT solver to produce an optimized schedule respecting all constraints.

```python
from dataclasses import dataclass
from datetime import date
from typing import List
from ortools.sat.python import cp_model

MAX_DAILY_TRIPS = 190
PRIORITY_MIX = {"P0": 0.65, "P1": 0.25, "P2": 0.10}

@dataclass
class ScheduleEntry:
    atm_id: str
    schedule_date: date
    refill_period: str  # "P0", "P1", "P2", or "N"

def optimize_schedule(
    scored_atms: List["ScoredATM"],
    schedule_date: date
) -> List[ScheduleEntry]:
    """Produce optimized replenishment schedule using CP-SAT solver."""
    ...

def build_model(
    scored_atms: List["ScoredATM"],
    max_trips: int = MAX_DAILY_TRIPS
) -> cp_model.CpModel:
    """Build CP-SAT model with trip limit, priority mix, and forced refill constraints."""
    ...

def handle_p0_overflow(
    p0_atms: List["ScoredATM"],
    p1_atms: List["ScoredATM"],
    p2_atms: List["ScoredATM"],
    max_trips: int
) -> dict:
    """When P0 exceeds 65% allocation, include all P0 and reduce P1/P2 proportionally."""
    ...
```

### 7. CSV Writer (`src/output/writer.py`)

Writes the optimized schedule to a correctly formatted and sorted CSV file.

```python
from datetime import date
from pathlib import Path
from typing import List
import pandas as pd

PRIORITY_SORT_ORDER = {"P0": 0, "P1": 1, "P2": 2, "N": 3}
OUTPUT_COLUMNS = ["atm_id", "schedule_date", "refill_period"]

def write_schedule(
    schedule: List["ScheduleEntry"],
    schedule_date: date,
    output_dir: Path = Path("output")
) -> Path:
    """Write schedule to CSV, sorted by priority order. Returns output file path."""
    ...

def format_filename(schedule_date: date) -> str:
    """Generate filename: schedule_YYYY-MM-DD.csv"""
    return f"schedule_{schedule_date.isoformat()}.csv"
```

## Data Models

### ATM Profile

| Field | Type | Description |
|-------|------|-------------|
| atm_id | str | Unique ATM identifier |
| latitude | float | Location latitude |
| longitude | float | Location longitude |
| cassette_capacity | int | Max cash capacity in dollars |
| denomination_config | str | JSON string of denomination mix |
| operating_hours_start | int | Opening hour (0-23) |
| operating_hours_end | int | Closing hour (0-23) |
| cluster | str | Location cluster (CBD, residential, etc.) |

### Cash Position

| Field | Type | Description |
|-------|------|-------------|
| atm_id | str | ATM identifier |
| timestamp | datetime | Hourly snapshot timestamp |
| remaining_cash | float | Cash remaining in ATM |

### ATM Transaction

| Field | Type | Description |
|-------|------|-------------|
| atm_id | str | ATM identifier |
| date | date | Transaction date |
| total_withdrawals | float | Total withdrawals for the day |
| total_deposits | float | Total deposits for the day |
| transaction_count | int | Number of transactions |

### Vendor Report

| Field | Type | Description |
|-------|------|-------------|
| atm_id | str | ATM identifier |
| date | date | Refill date |
| refill_amount | float | Amount refilled |
| refill_time | datetime | Time of refill |

### Schedule Entry (Output)

| Field | Type | Description |
|-------|------|-------------|
| atm_id | str | ATM identifier |
| schedule_date | date | Date for replenishment |
| refill_period | str | One of: P0, P1, P2, N |

## Interfaces

### Pipeline Stage Contract

Each pipeline stage follows a functional pattern: takes immutable input, returns new output, raises `PipelineError` on failure.

```python
class PipelineError(Exception):
    """Base exception for pipeline stage failures."""
    def __init__(self, stage: str, message: str):
        self.stage = stage
        super().__init__(f"[{stage}] {message}")
```

### Configuration

```python
from dataclasses import dataclass, field
from typing import Dict

@dataclass
class PipelineConfig:
    max_daily_trips: int = 190
    priority_mix: Dict[str, float] = field(default_factory=lambda: {
        "P0": 0.65, "P1": 0.25, "P2": 0.10
    })
    threshold_pct: float = 0.20          # Cash threshold as fraction of capacity
    forced_refill_days: int = 14
    minimum_history_days: int = 14
    use_ml_forecast: bool = False
    data_dir: str = "data"
    output_dir: str = "output"
```

## Error Handling

| Error Scenario | Behavior |
|----------------|----------|
| Missing data file | Log error with filename, exit code 1 |
| Malformed CSV rows | Skip rows, log warning with count, continue |
| Stale data (freshness check fails) | Log error identifying which data is stale, exit code 1 |
| Optimizer infeasible | Log constraint conflict details, exit code 1 |
| Invalid CLI arguments | Print usage, exit code 2 |
| Insufficient ATM history (<14 days) | Fall back to baseline model, log info |

## Key Design Decisions

1. **Layered forecasting**: The baseline threshold model runs by default for all ATMs. ML models (Prophet/XGBoost) are opt-in via configuration and only used for ATMs with 14+ days of history. This ensures the system always produces output.

2. **Priority overflow handling**: When P0 ATMs exceed 65% allocation, the optimizer guarantees all P0 ATMs are scheduled. P1 and P2 slots are reduced proportionally rather than eliminated, ensuring forced refills still occur.

3. **CP-SAT over greedy**: Using OR-Tools CP-SAT provides provably optimal solutions within constraints vs. a greedy heuristic that may produce suboptimal allocations when constraints interact (e.g., forced refill vs. priority mix).

4. **Pandas DataFrames as transport**: All inter-stage data flows use pandas DataFrames or typed dataclasses. This enables easy inspection in notebooks and straightforward serialization.

5. **Deterministic scheduling**: For the same input data and date, the optimizer produces the same output. This enables reproducibility and testing.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Synthetic data temporal patterns

*For any* generated synthetic dataset, the mean weekday transaction volume SHALL be statistically different from the mean weekend transaction volume (p < 0.05), and ATMs in different location clusters SHALL have different mean demand levels.

**Validates: Requirements 1.5**

### Property 2: Forecast completeness

*For any* set of active ATMs with valid data, the Forecasting Engine SHALL produce exactly one prediction per ATM — no ATM is skipped and no ATM receives duplicate predictions.

**Validates: Requirements 2.1**

### Property 3: Threshold baseline correctness

*For any* ATM where projected remaining cash (current cash minus average daily demand) falls below the configured threshold, the baseline model SHALL flag `below_threshold = True`; for any ATM above threshold, it SHALL flag `below_threshold = False`.

**Validates: Requirements 2.3**

### Property 4: Insufficient history fallback

*For any* ATM with fewer than 14 days of transaction history, the Forecasting Engine SHALL use the baseline model (model_used == "baseline") regardless of whether ML mode is enabled.

**Validates: Requirements 2.5**

### Property 5: Risk score bounds

*For any* ATM processed by the Risk Scorer, the assigned risk score SHALL be a numeric value in the range [0, 100] inclusive.

**Validates: Requirements 3.1**

### Property 6: Exclusive priority classification

*For any* ATM processed by the Risk Scorer, it SHALL be assigned exactly one priority level from {P0, P1, P2} — never zero classifications, never multiple.

**Validates: Requirements 3.2**

### Property 7: P0 classification rule

*For any* ATM where the predicted remaining cash falls below zero before the next replenishment window, the Risk Scorer SHALL assign Priority P0 to that ATM.

**Validates: Requirements 3.3**

### Property 8: P1 classification rule

*For any* ATM where the predicted remaining cash falls below the configured threshold within 24 hours but does not fall below zero, the Risk Scorer SHALL assign Priority P1 to that ATM.

**Validates: Requirements 3.4**

### Property 9: Forced refill classification

*For any* ATM that has not been refilled for 14 or more consecutive days, the Risk Scorer SHALL assign Priority P2 regardless of predicted cash level or risk score.

**Validates: Requirements 3.5**

### Property 10: Trip count invariant

*For any* optimizer output schedule, the total number of entries (trips) SHALL be less than or equal to 190.

**Validates: Requirements 4.2**

### Property 11: Priority mix approximation

*For any* optimizer output where all priority tiers have sufficient candidates, the allocation SHALL be approximately 65% P0, 25% P1, and 10% P2 (within ±5 percentage points tolerance).

**Validates: Requirements 4.3**

### Property 12: Once-a-day replenishment uniqueness

*For any* optimizer output schedule, no ATM ID SHALL appear more than once — each ATM is scheduled at most once per day.

**Validates: Requirements 4.4**

### Property 13: P0 overflow guarantee

*For any* input where the count of P0 ATMs exceeds 124 (65% of 190), ALL P0 ATMs SHALL appear in the output schedule, and P1/P2 allocations SHALL be reduced to accommodate them.

**Validates: Requirements 4.6**

### Property 14: Risk-score-based selection under overflow

*For any* priority tier where candidates exceed available slots, the selected ATMs SHALL have risk scores greater than or equal to the risk scores of all unselected ATMs in that same tier.

**Validates: Requirements 4.7**

### Property 15: Forced refill inclusion guarantee

*For any* set of ATMs due for forced refill (14-day rule), ALL such ATMs SHALL appear in the optimizer output schedule with P2 designation.

**Validates: Requirements 4.8**

### Property 16: CSV output structure and sorting

*For any* generated schedule CSV, it SHALL contain columns (atm_id, schedule_date, refill_period) and rows SHALL be sorted by refill_period in the order P0, P1, P2, N.

**Validates: Requirements 5.2, 5.4**

### Property 17: Output filename and schedule date

*For any* execution date D, the output file SHALL be named `schedule_YYYY-MM-DD.csv` where YYYY-MM-DD equals D+1 (next calendar day), including when D is a Friday, Saturday, or any day of the week.

**Validates: Requirements 5.3, 5.5**

### Property 18: CLI date override

*For any* valid date string passed via `--date`, the output schedule_date and filename SHALL match the specified date rather than the default next calendar day.

**Validates: Requirements 6.5**

### Property 19: Error exit code

*For any* unrecoverable error condition (missing file, stale data, invalid input), the pipeline SHALL exit with a non-zero status code and log a message identifying the error source.

**Validates: Requirements 6.4, 7.2**

### Property 20: Malformed row resilience

*For any* input CSV containing N malformed rows interspersed with valid rows, the loader SHALL skip exactly the N malformed rows, log a warning containing the count N, and return a DataFrame containing only the valid rows.

**Validates: Requirements 7.3**

### Property 21: Data freshness validation

*For any* combination of input data timestamps, the freshness validator SHALL pass only when Cash Position data includes the current day (T-0), ATM Transaction data includes T-2 or more recent, and Vendor Report data includes T-1 or more recent.

**Validates: Requirements 7.4, 7.5**

### Property 22: Summary output completeness

*For any* successful pipeline execution, the stdout summary SHALL contain the count of trips per priority level (P0, P1, P2) and the output file path.

**Validates: Requirements 6.3**
