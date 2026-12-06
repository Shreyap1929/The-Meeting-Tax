# Data pipeline

The Meeting Tax is a batch pipeline: synthetic data is generated once, cleaned and
loaded into SQLite/PostgreSQL, transformed into two marts with SQL, exported to CSV,
and served by a Streamlit app. All monetary values are **Indian rupees (INR)**.

```mermaid
flowchart LR
    subgraph Raw
        A1["scripts/01_generate_synthetic_data.py"]
        A2[("data/raw/employees.csv<br/>meetings_raw.csv<br/>pulse_raw.csv")]
        A1 --> A2
    end

    subgraph Clean
        B1["notebooks/02_clean_and_load.ipynb"]
        B2[("data/processed/meetings_clean.csv<br/>pulse_clean.csv")]
        A2 --> B1 --> B2
    end

    subgraph Warehouse
        C1["scripts/02b_load_to_db.py"]
        C2[("meeting_tax.db<br/>SQLite / PostgreSQL")]
        B2 --> C1 --> C2
        C3["sql/schema.sql"]
        C3 -.-> C1
    end

    subgraph Marts
        D1["sql/meeting_cost_rollup.sql"]
        D2["sql/meeting_value_score.sql"]
        C2 --> D1 --> D3[("meeting_costs.csv")]
        C2 --> D2 --> D4[("meeting_burn_scores.csv")]
        E0["scripts/03_build_marts.py"] -.-> D1
        E0 -.-> D2
    end

    subgraph Serve
        E1["app/streamlit_app.py"]
        D3 --> E1
        D4 --> E1
        B2 -->|pulse_clean.csv| E1
    end
```

A rendered version is in [`pipeline.svg`](./pipeline.svg).

## Stage contracts

| Stage | Script | Inputs | Outputs | Grain |
|---|---|---|---|---|
| Generate | `scripts/01_generate_synthetic_data.py` (called by notebook 01) | seeded Faker/NumPy config | `employees.csv`, `meetings_raw.csv`, `pulse_raw.csv` | employee / attendee / employee-week |
| Clean | `notebooks/02_clean_and_load.ipynb` | raw CSVs | `meetings_clean.csv`, `pulse_clean.csv` | attendee / employee-week |
| Load | `scripts/02b_load_to_db.py` | `employees.csv`, `meetings_clean.csv`, `pulse_clean.csv` | `meeting_tax.db` | relational tables |
| Cost mart | `sql/meeting_cost_rollup.sql` | `meeting_attendees`, `employees`, `meetings` | `meeting_costs` view | one row per meeting |
| Score mart | `sql/meeting_value_score.sql` | `meeting_costs` | `meeting_burn_scores` | one row per meeting |
| Export | `scripts/03_build_marts.py` | SQLite DB + SQL marts | `meeting_costs.csv`, `meeting_burn_scores.csv` | one row per meeting |
| Serve | `app/streamlit_app.py` | 3 processed CSVs | dashboard | meeting / employee-week |

## Key design decisions

- **Employees are exported, not reconstructed.** `employees.csv` is the source of
  truth for department, seniority, salary, and hourly rate. The loader no longer
  infers employees from attendance, so staff with zero meetings are preserved.
- **Recurring meetings are real series.** Each `recurring_series_id` has a fixed
  department, type, duration, attendee set, weekday, and a weekly or biweekly
  cadence. Occurrences therefore repeat with the same people on regular dates.
- **Pulse hours come from the meeting log.** Weekly `hours_in_meetings` are the sum
  of each employee's attendee rows after the notebook-02 cleaning rules
  (dedupe, median duration imputation, 240-minute cap). Productivity and burnout
  are then driven by those observed hours, with a decline above 10 hours/week.
- **INR only.** No USD conversion and no US benchmark. The generator sanity-checks
  meeting spend as a share of payroll instead.

## Regenerating the app data

```bash
python scripts/01_generate_synthetic_data.py
# execute notebooks/02_clean_and_load.ipynb (or run its cells from the repo root)
python scripts/02b_load_to_db.py
python scripts/03_build_marts.py
```

`02b_load_to_db.py` uses `DATABASE_URL` when set and otherwise falls back to
`data/processed/meeting_tax.db`. `03_build_marts.py` reads that SQLite database and
adds `department_name` for the app.

## Notes

- `data/raw/` and `data/processed/*` are gitignored; only the three CSVs the app
  needs are force-added via exceptions in `.gitignore`.
- Notebook `02` resolves paths from the repository root; `03`/`04` resolve paths
  relative to `notebooks/`. Run each notebook from the directory it expects.
