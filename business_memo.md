# Business Memo: Churn-Risk Investigation Priorities

The current analysis shows a churn rate of approximately 47.0% in the modeling snapshot. The brand should avoid blanket discounts and first investigate the customer groups where churn risk is concentrated and where an operational response can plausibly change the outcome.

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
