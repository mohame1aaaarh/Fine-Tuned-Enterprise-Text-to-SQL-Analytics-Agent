---
name: pricing-revenue
description: Use for questions about price itself - list versus realised price, discount depth and discount mix, price waterfall, price bands, ARPU and revenue per unit, price elasticity, and whether a price change moved volume or revenue. Owns price and mix decomposition; hands recurring-revenue totals to saas-subscriptions and margin to finance-accounting.
---

# Pricing and revenue analytics

Read `../../text-to-sql-report/SKILL.md` first: it owns the path, the read-only
guardrails and the report contract. This file owns the definitions.

## When this is the right skill

Questions where price is the subject rather than the outcome: what we charged,
what we gave away, and what happens to volume when price moves. Hand off:

- total revenue and margin for a period -> `../finance-accounting`
- MRR/ARR and plan mix -> `../saas-subscriptions`
- cost of the discount in stock terms -> `../inventory-supply-chain`

## Read this in the schema first

Price lists (`price_list`, `list_price`, `currency`, `valid_from`,
`valid_to`), order lines (`unit_price`, `quantity`, `discount_pct`,
`discount_amount`, `promo_code`), invoices (`net_amount`, `rebate_amount`,
`payment_terms`), and product hierarchy for mix. Check whether `unit_price`
already includes a discount; if it does, you cannot compute discount depth
without the list price.

## Metrics, with formulas

| Metric | Formula | Notes |
| --- | --- | --- |
| List price | published price for the SKU and period | point-in-time: use the price valid on the order date |
| Realised (pocket) price | net revenue / units | after all discounts, rebates, freight and payment terms |
| Price realisation | realised price / list price | the single most useful pricing metric |
| Invoice discount % | discount amount / gross amount | before rebates and terms |
| Pocket-price leakage | (list price - realised price) / list price | the full waterfall, not just the visible discount |
| Discount depth | discount amount / list price, per line | |
| Discount incidence | lines with any discount / all lines | depth and incidence move separately |
| ASP | revenue / units | mix-sensitive |
| ARPU | revenue / active users or accounts | |
| Revenue per unit by band | revenue / units within a price band | |
| Price elasticity | % change in quantity / % change in price | estimate on like-for-like, see below |
| Revenue decomposition | volume effect + price effect + mix effect | must add up to the total change |
| Gross margin per unit | (realised price - unit cost) | the number a discount actually attacks |

Elasticity from transaction data, when it is defensible: regress log quantity on
log price with controls for seasonality, promotion and product:

```
ln(Q) = a + b * ln(P) + seasonality + promo + product fixed effects
```
`b` is the elasticity. Negative and above -1 means demand is inelastic (revenue
rises with price); below -1 means elastic.

## Definitions that decide right vs wrong

- **List price is a point in time.** Price lists change. Join on the order date
  against the price list validity window, not on today's price.
- **Realised price includes everything.** Visible discount, promotional
  rebate, volume rebate, freight allowance, early-payment terms, and free units.
  A waterfall that stops at the invoice discount overstates realisation.
- **Mix is not price.** If ASP falls while every SKU's price is flat, the mix
  shifted. Decompose before claiming a price effect.
- **Elasticity needs variation.** If price only ever moved with promotions,
  you are measuring the promotion, not the price. Say which.
- **Currency and tax.** Realised price excludes tax; comparisons across
  currencies need a stated rate.
- **Free units.** A "buy 3 get 1 free" line has an effective price per unit
  that is 25% lower; if the free unit is a separate zero-priced line, include it
  in the unit count.

## Mistakes that produce plausible-but-wrong numbers

1. Price realisation computed against the current price list rather than the
   historical one.
2. Discount depth averaged across lines without weighting by revenue.
3. Comparing ASP between two periods with different product mixes and calling
   it pricing.
4. Elasticity estimated across a period where a promotion changed both price
   and awareness.
5. Rebates and payment-term discounts omitted from the waterfall.
6. Revenue-per-unit computed including service or shipping lines.
7. A price test analysed before the test period ended.

## Questions worth asking

Price realisation by product and channel; the discount waterfall from list to
pocket; discount incidence and depth by sales rep or segment; revenue change
decomposed into volume, price and mix; the price bands that carry most revenue;
margin per unit by band; whether the last price change moved volume; ARPU trend
by plan; the lines with the deepest effective discount.

## SQL patterns

Price realisation with a point-in-time list price:

```sql
WITH lines AS (
  SELECT ol.order_id, ol.sku, ol.quantity, ol.unit_price, ol.discount_amount,
         ol.quantity * ol.unit_price - ol.discount_amount AS net_line
  FROM order_items ol
  JOIN orders o ON o.id = ol.order_id
  WHERE o.order_date >= DATE '2026-11-01' AND o.order_date < DATE '2026-12-01'
    AND o.status IN ('completed','shipped')
),
with_list AS (
  SELECT l.*, p.list_price
  FROM lines l
  JOIN price_list p
    ON p.sku = l.sku
   AND DATE '2026-11-01' >= p.valid_from
   AND (p.valid_to IS NULL OR DATE '2026-11-01' < p.valid_to)
)
SELECT SUM(net_line) / NULLIF(SUM(quantity * list_price), 0) AS price_realisation,
       SUM(net_line) / NULLIF(SUM(quantity), 0)                  AS realised_price_per_unit,
       SUM(quantity * list_price) / NULLIF(SUM(quantity), 0)     AS list_price_per_unit
FROM with_list;
```

Revenue decomposition (volume, price, mix) is cleaner outside SQL: pull revenue
and units by SKU for both periods, then compute in the report layer with the
standard three-factor decomposition. Say which factorisation you used, because
the interaction term can be allocated differently.

## What a useful report looks like

Answer sentence with the realisation figure, the period and the comparison
("price realisation was 87.4% of list in November, down from 91.0%, driven by a
deeper discount on the top three SKUs"). Waterfall table from list to pocket
price. Bar chart of realisation by product or channel. Method note naming the
price list version, what the waterfall includes, and the currency. For an
elasticity answer, the model, the controls, the coefficient with its interval,
and a plain statement that it is a correlation unless a test backs it.

## Sources

- Price waterfall and pocket price: standard pricing practice (McKinsey's
  pocket-price waterfall is the common reference); the components listed above
  are the usual ones.
- Price elasticity: the log-log specification is the standard constant-
  elasticity form in econometrics.
- Van Westendorp and conjoint: survey methods for willingness to pay, not
  derivable from transaction data; use them only when the question is about a
  price not yet charged.
