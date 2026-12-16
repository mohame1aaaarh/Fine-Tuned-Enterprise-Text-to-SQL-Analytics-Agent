---
name: marketing-attribution
description: Use for questions about ad spend, channels, campaigns, impressions, clicks, CTR, CPC, CPM, conversion rate, CPA, CAC, ROAS, ROI, and which channel or campaign deserves credit for revenue. Owns channel and credit definitions; hands revenue and margin definitions to sales-ecommerce and finance-accounting.
---

# Marketing and attribution analytics

Read `../../text-to-sql-report/SKILL.md` first: it owns the path, the read-only
guardrails and the report contract. This file owns the definitions.

## When this is the right skill

Spend efficiency, channel performance, campaign comparison, customer
acquisition cost, and any question with the word "credit" or "attributed".
Hand off:

- the revenue figure itself -> `../sales-ecommerce` (or
  `../finance-accounting` if it reaches the books)
- on-site behaviour with no campaign attached -> `../web-analytics`
- subscription economics after acquisition -> `../saas-subscriptions`

## Read this in the schema first

`campaigns` (id, name, channel, start, end, budget), `ad_spend` (date,
campaign_id, spend, impressions, clicks, currency), and on the order or user
table the attribution columns that exist: `utm_source`, `utm_medium`,
`utm_campaign`, `first_touch_*`, `last_touch_*`, `referrer`, `coupon_code`.
Check whether spend is per day or per campaign lifetime, and whether the
currency matches the revenue table.

## Metrics, with formulas

| Metric | Formula | Notes |
| --- | --- | --- |
| Spend | SUM(spend) | same currency as revenue, stated rate |
| Impressions | SUM(impressions) | platform-reported |
| Clicks | SUM(clicks) | platform-reported; not sessions |
| CTR | clicks / impressions | |
| CPC | spend / clicks | |
| CPM | spend / impressions * 1000 | |
| Conversion rate | conversions / clicks | site-side: orders / sessions |
| CPA | spend / conversions | name the conversion: order, lead, trial |
| CAC | acquisition spend / new customers acquired | new = first order in the period |
| ROAS | attributed revenue / spend | gross revenue unless stated |
| Margin-adjusted ROAS | attributed gross margin / spend | the honest version |
| ROI | (attributed margin - spend) / spend | not the same as ROAS |
| Blended CAC | total marketing spend / total new customers | includes brand and organic |
| LTV:CAC | CLV / CAC | state the CLV method and window |
| Share of spend | channel spend / total spend | pairs with share of revenue |
| Incrementality | lift in a holdout vs control | only from an experiment |

## Definitions that decide right vs wrong

- **Attribution model.** Last-touch, first-touch, linear, position-based and
  data-driven give different numbers for the same orders. The data decides what
  you can compute: if only `utm_source` on the order exists, that is last
  touch. Say which model the number uses; a bare "ROAS by channel" is
  meaningless without it.
- **Platform-reported vs warehouse-joined.** Every platform claims the same
  conversion. Summing platform dashboards double counts. Prefer the
  warehouse-joined number, and never add platform totals across channels.
- **Window.** 7-day click, 1-day view, 28-day click all exist. State the window
  and keep it constant across the comparison.
- **New vs existing customers.** CAC needs new customers only. Revenue from
  returning customers in ROAS is fine if labelled, but it is not acquisition
  performance.
- **Currency and tax.** Platform spend in USD against revenue in EGP needs a
  stated rate and date.
- **Organic and direct** are channels. Leaving them out inflates paid
  efficiency.

## Mistakes that produce plausible-but-wrong numbers

1. **Summing platform-reported conversions** across channels.
2. **ROAS on gross revenue** with a 20% margin business: 4x ROAS can be
   unprofitable, 2x can be profitable.
3. **Clicks as the denominator** for site conversion: clicks and sessions are
   different populations.
4. **Averaging channel CPMs** instead of recomputing from total spend and
   impressions.
5. **Brand search counted as demand generation**, which makes brand spend look
   like the best performer.
6. **Comparing a partial month** of platform spend with a complete month of
   revenue.
7. **Calling attribution incrementality.** Credit assigned by a rule is not
   causation; only a holdout or geo test shows lift.

## Questions worth asking

Spend and attributed revenue by channel and month; CAC by channel against the
customer's first-90-day margin; ROAS trend with the attribution model named;
share of spend vs share of revenue; which campaigns exceed their budget; CPA
distribution across campaigns with small-spend campaigns flagged; new-customer
share by channel; margin-adjusted ROAS for the top channels.

## SQL patterns

Channel table with spend, attributed revenue and the ratios, last-touch from
the order's utm columns:

```sql
WITH spend AS (
  SELECT channel, SUM(spend) AS spend_usd
  FROM ad_spend
  WHERE spend_date >= DATE '2026-11-01' AND spend_date < DATE '2026-12-01'
  GROUP BY channel
),
rev AS (
  SELECT COALESCE(utm_source, 'direct') AS channel,
         SUM(net_revenue) AS revenue,
         COUNT(DISTINCT customer_id) AS buyers,
         SUM(CASE WHEN is_first_order THEN 1 ELSE 0 END) AS new_customers
  FROM orders
  WHERE status IN ('completed','shipped')
    AND order_date >= DATE '2026-11-01' AND order_date < DATE '2026-12-01'
  GROUP BY COALESCE(utm_source, 'direct')
)
SELECT s.channel, s.spend_usd, r.revenue,
       ROUND(r.revenue / NULLIF(s.spend_usd, 0), 2)             AS roas,
       ROUND(s.spend_usd / NULLIF(r.new_customers, 0), 2)       AS cac_usd
FROM spend s
LEFT JOIN rev r ON r.channel = s.channel
ORDER BY s.spend_usd DESC;
```

Note the `LEFT JOIN` direction: spend with no revenue must appear as a zero, not
disappear.

## What a useful report looks like

Answer sentence naming the model and the window ("last-touch, 30-day click:
paid social returned 2.1x on spend, below the 3.0x of paid search"). Table with
spend, revenue, ROAS, CAC, new customers per channel. Bar chart of ROAS, with a
second column for margin-adjusted ROAS when margin is available. Method note
stating the attribution model, the window, and the currency rate. Explicit
sentence that platform dashboards will not match these numbers and why.

## Sources

- Attribution models and their differences: platform documentation for Google
  Ads and Meta Ads attribution settings; the definitions above are the common
  industry set, stated explicitly.
- ROAS vs ROI: standard marketing-finance distinction; the margin adjustment is
  the finance-consistent version.
- CAC and LTV:CAC: widely used SaaS/e-commerce heuristics, not laws; the 3:1
  rule of thumb should be labelled as a heuristic when quoted.
