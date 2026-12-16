---
name: operations-logistics
description: Use for questions about fulfilment and delivery performance - on-time delivery, OTIF, fill rate, perfect order rate, cycle and lead times, backorders, warehouse throughput, carrier performance, cost per shipment, and SLA compliance on operational promises. Owns movement and service-level definitions; hands stock quantities to inventory-supply-chain.
---

# Operations and logistics analytics

Read `../../text-to-sql-report/SKILL.md` first: it owns the path, the read-only
guardrails and the report contract. This file owns the definitions.

## When this is the right skill

Whether things arrived, how fast, how complete, and what it cost to move them.
Hand off:

- stock on hand, turns, stockouts, replenishment -> `../inventory-supply-chain`
- the revenue or margin impact of a late order -> `../sales-ecommerce`
- support tickets about late deliveries -> `../customer-support` (count them
  there, measure the lateness here)

## Read this in the schema first

`orders` (promised_date, shipped_at), `shipments` (carrier, shipped_at,
delivered_at, tracking), `shipment_lines` (quantity shipped, quantity ordered),
`carriers`, `warehouses`, `delivery_events` (shipment_id, event_type,
event_time, exception_code), `costs` (per shipment: freight, handling,
packaging).

Two date fields decide most of this domain: the **promise date** the customer
was given and the **actual delivery date**. Confirm both exist and are
populated; a promise date that is null for 40% of orders cannot support an
on-time metric without saying so.

## Metrics, with formulas

| Metric | Formula | Notes |
| --- | --- | --- |
| On-time delivery % | shipments delivered on or before promise date / shipments delivered | state the tolerance (same day, 0 days) |
| In-full % | order lines shipped complete / order lines | |
| OTIF % | orders both on time and in full / orders | DHL: correct quantity at the agreed time |
| Perfect order rate | on-time * in-full * damage-free * correct documentation | multiplied, never averaged |
| Fill rate (units) | units shipped / units ordered | |
| Fill rate (lines) | lines shipped complete / lines ordered | |
| Order accuracy % | orders without a pick/pack error / orders | |
| Backorder rate | units backordered / units ordered | |
| Cycle time | ship time - order time | median, not mean |
| Lead time | delivery - order, for the customer | |
| Dock-to-stock | put-away time - receipt time | |
| Cost per shipment | total freight + handling + packaging / shipments | pooled, not averaged |
| Cost per unit shipped | total logistics cost / units | |
| Cost per delivered order | total logistics cost / delivered orders | |
| Carrier on-time % | on-time / delivered, per carrier | compare at equal volume and lane mix |
| Exception rate | shipments with an exception event / shipments | |
| Capacity utilisation | units handled / capacity | per warehouse, per day |
| Return processing time | refund or restock time - return received time | |

## Definitions that decide right vs wrong

- **Promise date vs requested date.** The promise is what the customer was
  told; the requested date is what they asked for. On-time means against the
  promise, unless the question says otherwise.
- **Partial shipments.** An order split into three shipments that all arrive on
  time is on time and not in full. OTIF requires both conditions in the same
  order.
- **Cancellations and undelivered shipments** leave the denominator of on-time
  delivery, but they belong in a separate "never delivered" count that the
  report shows. Dropping them silently makes performance look better.
- **Working days vs calendar days** for lead times; state which.
- **Averaging percentages.** Carrier on-time must be pooled
  (sum of on-time / sum of delivered), not the mean of daily rates.
- **Pooled cost.** Cost per shipment across carriers must divide total cost by
  total shipments; a mean of per-carrier averages weights a small carrier as
  heavily as a large one.

## Mistakes that produce plausible-but-wrong numbers

1. Orders with a null promise date silently excluded, inflating on-time %.
2. Counting an order as on time because one of its shipments was on time.
3. Comparing carriers without controlling for lane, weight or volume mix.
4. Using `delivered_at` from the carrier feed without checking the last update
   time; a stale feed shows in-transit as undelivered.
5. Measuring cycle time with the mean on a long tail, which hides the 90th
   percentile the customer feels.
6. Including internal transfers in customer delivery metrics.
7. Cost per shipment that omits the returns leg.

## Questions worth asking

OTIF by week, carrier and warehouse; on-time trend with the promise-date
tolerance stated; the worst 10 lanes by on-time; orders never delivered; median
and 90th percentile lead time; cost per shipment by carrier; exception rate by
reason code; fill rate by SKU for the top movers; backorders ageing.

## SQL patterns

OTIF per order, then pooled:

```sql
WITH order_level AS (
  SELECT o.id,
         MAX(CASE WHEN s.delivered_at IS NOT NULL
                   AND DATE(s.delivered_at) <= DATE(o.promised_date) THEN 1 ELSE 0 END) AS on_time,
         CASE WHEN SUM(sl.quantity_shipped) >= SUM(sl.quantity_ordered) THEN 1 ELSE 0 END  AS in_full
  FROM orders o
  JOIN shipments s      ON s.order_id = o.id
  JOIN shipment_lines sl ON sl.shipment_id = s.id
  WHERE o.order_date >= DATE '2026-11-01' AND o.order_date < DATE '2026-12-01'
    AND o.status <> 'cancelled'
    AND o.promised_date IS NOT NULL
  GROUP BY o.id
)
SELECT COUNT(*) AS orders,
       SUM(on_time) AS on_time_orders,
       SUM(in_full) AS in_full_orders,
       SUM(CASE WHEN on_time = 1 AND in_full = 1 THEN 1 ELSE 0 END) AS otif_orders,
       ROUND(100.0 * SUM(CASE WHEN on_time = 1 AND in_full = 1 THEN 1 ELSE 0 END)
             / NULLIF(COUNT(*), 0), 1) AS otif_pct
FROM order_level;
```

Report the count of orders dropped for a null promise date next to this.

Median lead time (PostgreSQL):

```sql
SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (
         ORDER BY EXTRACT(EPOCH FROM (delivered_at - shipped_at)) / 86400.0) AS median_days,
       PERCENTILE_CONT(0.9) WITHIN GROUP (
         ORDER BY EXTRACT(EPOCH FROM (delivered_at - shipped_at)) / 86400.0) AS p90_days
FROM shipments
WHERE delivered_at IS NOT NULL
  AND shipped_at >= DATE '2026-11-01';
```

SQLite has no `PERCENTILE_CONT`: order the rows and take the middle row with a
window function, or compute in the report layer.

## What a useful report looks like

Answer sentence with the metric, the period, the tolerance and the comparison
("OTIF was 91.4% in November, against 94.0% in October; 37 orders had no
promise date and are excluded"). Table by carrier or warehouse with volume,
on-time, in-full, OTIF. Line chart of weekly OTIF with the target as a rule.
Method note naming the promise date field, the tolerance and the excluded
population.

## Sources

- OTIF definition and formula: DHL Logistics of Things glossary,
  https://lot.dhl.com/glossary/on-time-in-full-otif/
- Perfect order and fill rate: standard supply-chain measures (APICS/ASCM
  body of knowledge); the multiplicative form above is the common definition.
