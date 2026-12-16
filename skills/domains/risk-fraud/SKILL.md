---
name: risk-fraud
description: Use for questions about fraud, disputes and payment risk - fraud rate, chargeback and dispute rate, scheme monitoring ratios, authorisation and decline rates, false positives, manual review performance, recovery. Owns fraud denominators and the maturity lag; no other skill may define these metrics.
---

# Risk and fraud analytics

Read `../../text-to-sql-report/SKILL.md` first: it owns the path, the read-only
guardrails and the report contract. This file owns the definitions.

## When this is the right skill

Fraud, disputes, declines, and the cost of blocking the wrong customer. Hand
off:

- the revenue those transactions would have produced -> `../sales-ecommerce`
- the accounting treatment of a loss -> `../finance-accounting`

## Read this in the schema first

`transactions` (id, amount, currency, created_at, status, channel,
card_present, customer_id, device_id, ip_country, bin_country), `auth_attempts`
(transaction_id, attempted_at, result, decline_reason), `disputes` /
`chargebacks` (transaction_id, opened_at, reason_code, status, amount,
won), `risk_decisions` (transaction_id, decision, score, rules_hit,
reviewed_by, reviewed_at), `refunds`.

Three fields decide the whole domain: whether the table counts **attempts** or
**settled transactions**, whether the timestamp is the transaction date or the
dispute date, and whether amounts are in one currency.

## Metrics, with formulas

| Metric | Formula | Notes |
| --- | --- | --- |
| Fraud rate (count) | confirmed fraudulent transactions / total transactions | state the denominator: attempts or settled |
| Fraud rate (value) | fraudulent value / total value | usually higher than the count rate |
| Chargeback / dispute rate (count) | disputes opened / settled transactions | |
| Chargeback rate (value) | disputed value / settled value | |
| Scheme monitoring ratio | per the scheme's current rule, e.g. Visa VAMP ratio = (fraud TC40 count + dispute TC15 count) / settled transaction count (TC05) | check the current rule before quoting |
| Authorisation rate | approved / attempted | attempts, not settled |
| Decline rate | declined / attempted | split by reason |
| False positive rate | legitimate attempts declined / legitimate attempts | needs a label for "legitimate" |
| Precision (block rule) | confirmed fraud blocked / all blocked | |
| Recall (block rule) | confirmed fraud blocked / all fraud | |
| Manual review rate | transactions sent to review / transactions | |
| Review confirmation rate | reviews confirmed as fraud / reviews completed | a low rate means the queue is noise |
| Dispute win rate | disputes won / disputes closed | |
| Recovery rate | amount recovered / amount disputed | |
| Fraud per 1,000 transactions | fraud count / transactions * 1000 | the usual presentation |

## Definitions that decide right vs wrong

- **Maturity lag.** A dispute can arrive 30-120 days after the sale, and
  chargeback windows differ by scheme and reason code. A month's dispute rate is
  only final once its window has closed. Report immature cohorts as partial and
  never compare an immature month to a mature one.
- **Denominator.** Attempts, authorised transactions and settled transactions
  are three different populations. Scheme ratios use settled transactions.
  Authorisation rate uses attempts. Pick one, name it, keep it for every
  comparison in the report.
- **Confirmed fraud vs suspected.** A rule hit is not fraud. Only a confirmed
  case (chargeback with a fraud reason code, or an investigation outcome)
  belongs in the numerator.
- **Retries.** One declined attempt retried three times is one transaction and
  three attempts. Counting retries as separate attempts inflates the decline
  rate.
- **Currency.** Cross-border fraud rates in mixed currencies are meaningless
  without conversion; state the rate.
- **Card-present and card-not-present** have different base rates. Blending
  them hides where the risk is.

## Mistakes that produce plausible-but-wrong numbers

1. Fraud rate on attempts in the numerator and settled in the denominator.
2. Comparing a fresh month's dispute rate with a mature one.
3. Rule-hit counts presented as fraud counts.
4. Chargeback rate that double counts a representment as a second dispute.
5. Decline rate including legitimate insufficient-funds declines in the "fraud
   prevented" story.
6. False positive rate with no definition of legitimate, so it is really just
   "declines".
7. Recovery netted into fraud loss without saying so.
8. Quoting a scheme threshold from memory. Thresholds change; check the current
   programme rules before putting a number in a report.

## Questions worth asking

Fraud rate by month with cohort maturity; dispute rate by reason code and
channel; authorisation rate by issuer country or BIN country; decline reasons
ranked; false positives and review confirmation rate for the top rules;
dispute win rate and recovery; fraud per 1,000 transactions against the
scheme's monitoring ratio; the customers with the highest manual-review burden;
loss by product category.

## SQL patterns

Fraud rate by transaction month, with a maturity flag:

```sql
WITH tx AS (
  SELECT DATE_TRUNC('month', created_at)::date AS m,
         COUNT(*) AS settled,
         SUM(amount) AS settled_value
  FROM transactions
  WHERE status = 'settled'
    AND created_at >= DATE '2026-06-01'
  GROUP BY 1
),
fr AS (
  SELECT DATE_TRUNC('month', t.created_at)::date AS m,
         COUNT(*) AS fraud_count,
         SUM(t.amount) AS fraud_value
  FROM transactions t
  JOIN disputes d ON d.transaction_id = t.id
  WHERE d.reason_code LIKE 'fraud%'
  GROUP BY 1
)
SELECT tx.m, tx.settled, fr.fraud_count,
       ROUND(1000.0 * fr.fraud_count / NULLIF(tx.settled, 0), 2) AS fraud_per_1000,
       ROUND(100.0 * fr.fraud_value / NULLIF(tx.settled_value, 0), 3) AS fraud_value_pct,
       CASE WHEN tx.m > CURRENT_DATE - INTERVAL '120 days' THEN 'immature' ELSE 'mature' END AS maturity
FROM tx LEFT JOIN fr ON fr.m = tx.m
ORDER BY tx.m;
```

In SQLite use `strftime('%Y-%m-01', created_at)` for the month and
`date('now','-120 days')` for the cutoff.

## What a useful report looks like

Answer sentence with the rate, its denominator, the period and the comparison,
plus the maturity caveat ("fraud was 0.42 per 1,000 settled transactions in
September, against 0.51 in August; the September cohort is still maturing").
Table by month or channel with counts, value and rates. Line chart with the
immature months dashed or annotated. Method note naming the denominator
population, the fraud definition and the dispute window applied.

## Sources

- Visa Acquirer Monitoring Program (VAMP): the single monitoring ratio and its
  components, and the consolidation of the fraud and dispute monitoring
  programmes, https://corporate.visa.com/en/sites/visa-perspectives/security-trust/introducing-visa-acquirer-monitoring-program.html
  and https://corporate.visa.com/content/dam/VCOM/corporate/visa-perspectives/security-and-trust/documents/visa-acquirer-monitoring-program-fact-sheet-2025.pdf
- Chargeback reason codes and time limits: current scheme rules for Visa and
  Mastercard; these change, so re-check rather than quote from memory.
- Precision, recall and false positive rate: standard classification metrics.
