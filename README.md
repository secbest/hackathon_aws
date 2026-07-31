# ATM Cash Replenishment Trip Planner

**Hackathon Project — UOB Operational Planning & Analytics (OPA)**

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
1. ATMs at risk of running out of cash (i.e. hit the **threshold**) are added to the next-day schedule.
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

---

## 🧩 Solution Approach *(to be filled in by the team)*

- [ ] Demand forecasting model for cash withdrawal per ATM
- [ ] Cash-out risk / threshold prediction (which ATMs are likely to run low)
- [ ] Trip scheduling / optimisation engine respecting:
  - ≤190 trips/day cap
  - Priority mix (P0/P1/P2 = 65/25/10)
  - Once-a-day replenishment limit
  - 14-day forced refill rule
- [ ] Output generation in required schedule format
- [ ] Evaluation: cost savings (fewer trips) vs. cash-out incidents avoided

---

## 🛠️ Tech Stack *(placeholder — update as decided)*

- **Language:** Python
- **ML/Modeling:** e.g. scikit-learn / XGBoost / Prophet for demand forecasting
- **Optimisation:** e.g. OR-Tools / linear programming for trip scheduling
- **Data handling:** pandas, numpy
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

# Run the planner
python main.py
```

---

## 📁 Project Structure *(suggested)*

```
├── data/                  # Raw & processed data files
├── notebooks/             # EDA / experimentation
├── src/
│   ├── forecasting/       # Demand / cash position forecasting
│   ├── scheduling/        # Trip scheduling & optimisation logic
│   └── utils/
├── output/                # Generated replenishment schedules
├── requirements.txt
└── README.md
```

---

## 👥 Team

*(add team members here)*
