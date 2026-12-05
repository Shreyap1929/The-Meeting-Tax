# Data pipeline

The Meeting Tax is a batch pipeline: synthetic data is generated once, cleaned and
loaded into SQLite/PostgreSQL, transformed into two marts with SQL, exported to CSV,
and served by a Streamlit app.

```mermaid
flowchart LR
    subgraph Raw
        A1["notebooks/01_generate_synthetic_data.ipynb"]
        A2[("data/raw/meetings_raw.csv<br/>data/raw/pulse_raw.csv")]
        A1 --> A2
    end

    subgraph Clean
        B1["notebooks/02_clean_and_load.ipynb"]
        B2[("data/processed/meetings_clean.csv<br/>data/processed/pulse_clean.csv")]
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
| Generate | `notebooks/01_generate_synthetic_data.ipynb` | seeded Faker config | `data/raw/meetings_raw.csv`, `data/raw/pulse_raw.csv` | attendee / employee-week |
| Clean | `notebooks/02_clean_and_load.ipynb` | raw CSVs | `meetings_clean.csv`, `pulse_clean.csv` | attendee / employee-week |
| Load | `scripts/02b_load_to_db.py` | `meetings_clean.csv`, `pulse_clean.csv` | `meeting_tax.db` | relational tables |
| Cost mart | `sql/meeting_cost_rollup.sql` | `meeting_attendees`, `employees`, `meetings` | `meeting_costs` | one row per meeting |
| Score mart | `sql/meeting_value_score.sql` | `meeting_costs` | `meeting_burn_scores` | one row per meeting |
| Serve | `app/streamlit_app.py` | 3 processed CSVs | dashboard | meeting / employee-week |

## Notes

- `data/raw/` and `data/processed/*` are gitignored; only the three CSVs the app
  needs are force-added via exceptions in `.gitignore`.
- `scripts/02b_load_to_db.py` reads `DATABASE_URL`. Without it, the loader falls
  back to SQLite at `data/processed/meeting_tax.db`.
- Notebook `01`/`02` resolve paths from the repository root; `03`/`04` resolve
  paths relative to `notebooks/`. Run each notebook from the directory it expects.
