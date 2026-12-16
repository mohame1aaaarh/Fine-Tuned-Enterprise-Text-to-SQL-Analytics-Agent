---
name: saas-subscriptions
description: Use for questions about recurring revenue and its movements - MRR and ARR, new, expansion, contraction and churned MRR, NRR and GRR, logo versus revenue churn, trial conversion, quick ratio, magic number, CAC payback, LTV and the Rule of 40. Overrides sales-ecommerce on any recurring-revenue figure.
---

# Subscriptions and SaaS analytics

Read `../../text-to-sql-report/SKILL.md` first: it owns the path, the read-only
guardrails and the report contract. This file owns the definitions.

## When this is the right skill

Anything billed on a recurring schedule, and the economics of keeping those
customers. Hand off:

- one-off orders and baskets -> `../sales-ecommerce`
- recognised revenue that must tie to the ledger -> `../finance-accounting`
- price realisation and discounting on renewals -> `../pricing-revenue`

## Read this in the schema first

`subscriptions` (id, account_id, plan, quantity, unit_price, billing_period,
started_at, ended_at, status), `invoices` (subscription_id, period_start,
period_end, amount, paid_at), `plans` (name, monthly_price, annual_price),
`mrr_movements` if the pipeline builds them, `trials` (account_id, started_at,
converted_at), `events` for product-side churn signals.

The decisive question: is a subscription stored with a billing period and an
amount, or with a normalised monthly value? Everything below assumes the
monthly-normalised form, and says how to build it if it is missing.

## Metrics, with formulas

| Metric | Formula | Notes |
| --- | --- | --- |
| MRR | SUM(monthly-normalised recurring charge) for active subscriptions at a point in time | annual contract / 12, quarterly / 3; exclude one-time and usage above a stated baseline |
| ARR | MRR * 12 | a run-rate, not bookings and not billings |
| New MRR | MRR from subscriptions starting in the period | first-time customers only |
| Reactivation MRR | MRR from a previously churned customer returning | not new |
| Expansion MRR | increase in MRR from existing customers (upgrade, seats, usage) | |
| Contraction MRR | decrease in MRR from existing customers (downgrade, seat loss) | |
| Churned MRR | MRR lost from cancellations | |
| MRR bridge | ending = starting + new + reactivation + expansion - contraction - churned | must reconcile; if it does not, the query is wrong |
| Gross revenue retention (GRR) | (starting MRR - churned - contraction) / starting MRR | capped at 100%, per customer then summed |
| Net revenue retention (NRR) | (starting MRR + expansion - contraction - churned) / starting MRR | can exceed 100% |
| Logo churn | customers churned / customers at period start | |
| Revenue churn | churned MRR / starting MRR | |
| Quick ratio | (new MRR + expansion MRR) / (churned MRR + contraction MRR) | |
| ARPA | MRR / active accounts | |
| CAC payback (months) | CAC / (ARPA * gross margin %) | new customers only |
| Magic number | net new ARR in the quarter / sales and marketing spend in the previous quarter | |
| LTV | ARPA * gross margin % / monthly churn rate | a heuristic, sensitive to the churn estimate |
| Rule of 40 | revenue growth % + profit margin % | profit = EBITDA or free cash flow, state which |
| Trial conversion | trials converted / trials started | cohort by trial start, matured window only |

## Definitions that decide right vs wrong

- **Per-customer retention.** NRR and GRR must be computed per customer and
  then summed. Aggregate revenue before comparing periods lets one big
  expansion hide ten small churns, and any investor-grade reader will recompute
  it per customer (SaaS Capital makes this point explicitly).
- **MRR is a snapshot, not a flow.** "MRR for November" means the value at a
  chosen instant: month start, month end, or the average. Pick one and say it.
- **ARR is not bookings and not billings.** Annual contract value is not cash
  collected and not recognised revenue.
- **One-time fees out.** Setup fees, professional services and overage above a
  committed baseline are not MRR unless the business defines them as recurring.
- **Cohort basis.** Trial conversion and churn cohorts must be by the event that
  starts the clock (trial start, subscription start), and only mature cohorts
  may be reported.
- **Churn timing.** A cancellation effective at period end is churned at the
  end of the period, not the day the notice arrived. State the convention.

## Mistakes that produce plausible-but-wrong numbers

1. Annual contracts added to MRR at full value.
2. NRR computed on totals instead of per customer, which flatters the number.
3. Logo churn and revenue churn reported interchangeably.
4. New MRR including reactivations, which hides a leaky funnel.
5. CAC payback without gross margin, which understates the payback period.
6. LTV with a churn rate from a single good month.
7. Trial conversion on trials that have not yet had time to convert.
8. MRR bridge that does not reconcile, caused by a status filter applied at
   one end of the period only.

## Questions worth asking

MRR and ARR at month end with the bridge; NRR and GRR by cohort and by plan;
logo versus revenue churn; expansion versus new as sources of growth; quick
ratio; ARPA trend; CAC payback by acquisition channel; magic number by quarter;
trial conversion by source; Rule of 40 with the profit definition stated; the
ten accounts with the largest contraction.

## SQL patterns

MRR bridge for a month, per subscription, then summed:

```sql
WITH start_mrr AS (
  SELECT subscription_id, SUM(monthly_amount) AS mrr
  FROM subscription_periods
  WHERE period_start <= DATE '2026-11-01' AND period_end > DATE '2026-11-01'
  GROUP BY subscription_id
),
end_mrr AS (
  SELECT subscription_id, SUM(monthly_amount) AS mrr
  FROM subscription_periods
  WHERE period_start <= DATE '2026-12-01' AND period_end > DATE '2026-12-01'
  GROUP BY subscription_id
),
joined AS (
  SELECT COALESCE(s.subscription_id, e.subscription_id) AS subscription_id,
         COALESCE(s.mrr, 0) AS mrr_start,
         COALESCE(e.mrr, 0) AS mrr_end
  FROM start_mrr s
  FULL OUTER JOIN end_mrr e ON e.subscription_id = s.subscription_id
)
SELECT ROUND(SUM(mrr_start), 2) AS starting_mrr,
       ROUND(SUM(mrr_end), 2)   AS ending_mrr,
       ROUND(SUM(CASE WHEN mrr_start = 0 AND mrr_end > 0 THEN mrr_end ELSE 0 END), 2) AS new_mrr,
       ROUND(SUM(CASE WHEN mrr_start > 0 AND mrr_end = 0 THEN -mrr_start ELSE 0 END), 2) AS churned_mrr,
       ROUND(SUM(CASE WHEN mrr_start > 0 AND mrr_end > mrr_start THEN mrr_end - mrr_start ELSE 0 END), 2) AS expansion_mrr,
       ROUND(SUM(CASE WHEN mrr_start > 0 AND mrr_end < mrr_start THEN mrr_end - mrr_start ELSE 0 END), 2) AS contraction_mrr
FROM joined;
```

Starting + new + expansion - contraction - churned must equal ending. Assert it.

GRR and NRR per customer, then summed (the correct order):

```sql
WITH per_customer AS (
  SELECT s.account_id,
         SUM(s.mrr) AS mrr_start,
         COALESCE(SUM(e.mrr), 0) AS mrr_end
  FROM start_mrr_by_account s
  LEFT JOIN end_mrr_by_account e ON e.account_id = s.account_id
  GROUP BY s.account_id
)
SELECT ROUND(100.0 * SUM(CASE WHEN mrr_end > mrr_start THEN mrr_start ELSE mrr_end END)
             / NULLIF(SUM(mrr_start), 0), 1) AS grr_pct,
       ROUND(100.0 * SUM(mrr_end) / NULLIF(SUM(mrr_start), 0), 1) AS nrr_pct
FROM per_customer;
```

SQLite has no `FULL OUTER JOIN`: emulate it with a `UNION` of the two key sets.

## What a useful report looks like

Answer sentence with the figure, the instant, and the comparison ("MRR ended
November at $412k, up 3.1% on October; NRR was 104% and GRR 91%"). Bridge table
with every movement and the reconciliation line. Line chart for MRR with the
bridge as a stacked bar for the last six months. Method note stating the
snapshot convention, what is excluded from MRR, and the per-customer retention
method.

## Sources

- NRR and GRR definitions and the per-customer computation: SaaS Capital,
  https://www.saas-capital.com/blog-posts/grrumbling-about-retention-metrics-or-pitfalls-in-measuring-saas-churn/
  and https://www.saas-capital.com/blog-posts/why-gross-churn-retention-is-the-preferred-standard-for-measuring-saas-retention/
- Rule of 40: Brad Feld, https://feld.com/archives/2015/02/rule-40-healthy-saas-company/
- Quick ratio, magic number, CAC payback and LTV: widely used SaaS operating
  heuristics, not accounting standards; the formulas above are the common ones
  and each carries its own assumptions.
