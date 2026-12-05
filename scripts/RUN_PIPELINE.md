# Rebuild the pipeline (PowerShell)

Run these steps from the repository root, in order. **Notebook 01 regenerates files in `data/raw/`; notebook 02 writes cleaned outputs in `data/processed/`. Both notebooks overwrite their output data.** Back up anything you need before running either notebook.

```powershell
Set-Location "C:\path\to\The Meeting Tax"
.\.venv-test\Scripts\Activate.ps1
```

## 1. Generate synthetic inputs

This step has a maintained script; notebook 01 is the interactive equivalent.

```powershell
python scripts/01_generate_synthetic_data.py
```

## 2. Clean inputs

Cleaning currently exists only in notebook 02 (there is no standalone cleaning script). The command below executes it but writes the executed notebook copy to TEMP; its cells still overwrite cleaned files in `data/processed/`.

```powershell
jupyter nbconvert --to notebook --execute notebooks/02_clean_and_load.ipynb --output-dir "$env:TEMP\meeting-tax-notebooks"
```

## 3. Load the database

This step is the loader script. The default SQLite database is `data/processed/meeting_tax.db`; set `DATABASE_URL` first to target another database.

```powershell
python scripts/02b_load_to_db.py
```

## 4. Export SQL marts safely

This step runs the SQL views and exports the app CSVs to a new TEMP folder by default. Use `--out` to choose another output folder. It compares exported results against the committed processed CSVs without overwriting them.

```powershell
python scripts/export_marts.py
```

Optional explicit output folder:

```powershell
python scripts/export_marts.py --out "$env:TEMP\meeting-tax-marts"
```

Notebook 03 (EDA) and notebook 04 (statistical analysis) are analysis-only; neither is a pipeline stage. Notebook 01 also remains available interactively, but the script above is the reproducible generation step.
