---
name: inventory-supply-chain
description: Use for questions about stock and replenishment - on-hand quantity and value, inventory turns and days of inventory, GMROI, weeks of cover, stockouts and fill rate at SKU level, safety stock and reorder points, ageing and dead stock, shrinkage, supplier lead times, purchase orders and forecast accuracy. Owns stock quantities; hands delivery performance to operations-logistics.
---

# Inventory and supply chain analytics

Read `../../text-to-sql-report/SKILL.md` first: it owns the path, the read-only
guardrails and the report contract. This file owns the definitions.

## When this is the right skill

How much stock, how fast it moves, what it costs to hold, and what to order
next. Hand off:

- delivery dates, carrier performance, cost per shipment ->
  `../operations-logistics`
- sell-through and product revenue -> `../sales-ecommerce`
- the working-capital effect of stock -> `../finance-accounting`

## Read this in the schema first

`inventory_snapshots` (snapshot_date, sku, warehouse, quantity_on_hand,
unit_cost), `stock_movements` (sku, warehouse, movement_type, quantity, ts),
`products` (sku, category, unit_cost, list_price), `purchase_orders`
(supplier_id, ordered_at, expected_at, received_at), `suppliers` (name,
lead_time_days), `demand_history` or `sales` at SKU-day grain, `forecasts`
(sku, period, forecast_units).

Check the snapshot cadence first: daily snapshots allow real stockout
measurement, monthly snapshots do not.

## Metrics, with formulas

| Metric | Formula | Notes |
| --- | --- | --- |
| On-hand quantity | SUM(quantity_on_hand) at a snapshot date | per SKU and warehouse |
| Inventory value | SUM(quantity_on_hand * unit_cost) | at cost, not retail |
| Inventory turns | COGS for period / average inventory at cost | average of opening and closing, or mean of snapshots |
| Days of inventory (DIO) | days in period / turns, or (average inventory / COGS) * days | |
| GMROI | gross margin in currency / average inventory at cost | the retail standard; margin per unit of stock |
| Weeks of cover | on-hand units / average weekly units sold | forward-looking, uses recent demand |
| Stockout rate (SKU-days) | SKU-days with zero on-hand / total SKU-days | the honest version of "how often are we out" |
| Fill rate | units shipped / units ordered | demand-side view, hand the delivery side to operations |
| Lost-sales proxy | stockout SKU-days * average daily units of that SKU | an estimate, label it |
| Ageing | inventory value by days since last receipt (0-30, 31-60, 61-90, 90+) | |
| Dead stock | value with no sale in 90 days / total inventory value | state the window |
| Shrinkage | (book value - counted value) / book value | needs a count event |
| Forecast bias | SUM(forecast - actual) / SUM(actual) | sign: positive means over-forecast |
| WMAPE | SUM(|forecast - actual|) / SUM(actual) | preferred over MAPE when demand has zeros |
| MAPE | mean(|actual - forecast| / actual) | explodes near zero demand; report only for SKUs with stable volume |
| Safety stock | z * sqrt(LT * sigma_demand^2 + demand_avg^2 * sigma_LT^2) | z from the target service level |
| Reorder point | demand_avg * LT + safety stock | |
| EOQ | sqrt(2 * annual demand * order cost / annual holding cost per unit) | textbook, assumes steady demand |
| Supplier on-time | POs received by expected date / POs received | |
| Supplier lead time | median(received_at - ordered_at) | median, not mean |

Service-level z values, for reference: 90% = 1.28, 95% = 1.65, 97.5% = 1.96,
98% = 2.05, 99% = 2.33.

## Definitions that decide right vs wrong

- **Cost or retail.** Turns, DIO and GMROI use inventory at cost. Using retail
  value inflates turns by the margin.
- **Average inventory.** One snapshot is not an average. Use the mean of the
  snapshots in the period, or the average of opening and closing.
- **Stockouts are censored demand.** Sales cannot exceed stock, so a stockout
  makes the product look unpopular. Say so when ranking slow movers.
- **Zero stock vs negative stock.** Negative on-hand means a data problem
  (receipts not posted, transfers missing). Report the count of negative
  SKUs before computing rates.
- **Service level vs cycle service level.** The z above is the cycle service
  level (probability of no stockout in a cycle), not the fill rate. They are
  different numbers; do not use one to promise the other.
- **SKU-days.** Stockout rate needs a denominator that counts days, not SKUs.
  One SKU out for 30 days is worse than 30 SKUs out for one day.

## Mistakes that produce plausible-but-wrong numbers

1. Turns using revenue instead of COGS.
2. Average inventory from one month-end snapshot that happened to be a peak.
3. WMAPE on a subset of SKUs with no sales, which produces a divide-by-zero.
4. Stockout rate computed on monthly snapshots, which hides intra-month gaps.
5. Dead-stock windows of different lengths compared across reports.
6. Safety stock from a single supplier lead time with no variability.
7. Ignoring open purchase orders when asking "what do we need to order".
8. Comparing supplier lead times without separating first orders from repeats.

## Questions worth asking

Inventory value and turns by category; DIO trend; GMROI by category and top
SKUs; the SKUs with the highest stockout rate and their lost-sales estimate;
weeks of cover for the top 50 movers; ageing buckets; dead stock by category;
forecast bias by category; the SKUs below reorder point today; supplier
on-time and lead-time distribution; the ten largest open POs and their
expected dates.

## SQL patterns

Turns and DIO with an average over snapshots:

```sql
WITH snap AS (
  SELECT snapshot_date, SUM(quantity_on_hand * unit_cost) AS inv_value
  FROM inventory_snapshots
  WHERE snapshot_date >= DATE '2026-09-01' AND snapshot_date <= DATE '2026-11-30'
  GROUP BY snapshot_date
),
cogs AS (
  SELECT SUM(quantity * unit_cost) AS cogs
  FROM order_items oi
  JOIN orders o ON o.id = oi.order_id
  WHERE o.status IN ('completed','shipped')
    AND o.order_date >= DATE '2026-09-01' AND o.order_date < DATE '2026-12-01'
)
SELECT ROUND(AVG(snap.inv_value), 2) AS avg_inventory_value,
       ROUND(cogs.cogs, 2)            AS cogs_90d,
       ROUND(cogs.cogs / NULLIF(AVG(snap.inv_value), 0), 2) AS turns_90d,
       ROUND(90.0 / NULLIF(cogs.cogs / NULLIF(AVG(snap.inv_value), 0), 0), 1) AS dio_days
FROM snap, cogs
GROUP BY cogs.cogs;
```

Stockout rate over SKU-days:

```sql
WITH grid AS (
  SELECT snapshot_date, sku, SUM(quantity_on_hand) AS qty
  FROM inventory_snapshots
  WHERE snapshot_date >= DATE '2026-11-01' AND snapshot_date < DATE '2026-12-01'
  GROUP BY snapshot_date, sku
)
SELECT COUNT(*) AS sku_days,
       SUM(CASE WHEN qty <= 0 THEN 1 ELSE 0 END) AS stockout_sku_days,
       ROUND(100.0 * SUM(CASE WHEN qty <= 0 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 2) AS stockout_pct
FROM grid;
```

## What a useful report looks like

Answer sentence with the metric, the period and the comparison ("inventory
turns were 5.4 over the last 90 days, against 6.1 a year earlier, with 41 SKUs
out of stock on at least one day"). Table by category with value, turns, DIO
and stockout rate. Bar chart for turns by category; line for DIO trend. Method
note stating the cost basis, the averaging method, the snapshot cadence and how
negative stock was handled.

## Sources

- Turns, DIO, GMROI: standard retail and inventory-management measures; the
  cost-basis choice is stated above because both cost and retail variants are
  in use.
- Safety stock, reorder point, EOQ and the service-level z values: standard
  inventory theory; the z table above is the normal distribution's inverse CDF
  at those service levels.
- WMAPE and forecast bias: standard forecast-accuracy measures; WMAPE is
  preferred when demand contains zeros.
