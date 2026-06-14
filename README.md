# Part 1 - Data Audit, EDA & Business Understanding

This folder audits the raw churn dataset, generates exploratory tables/charts, and writes the required business-facing reports.

## Expected Raw Files

Place these CSV files in `data/raw/`:

- `customers.csv`
- `orders.csv`
- `support_tickets.csv`
- `web_events_snapshot.csv`
- `churn_labels.csv`
- `intervention_history.csv`

The loader also accepts an optional event-level `web_events.csv` or optional `campaigns.csv` if a different extract is supplied.

If any file is missing, the script generates deterministic demo data so the project remains runnable.

## Run

```bash
pip install -r requirements.txt
python src/eda_audit.py
```

Or open and run `eda_audit.ipynb`.

## Outputs

- `data_quality_report.md`
- `business_memo.md`
- `outputs/*.csv`
- `outputs/*.svg`

The audit explicitly flags future-dated rows so model features can be restricted to information available on or before the snapshot date.
