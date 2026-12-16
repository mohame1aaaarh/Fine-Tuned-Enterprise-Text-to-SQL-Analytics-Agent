---
name: sales-ecommerce
description: Use for questions about orders, revenue, units, baskets, discounts, returns, customer purchase behaviour, AOV, margin on sales, sell-through of products sold. Owns the definitions of order-level revenue and basket metrics; hands recurring-revenue questions to saas-subscriptions and stock questions to inventory-supply-chain.
---

# Sales and e-commerce analytics

Read `../../text-to-sql-report/SKILL.md` first: it owns the path, the read-only
guardrails and the report contract. This file owns the definitions.

## When this is the right skill

Orders, revenue, units, average order value, discounting, returns, repeat
purchase, customer value, product performance. Hand off:

- anything billed monthly on a plan -> `../saas-subscriptions`
- stock on hand, turns, stockouts -> `../inventory-supply-chain`
- which channel gets credit for an order -> `../marketing-attribution`
- whether revenue reaches the books (recognition, deferral, receivables) ->
  `../finance-accounting`

## Read this in the schema first

`orders` (status, order_date, ship_date, customer_id, currency,
discount_amount, shipping_fee, tax_amount), `order_items` (order_id, sku,
quantity, unit_price, unit_cost), `products` (category, cost_price, list
price), `customers` (created_at, country, segment), `refunds` or
`returns` (order_id, amount, reason, returned_at).

Before writing SQL, list the distinct values of `orders.status`. Cancelled,
failed, test and internal orders are the usual reason a total is wrong.

## Metrics, with formulas

All money figures are net of discounts and refunds unless the row says
otherwise. Currency is stated and never mixed.

| Metric | Formula | Notes |
| --- | --- | --- |
| Gross revenue | SUM(quantity * unit_price) over completed lines | before discount and returns |
| Net revenue | gross revenue - discounts - refunds - cancellations | the default "revenue" in this pack |
| Units | SUM(quantity) | exclude cancelled lines |
| Orders | COUNT(DISTINCT order_id) | one row per order, not per line |
| AOV | net revenue / orders | name the basket: per order, per customer, per visit |
| UPT | units / orders | units per transaction |
| ASP | net revenue / units | average selling price, mix-sensitive |
| Discount depth | discount amount / gross revenue | also per line: discount / list price |
| Return rate (units) | returned units / shipped units | same period, same SKUs |
| Return rate (orders) | orders with a return / delivered orders | different number, say which |
| Gross margin % | (net revenue - COGS) / net revenue | COGS from `unit_cost` or `cost_price`, not from list price |
| Gross margin per unit | (net revenue - COGS) / units | |
| Repeat purchase rate | customers with 2+ orders / customers with 1+ order | window matters: 90 days, 12 months |
| Purchase frequency | orders / distinct customers | over a stated window |
| Sell-through | units sold / (units sold + units on hand at period end) | period-scoped, per SKU or category |
| Revenue concentration | revenue from top 10% of customers / total revenue | |
| Simple CLV | AOV * purchase frequency * gross margin % * expected lifetime | state the lifetime assumption; it is an assumption, not a measurement |

## Definitions that decide right vs wrong

- **Which date.** `order_date` measures demand; `ship_date` measures
  fulfilment; `paid_at` measures cash. The question usually means order date.
  Say which one you used.
- **Which statuses.** Revenue means completed or shipped. Include pending only
  if the question is about pipeline, and then do not call it revenue.
- **Tax and shipping.** Net revenue excludes tax. Shipping charged to the
  customer is either revenue or a cost recovery, depending on the accounting
  policy: state the choice, do not mix.
- **Returns.** A refund can land in a later period than the sale. Either
  restate the sale period or report refunds as their own line; do not silently
  subtract December refunds from November revenue.
- **Cancelled orders** belong in the denominator of cancellation rate, never in
  revenue.
- **Currency.** Mixed-currency totals need a stated rate and date. If the data
  has one currency, assert it in the report.

## Mistakes that produce plausible-but-wrong numbers

1. **Join fan-out.** Summing `orders.discount_amount` after joining
   `order_items` multiplies the discount by the line count. Pre-aggregate the
   child table, then join.
2. **Counting lines as orders.** `COUNT(*)` on a joined query is a line count.
3. **Averaging percentages.** Average of daily margin is not monthly margin.
4. **AOV including cancelled orders** in the denominator but not in revenue.
5. **COGS from list price** instead of cost, which turns margin into a
   meaningless number.
6. **Sell-through without a period**: sell-through of all time tells you
   nothing about now.
7. **Comparing AOV across periods with different product mix** and calling the
   difference a price effect.
8. **Test and internal orders** left in the data.

## Questions worth asking

Revenue and margin by month, category, product, country; AOV trend and what
moved it (mix vs price vs discount); discount depth against margin by category;
return rate by product with the top offenders; repeat purchase within 90 days;
share of revenue from returning customers; revenue concentration; sell-through
by category; units per order distribution; revenue per customer segment.

## SQL patterns

Net revenue, margin and AOV for a month, aggregated before joining:

```sql
WITH line_agg AS (
  SELECT order_id,
         SUM(quantity * unit_price) AS gross_revenue,
         SUM(quantity * unit_cost)  AS cogs,
         SUM(quantity)              AS units
  FROM order_items
  GROUP BY order_id
),
scoped AS (
  SELECT o.id, o.customer_id, o.discount_amount,
         l.gross_revenue, l.cogs, l.units
  FROM orders o
  JOIN line_agg l ON l.order_id = o.id
  WHERE o.status IN ('completed','shipped')
    AND o.order_date >= DATE '2026-11-01'
    AND o.order_date <  DATE '2026-12-01'
)
SELECT COUNT(*) AS orders,
       ROUND(SUM(gross_revenue - discount_amount), 2) AS net_revenue,
       ROUND(SUM(cogs), 2) AS cogs,
       ROUND((SUM(gross_revenue - discount_amount) - SUM(cogs))
             / NULLIF(SUM(gross_revenue - discount_amount), 0) * 100, 2) AS gross_margin_pct,
       ROUND(SUM(gross_revenue - discount_amount) / NULLIF(COUNT(*), 0), 2) AS aov
FROM scoped;
```

Repeat purchase within 90 days, one row per customer:

```sql
WITH first_last AS (
  SELECT customer_id, MIN(order_date) AS first_order, MAX(order_date) AS last_order,
         COUNT(*) AS orders
  FROM orders
  WHERE status IN ('completed','shipped')
  GROUP BY customer_id
)
SELECT SUM(CASE WHEN orders >= 2 AND last_order > first_order + INTERVAL '90 days' THEN 1 ELSE 0 END) * 100.0
       / NULLIF(COUNT(*), 0) AS repeat_rate_90d_pct
FROM first_last;
```

In SQLite write the date arithmetic as
`julianday(last_order) - julianday(first_order) > 90`.

## What a useful report looks like

Answer sentence with the number, the period and the comparison ("November net
revenue was EGP 1.24M, up 8% on October, on 412 orders"). Table at the grain
asked for, with revenue, orders, margin % and the change. Bar chart for
categories, line for months. Method note naming the date column, the statuses
included and whether returns were netted. CSV with the same rows.

## Sources

- Revenue recognition and the distinction between bookings, billings and
  revenue: IFRS 15 / ASC 606 summaries, https://www.ifrs.org/issued-standards/list-of-standards/ifrs-15-revenue-from-contracts-with-customers/
- Gross margin and COGS definitions: standard managerial accounting; the
  formula used here is the common one, stated explicitly above.
- AOV, UPT, ASP, sell-through: retailer and e-commerce reporting conventions;
  definitions vary by retailer, so the formula is stated rather than assumed.
