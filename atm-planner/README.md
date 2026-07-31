# ATM Cash Replenishment Trip Planner

**Hackathon Project — UOB Operational Planning & Analytics (OPA)**

> ℹ️ *Naming note: the glossary slide refers to the team as the "Operational Analytics Planning Team (OAP)". "OPA" is used throughout this repo for consistency with the problem statement.*

---

## 📌 Problem Statement

> "How can OPA decide which ATMs need cash, and when, so that customers always have access to cash, while minimising operational cost?"

---

## 🏦 Business Background

- UOB has **300+ ATMs** across Singapore, with a significant amount of cash withdrawn by thousands of customers every day.
- The **Operational Planning and Analytics (OPA)** team is responsible for planning cash replenishment trips for **350+ ATM machines** across Singapore, coordinating hundreds of Cash-in-Transit (CIT) trips daily.
- Ensuring ATMs always have cash available is called **Cash Replenishment (CR) Planning**.
- Today, this planning process relies heavily on **manual effort** and **simple demand estimates**, which is:
  - ⏳ Time-consuming
  - 📈 Difficult to handle at scale
  - 📉 Based on data that isn't up-to-date, leading to poorer accuracy

---

## 🎯 Business Objective

Build a **cash replenishment trip planner** using **ML/AI techniques** that produces replenishment schedules that are **just-in-time**.

| Replenished too early | Replenished too late |
|---|---|
| Trip is unnecessary and increases operational cost for OPA | ATM runs out of cash and customers are left unsatisfied |

---

## ✅ Success Criteria

- Cash replenishment process is **streamlined** to improve productivity.
- **Decrease** in the number of trips being planned.
- **ATMs should not run out of cash.**

---

## ⚙️ Operational Flow & Constraints

ATM replenishment plans are driven by cash-out risk, executed by vendors, and governed by tight operational and business rules.

### Operational Flow
1. ATMs at risk of running out of cash (i.e. hit the **threshold — 25% of ATM capacity**) are added to the next-day schedule.
2. A **third-party vendor** is engaged to replenish the ATMs according to the schedule.
3. The vendor replenishes ATMs according to their respective **priority windows**.

### Types of Trips
A **trip** is a visit made by the vendor to replenish an ATM.

| Scheduled Trip | Ad-hoc Trip |
|---|---|
| Planned by the OPA team for the vendor to follow | Unplanned, but highly urgent — needed to replenish or fix a machine |
| Triggered if: amount left in ATM is likely to run out by the next day | Triggered if: amount left has already fallen below the threshold |
| Triggered if: machine hasn't been replenished for the past 14 days (Biz Rule) | Triggered if: faulty machine, customer jam, etc. |

### How Vendors Replenish
- All **4 cartridges** are replaced during replenishment (any remaining cash is cleared).
- Vendor must receive the **next day's schedule by 4:30pm** every day — including weekends.
- **Vendor priority windows:**

| Priority | Time Window |
|---|---|
| P0 | 0000 – 0800 |
| P1 | 0800 – 1200 |
| P2 | 1200 – 0000 |

### Business Constraints
- ≤ **190 total trips per day** across all ATMs.
- ATMs **cannot be replenished more than once a day**.
- **Priority mix requirement:** P0: 65% | P1: 25% | P2: 10%
- **14-day business rule:** A machine must be refilled on Day 15 if it has been un-replenished for the last 14 days.

---

## 📖 Glossary (from briefing deck)

| Term | Definition |
|---|---|
| **Cash Position** | Current amount of cash available in the ATM |
| **Threshold** | Predefined cash level that triggers a need for replenishment — **25% of ATM capacity** |
| **Cash-out** | Situation where the ATM runs out of cash and cannot serve withdrawals |
| **Replenish** | Process of refilling the ATM with cash during a CIT visit |
| **Capacity** | The maximum amount of cash the ATM can hold |
| **Cartridge** | Physical cassette that holds cash of a specific denomination |
| **Standard Cash Config** | Default setup of cartridges and denominations in an ATM |
| **Amount** | Monetary value of cash (e.g. two $10 notes = $20) |
| **Notes Count** | Number of notes (e.g. two $10 notes = note count of 2) |
| **Planned Trip** | A scheduled visit following the standard servicing plan |
| **Ad-hoc Trip** | An unscheduled visit triggered by low cash or operational issues |
| **Vendor Priority Window** | Time period where vendor requests or constraints take priority (P0, P1, P2) |

---

## 📤 Expected Output

**Next day's replenishment schedule is planned today.**

Example — Today: `4 May 2026` → Output is the schedule for `5 May 2026`, covering **all machines**.

| ATM ID | Schedule Date | Refill Period |
|---|---|---|
| A001 | 5 May 2026 | P2 |
| A002 | 5 May 2026 | N |
| A003 | 5 May 2026 | P1 |
| A004 | 5 May 2026 | P0 |
| A005 | 5 May 2026 | N |
| ... | ... | ... |
| A350 | 5 May 2026 | N |

**Refill Period legend:**
| Code | Meaning |
|---|---|
| N | No trip needed |
| P0 | 0000 – 0800 |
| P1 | 0800 – 1200 |
| P2 | 1200 – 0000 |

- Schedule is generated daily and **sent to the vendor by 4:30pm**.
- This applies **every day, including weekends** (Mon schedule → covers Tue, Tue schedule → covers Wed, etc.).

---

## 📊 Data Used

| Dataset | Description | Update Frequency | Latest Available Data |
|---|---|---|---|
| **ATM Profile** | Details of ATMs | As needed | Latest |
| **Cash Position** | Hourly snapshots of cash remaining in ATMs | Hourly | Last hour |
| **Vendor** | Vendor's replenishment report | Daily | 1 day ago (T-1) |
| **ATM Txn** | Transactions of all ATMs | Daily | 2 days ago (T-2) |

> 💡 **Any Other Data?** If additional data is required for the solution, flag it for review — not all data sources may have been listed above.
> Flagged for review: **public holiday calendar** and **payday calendar** (used as forecast features in this solution).

---

## 🧩 Solution Approach

- [x] Demand forecasting model for cash withdrawal per ATM (Gradient Boosting, lag/seasonality features respecting T-2 txn latency)
- [x] Cash-out risk / threshold prediction — hourly cash trajectory projection vs the 25%-of-capacity threshold
- [x] Trip scheduling / optimisation engine respecting:
  - ≤190 trips/day cap
  - Priority mix (P0/P1/P2 = 65/25/10)
  - Once-a-day replenishment limit
  - 14-day forced refill rule
- [x] Output generation in required schedule format (all machines, N/P0/P1/P2)
- [x] Evaluation: 30-day backtest — trips saved vs. cash-out incidents vs. a manual-rule baseline

---

## 🛠️ Tech Stack

- **Language:** Python
- **ML/Modeling:** scikit-learn (HistGradientBoostingRegressor) for per-ATM demand forecasting
- **Optimisation:** greedy urgency-ranked slot allocation under trip-cap + priority-mix constraints
- **Data handling:** pandas, numpy · **Charts:** matplotlib
- **Environment:** VS Code / Kiro

---

## 🚀 Getting Started

```bash
# Clone the repo
git clone <repo-url>
cd <repo-name>

# Set up environment
python -m venv venv
source venv/bin/activate   # or venv\Scripts\activate on Windows
pip install -r requirements.txt

# Run the planner (generates data, trains model, backtests, outputs schedule + charts)
python main.py
```

---

## 📁 Project Structure

```
├── data/                  # Raw & processed data files (synthetic generators)
├── notebooks/             # EDA / experimentation
├── src/
│   ├── forecasting/       # Demand / cash position forecasting
│   ├── scheduling/        # Trip scheduling & optimisation logic
│   └── utils/             # Synthetic data generation, simulation
├── output/                # Generated replenishment schedules, charts, report
├── requirements.txt
└── README.md
```

---

## 👥 Team

*(add team members here)*
