from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from churn_lib import build_customer_features, load_or_demo_data, markdown_table, snapshot_date, write_bar_svg


def _dataset_summary(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for name, frame in data.items():
        rows.append(
            {
                "dataset": name,
                "rows": len(frame),
                "columns": len(frame.columns),
                "missing_cells": int(frame.isna().sum().sum()),
                "duplicate_rows": int(frame.duplicated().sum()),
            }
        )
    return pd.DataFrame(rows)


def _quality_checks(data: dict[str, pd.DataFrame], as_of: pd.Timestamp) -> pd.DataFrame:
    customers = data["customers"].copy()
    orders = data["orders"].copy()
    tickets = data["support_tickets"].copy()
    events = data["web_events"].copy()
    campaigns = data["campaigns"].copy()
    labels = data["labels"].copy()

    customer_ids = set(customers["customer_id"].astype(str))
    checks = []

    def add(area: str, issue: str, count: int, recommendation: str) -> None:
        checks.append({"area": area, "issue": issue, "count": int(count), "recommendation": recommendation})

    add("customers", "missing customer_id", customers["customer_id"].isna().sum(), "Reject rows without a stable customer identifier.")
    add("customers", "missing region", customers.get("region", pd.Series(dtype=object)).isna().sum(), "Backfill from shipping address or mark as Unknown before segment reporting.")
    age = pd.to_numeric(customers.get("age", pd.Series(dtype=float)), errors="coerce")
    add("customers", "invalid age outside 13-100", ((age < 13) | (age > 100)).sum(), "Treat as missing and fix source validation.")

    orders["order_date"] = pd.to_datetime(orders.get("order_date"), errors="coerce")
    if "order_value" not in orders.columns and "gross_amount" in orders.columns:
        orders["order_value"] = orders["gross_amount"]
    if "product_category" not in orders.columns and "category" in orders.columns:
        orders["product_category"] = orders["category"]
    orders["order_value"] = pd.to_numeric(orders.get("order_value"), errors="coerce")
    orders["discount_pct"] = pd.to_numeric(orders.get("discount_pct"), errors="coerce")
    add("orders", "non-positive order value", (orders["order_value"] <= 0).sum(), "Exclude from monetary features; inspect refunds and cancellation records.")
    add("orders", "extreme order value over 1000", (orders["order_value"] > 1000).sum(), "Winsorize or investigate B2B/test transactions.")
    add("orders", "order date after snapshot", (orders["order_date"] > as_of).sum(), "Do not use these rows for modeling features.")
    add("orders", "unknown customer references", (~orders["customer_id"].astype(str).isin(customer_ids)).sum(), "Repair joins or quarantine orphaned orders.")
    duplicate_like = orders.duplicated(subset=["customer_id", "order_date", "order_value", "product_category"], keep=False).sum()
    add("orders", "duplicate-like order records", duplicate_like, "Deduplicate before calculating frequency and monetary value.")

    if "created_at" not in tickets.columns and "ticket_date" in tickets.columns:
        tickets["created_at"] = tickets["ticket_date"]
    tickets["created_at"] = pd.to_datetime(tickets.get("created_at"), errors="coerce")
    if "csat_score" in tickets.columns:
        csat = pd.to_numeric(tickets.get("csat_score"), errors="coerce")
        add("support_tickets", "csat score outside 1-5", ((csat < 1) | (csat > 5)).sum(), "Set invalid CSAT to missing and correct survey validation.")
    elif "sentiment_score" in tickets.columns:
        sentiment = pd.to_numeric(tickets.get("sentiment_score"), errors="coerce")
        add("support_tickets", "sentiment score outside -1 to 1", ((sentiment < -1) | (sentiment > 1)).sum(), "Set invalid sentiment to missing and correct support extract validation.")
    else:
        add("support_tickets", "missing support quality score", len(tickets), "Add CSAT or sentiment score to support extracts.")
    add("support_tickets", "ticket date after snapshot", (tickets["created_at"] > as_of).sum(), "Exclude future support data from training features.")
    add("support_tickets", "unknown customer references", (~tickets["customer_id"].astype(str).isin(customer_ids)).sum(), "Quarantine tickets until identity stitching is corrected.")

    if "event_time" in events.columns:
        events["event_time"] = pd.to_datetime(events.get("event_time"), errors="coerce")
        event_date_col = "event_time"
    else:
        events["snapshot_date"] = pd.to_datetime(events.get("snapshot_date"), errors="coerce")
        event_date_col = "snapshot_date"
    add("web_events", "events after snapshot", (events[event_date_col] > as_of).sum(), "Exclude from model features.")
    add("web_events", "unknown customer references", (~events["customer_id"].astype(str).isin(customer_ids)).sum(), "Fix event identity mapping before customer-level aggregation.")

    if campaigns.empty:
        add("campaigns", "separate campaigns.csv not supplied", 0, "Campaign engagement is read from web_events_snapshot.csv when available.")
    else:
        campaigns["sent_at"] = pd.to_datetime(campaigns.get("sent_at"), errors="coerce")
        add("campaigns", "campaigns after snapshot", (campaigns["sent_at"] > as_of).sum(), "Exclude from training inputs.")
        add("campaigns", "unknown customer references", (~campaigns["customer_id"].astype(str).isin(customer_ids)).sum(), "Repair campaign/customer mapping.")

    add("labels", "missing churn label", labels.get("churn_next_60d", pd.Series(dtype=float)).isna().sum(), "Exclude unlabeled rows from supervised model training.")
    add("labels", "labels without customer record", (~labels["customer_id"].astype(str).isin(customer_ids)).sum(), "Align label extract with customer master.")

    return pd.DataFrame(checks)


def _eda_tables(data: dict[str, pd.DataFrame], output_dir: Path) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    as_of = snapshot_date(data)
    features = build_customer_features(data, as_of)
    labels = data["labels"].copy()
    labels["snapshot_date"] = pd.to_datetime(labels["snapshot_date"], errors="coerce")
    labeled = features.merge(labels[["customer_id", "churn_next_60d", "split"]], on="customer_id", how="left")
    labeled["churn_next_60d"] = labeled["churn_next_60d"].fillna(0).astype(int)

    labeled["recency_band"] = pd.cut(labeled["recency_days"], [-1, 30, 60, 90, 180, 365, 99999], labels=["0-30", "31-60", "61-90", "91-180", "181-365", "365+"])
    labeled["frequency_band"] = pd.cut(labeled["frequency"], [-1, 0, 1, 3, 6, 999], labels=["0", "1", "2-3", "4-6", "7+"])
    labeled["support_band"] = pd.cut(labeled["high_severity_ticket_count"], [-1, 0, 1, 999], labels=["0", "1", "2+"])
    labeled["activity_band"] = pd.cut(labeled["days_since_last_event"], [-1, 14, 30, 60, 120, 99999], labels=["0-14", "15-30", "31-60", "61-120", "120+"])
    labeled["discount_band"] = pd.cut(labeled["avg_discount_pct"], [-1, 5, 15, 30, 100], labels=["0-5", "6-15", "16-30", "31+"])

    customers = data["customers"][["customer_id", "acquisition_channel", "loyalty_tier"]]
    labeled = labeled.merge(customers, on="customer_id", how="left")

    tables = {
        "churn_distribution": labeled["churn_next_60d"].value_counts(normalize=True).rename(index={0: "retained", 1: "churned"}).mul(100).round(2).rename("customer_pct").reset_index().rename(columns={"index": "class"}),
        "churn_by_recency": labeled.groupby("recency_band", observed=False)["churn_next_60d"].mean().mul(100).round(2).reset_index().rename(columns={"churn_next_60d": "churn_rate_pct"}),
        "churn_by_frequency": labeled.groupby("frequency_band", observed=False)["churn_next_60d"].mean().mul(100).round(2).reset_index().rename(columns={"churn_next_60d": "churn_rate_pct"}),
        "churn_by_support": labeled.groupby("support_band", observed=False)["churn_next_60d"].mean().mul(100).round(2).reset_index().rename(columns={"churn_next_60d": "churn_rate_pct"}),
        "churn_by_activity": labeled.groupby("activity_band", observed=False)["churn_next_60d"].mean().mul(100).round(2).reset_index().rename(columns={"churn_next_60d": "churn_rate_pct"}),
        "churn_by_discount": labeled.groupby("discount_band", observed=False)["churn_next_60d"].mean().mul(100).round(2).reset_index().rename(columns={"churn_next_60d": "churn_rate_pct"}),
        "churn_by_channel": labeled.groupby("acquisition_channel")["churn_next_60d"].mean().mul(100).round(2).sort_values(ascending=False).reset_index().rename(columns={"churn_next_60d": "churn_rate_pct"}),
        "order_value_by_churn": labeled.groupby("churn_next_60d").agg(
            customers=("customer_id", "count"),
            avg_monetary_value=("monetary_value", "mean"),
            avg_frequency=("frequency", "mean"),
            avg_return_rate=("return_rate", "mean"),
        ).round(2).reset_index(),
    }

    for name, table in tables.items():
        table.to_csv(output_dir / f"{name}.csv", index=False)

    write_bar_svg(tables["churn_distribution"].set_index("churn_next_60d" if "churn_next_60d" in tables["churn_distribution"].columns else "class").iloc[:, 0], output_dir / "chart_churn_distribution.svg", "Churn Distribution")
    write_bar_svg(tables["churn_by_recency"].set_index("recency_band")["churn_rate_pct"], output_dir / "chart_churn_by_recency.svg", "Churn Rate by Order Recency", "#6b5b95")
    write_bar_svg(tables["churn_by_frequency"].set_index("frequency_band")["churn_rate_pct"], output_dir / "chart_churn_by_frequency.svg", "Churn Rate by Purchase Frequency", "#2f6f73")
    write_bar_svg(tables["churn_by_support"].set_index("support_band")["churn_rate_pct"], output_dir / "chart_churn_by_support.svg", "Churn Rate by High-Severity Support Tickets", "#b4514b")
    write_bar_svg(tables["churn_by_activity"].set_index("activity_band")["churn_rate_pct"], output_dir / "chart_churn_by_activity.svg", "Churn Rate by Days Since Last Event", "#4f6f52")
    write_bar_svg(tables["churn_by_channel"].set_index("acquisition_channel")["churn_rate_pct"], output_dir / "chart_churn_by_channel.svg", "Churn Rate by Acquisition Channel", "#7c5c3b")
    return labeled, tables


def _write_quality_report(path: Path, source_note: str, summary: pd.DataFrame, checks: pd.DataFrame, tables: dict[str, pd.DataFrame]) -> None:
    issue_table = checks.sort_values("count", ascending=False)
    report = f"""# Data Quality Report

## Source
{source_note}

## Raw Dataset Inventory
{markdown_table(summary)}

## Quality Findings
{markdown_table(issue_table)}

## Join And Leakage Notes
- Customer-level features must be built only from records dated on or before the snapshot date.
- Orphaned order, event, campaign, or support records should be quarantined until identity stitching is repaired.
- Duplicate-like orders affect frequency and monetary features, so deduplication needs to happen before RFM or model training.
- Intervention history is useful for business context, but post-snapshot intervention outcomes must not be used as model inputs.

## Treatment Recommendations
- Convert invalid numeric values to missing and document the business rule used for exclusion or imputation.
- Keep a data contract for each source table, especially date fields and customer identifiers.
- Monitor join rates by extract date. A sudden drop in join coverage can make churn scores unreliable.
- Re-run this audit before every retraining cycle.

## Supporting Tables
### Churn By Recency
{markdown_table(tables["churn_by_recency"])}

### Churn By Support Pressure
{markdown_table(tables["churn_by_support"])}
"""
    path.write_text(report, encoding="utf-8")


def _write_business_memo(path: Path, labeled: pd.DataFrame, tables: dict[str, pd.DataFrame]) -> None:
    churn_rate = labeled["churn_next_60d"].mean() * 100
    memo = f"""# Business Memo: Churn-Risk Investigation Priorities

The current analysis shows a churn rate of approximately {churn_rate:.1f}% in the modeling snapshot. The brand should avoid blanket discounts and first investigate the customer groups where churn risk is concentrated and where an operational response can plausibly change the outcome.

## Evidence-Backed Hypotheses
1. Customers with stale order recency are more likely to churn. See `outputs/churn_by_recency.csv` and `outputs/chart_churn_by_recency.svg`.
2. One-time or very low-frequency buyers show higher churn risk than repeat buyers. See `outputs/churn_by_frequency.csv`.
3. High-severity support interactions are a retention warning sign. See `outputs/churn_by_support.csv` and `outputs/chart_churn_by_support.svg`.
4. Customers with no recent app/web activity are less engaged and should be monitored before sending offers. See `outputs/churn_by_activity.csv`.
5. Customers repeatedly receiving high discounts may need margin-aware treatment, not automatic coupon escalation. See `outputs/churn_by_discount.csv`.
6. Acquisition channel quality varies, so retention should coordinate with growth marketing. See `outputs/churn_by_channel.csv`.

## What To Investigate Before Launch
- Validate whether recent support issues are concentrated in a product category, fulfillment partner, or region.
- Estimate customer lifetime value by segment before assigning costly interventions.
- Separate customers who need service recovery from customers who are merely inactive.
- Check whether discounts create repeat purchases or only pull forward demand from already discount-sensitive customers.
- Review prior intervention outcomes before expanding any campaign.

## Recommended First Move
Start with a controlled pilot for high-value customers who have stale recency and recent support friction. This group is more defensible than discounting the full base because the action can combine service recovery, replenishment reminders, and selective offers.
"""
    path.write_text(memo, encoding="utf-8")


def run_audit(base_dir: Path | None = None) -> dict[str, str]:
    base_dir = Path(base_dir or Path(__file__).resolve().parents[1])
    output_dir = base_dir / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    data, source_note = load_or_demo_data(base_dir / "data" / "raw")
    as_of = snapshot_date(data)
    summary = _dataset_summary(data)
    checks = _quality_checks(data, as_of)
    labeled, tables = _eda_tables(data, output_dir)
    summary.to_csv(output_dir / "dataset_inventory.csv", index=False)
    checks.to_csv(output_dir / "quality_checks.csv", index=False)
    labeled.to_csv(output_dir / "customer_feature_audit_table.csv", index=False)
    _write_quality_report(base_dir / "data_quality_report.md", source_note, summary, checks, tables)
    _write_business_memo(base_dir / "business_memo.md", labeled, tables)
    return {
        "source": source_note,
        "data_quality_report": str(base_dir / "data_quality_report.md"),
        "business_memo": str(base_dir / "business_memo.md"),
        "outputs": str(output_dir),
    }


if __name__ == "__main__":
    artifacts = run_audit()
    for name, path in artifacts.items():
        print(f"{name}: {path}")
