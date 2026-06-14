# Data Quality Report

## Source
Loaded user-provided CSV files from data/raw.

## Raw Dataset Inventory
| dataset | rows | columns | missing_cells | duplicate_rows |
| --- | --- | --- | --- | --- |
| customers | 2400 | 9 | 1787 | 0 |
| orders | 10009 | 10 | 80 | 0 |
| support_tickets | 1921 | 8 | 0 | 0 |
| web_events | 2400 | 10 | 0 | 0 |
| campaigns | 0 | 0 | 0 | 0 |
| labels | 2400 | 4 | 0 | 0 |
| intervention_history | 2400 | 5 | 0 | 0 |

## Quality Findings
| area | issue | count | recommendation |
| --- | --- | --- | --- |
| orders | extreme order value over 1000 | 2083 | Winsorize or investigate B2B/test transactions. |
| orders | order date after snapshot | 1872 | Do not use these rows for modeling features. |
| orders | duplicate-like order records | 24 | Deduplicate before calculating frequency and monetary value. |
| customers | missing customer_id | 0 | Reject rows without a stable customer identifier. |
| orders | non-positive order value | 0 | Exclude from monetary features; inspect refunds and cancellation records. |
| customers | invalid age outside 13-100 | 0 | Treat as missing and fix source validation. |
| customers | missing region | 0 | Backfill from shipping address or mark as Unknown before segment reporting. |
| orders | unknown customer references | 0 | Repair joins or quarantine orphaned orders. |
| support_tickets | sentiment score outside -1 to 1 | 0 | Set invalid sentiment to missing and correct support extract validation. |
| support_tickets | ticket date after snapshot | 0 | Exclude future support data from training features. |
| support_tickets | unknown customer references | 0 | Quarantine tickets until identity stitching is corrected. |
| web_events | events after snapshot | 0 | Exclude from model features. |
| web_events | unknown customer references | 0 | Fix event identity mapping before customer-level aggregation. |
| campaigns | separate campaigns.csv not supplied | 0 | Campaign engagement is read from web_events_snapshot.csv when available. |
| labels | missing churn label | 0 | Exclude unlabeled rows from supervised model training. |
| labels | labels without customer record | 0 | Align label extract with customer master. |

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
| recency_band | churn_rate_pct |
| --- | --- |
| 0-30 | 12.85 |
| 31-60 | 30.81 |
| 61-90 | 42.34 |
| 91-180 | 66.77 |
| 181-365 | 76.08 |
| 365+ | 72.46 |

### Churn By Support Pressure
| support_band | churn_rate_pct |
| --- | --- |
| 0 | 47.36 |
| 1 | 49.08 |
| 2+ | 39.04 |
