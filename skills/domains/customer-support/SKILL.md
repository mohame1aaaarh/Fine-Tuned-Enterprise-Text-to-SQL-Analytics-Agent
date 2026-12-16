---
name: customer-support
description: Use for questions about support operations and experience - ticket volume, first response and resolution time, SLA compliance, backlog and ageing, first contact resolution, reopen rate, CSAT, CES, NPS, contact rate and agent productivity. Owns service-desk definitions; hands delivery lateness to operations-logistics.
---

# Customer support analytics

Read `../../text-to-sql-report/SKILL.md` first: it owns the path, the read-only
guardrails and the report contract. This file owns the definitions.

## When this is the right skill

How many contacts, how fast they are answered, how well they are resolved, and
how customers rate them. Hand off:

- late deliveries as an operational metric -> `../operations-logistics`
- product usage that drives contacts -> `../product-ux`
- cost of support per subscription -> `../saas-subscriptions`

## Read this in the schema first

`tickets` (id, created_at, first_response_at, resolved_at, closed_at, status,
priority, channel, assignee, customer_id, reopened_count, sla_target,
sla_paused_at), `ticket_messages` (ticket_id, author_type, created_at),
`surveys` (ticket_id, sent_at, responded_at, csat_score, nps_score, ces_score),
`sla_policies` (priority, first_response_target, resolution_target,
business_hours).

Settle these before querying: are times in UTC or local, do SLA clocks pause
while waiting on the customer, and does `resolved_at` mean resolved or closed.

## Metrics, with formulas

| Metric | Formula | Notes |
| --- | --- | --- |
| Ticket volume | COUNT(tickets created in period) | state the channel filter |
| Contact rate | tickets / 100 orders or / 100 active customers | needs a denominator from another table |
| First response time (FRT) | first_response_at - created_at | report median and p90, not the mean |
| Resolution time | resolved_at - created_at | exclude open tickets, and say how many |
| First contact resolution (FCR) | tickets resolved on first contact with no reopen / resolved tickets | the definition needs a reopen rule |
| Reopen rate | tickets reopened / resolved tickets | |
| SLA compliance | tickets meeting target / tickets in scope | per priority, per clock |
| Backlog | open tickets at period end | with age buckets |
| Ageing | today - created_at for open tickets | p50 and p90 |
| Handle time (AHT) | talk + hold + after-call work / contacts | from agent events, not tickets |
| Occupancy | handle time / available time | |
| Deflection | self-serve resolutions / (self-serve + tickets) | needs self-serve data |
| CSAT | positive responses / responses | state the scale and the threshold (4-5 on 5, top-2-box) |
| NPS | %promoters (9-10) - %detractors (0-6) | response rate reported beside it |
| CES | mean of effort scores | state the scale direction |
| Response rate | responses / surveys sent | a CSAT without its response rate is not usable |
| Tickets per agent per day | resolved / agent-days | |

## Definitions that decide right vs wrong

- **Business hours vs calendar hours.** A 24-hour SLA on business hours is four
  working days. Use the SLA policy table, not elapsed wall-clock time.
- **Paused clocks.** If the clock pauses while waiting on the customer, the
  elapsed time must exclude the pause, or the metric measures the customer.
- **Open tickets have no resolution time.** Excluding them is correct only if
  the count and the age of the open ones are shown; otherwise the metric
  improves as the backlog grows.
- **Median and p90.** Support durations are heavily skewed by a few long
  tickets. A mean hides the experience most customers actually have.
- **Reopen rule.** FCR without a reopen rule is not comparable across teams.
- **CSAT scale direction.** 1-5 and 1-7 both exist, and some systems store
  inverted scales. Check the distribution before computing anything.
- **Survey bias.** Only the very happy and very unhappy answer. Always report
  the response rate and the response count.

## Mistakes that produce plausible-but-wrong numbers

1. Averaging daily SLA compliance instead of pooling tickets.
2. FRT computed from the first outbound message that a bot sent, which makes
   response time look excellent.
3. Resolution time including tickets resolved by automation with a zero
   duration, pulling the median down.
4. Backlog counted as open tickets including those waiting on the customer.
5. CSAT computed on a 1-10 scale with a 4-5 threshold copied from a 5-point
   survey.
6. NPS with passives counted as detractors.
7. Ticket volume compared across months with different channel mixes.
8. Time zones: created_at in local time and resolved_at in UTC gives negative
   durations; check for negative values explicitly.

## Questions worth asking

Volume and SLA compliance by week, priority and channel; FRT and resolution
median with p90; backlog and ageing; reopen rate trend; FCR by team; CSAT by
topic or tag with response rate; NPS with response count; contact rate per 100
orders; tickets per agent per day; top contact reasons and their trend.

## SQL patterns

Monthly volume with pooled SLA compliance and honest handling of open tickets:

```sql
WITH scoped AS (
  SELECT id, priority, created_at, first_response_at, resolved_at, status,
         CASE WHEN first_response_at IS NULL THEN 1 ELSE 0 END AS still_open,
         CASE WHEN first_response_at IS NOT NULL
               AND first_response_at <= created_at + INTERVAL '4 hours' THEN 1 ELSE 0 END AS frt_met
  FROM tickets
  WHERE created_at >= DATE '2026-11-01' AND created_at < DATE '2026-12-01'
    AND channel IN ('email','chat')
)
SELECT COUNT(*) AS tickets,
       SUM(still_open) AS no_first_response_yet,
       SUM(CASE WHEN first_response_at IS NOT NULL THEN 1 ELSE 0 END) AS answered,
       ROUND(100.0 * SUM(frt_met) / NULLIF(SUM(CASE WHEN first_response_at IS NOT NULL THEN 1 ELSE 0 END), 0), 1)
         AS frt_met_pct_of_answered
FROM scoped;
```

Median and p90 resolution time (PostgreSQL):

```sql
SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM (resolved_at - created_at))/3600) AS median_hours,
       PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM (resolved_at - created_at))/3600) AS p90_hours,
       COUNT(*) AS resolved_tickets
FROM tickets
WHERE resolved_at IS NOT NULL
  AND created_at >= DATE '2026-11-01' AND created_at < DATE '2026-12-01';
```

SQLite: use `(julianday(resolved_at) - julianday(created_at)) * 24` for hours
and a window-function median.

## What a useful report looks like

Answer sentence with the metric, the period and the comparison, and the caveat
in the same breath ("median first response was 42 minutes in November, up from
31, with 96% of answered tickets inside the 4-hour target; 88 tickets are still
unanswered"). Table by priority or channel with volume, FRT, resolution time
and SLA. Line chart for the trend, bar for the channel split. Method note
stating business-hours handling, the pause policy, the reopen rule and the
survey scale.

## Sources

- FCR, AHT, occupancy, SLA: standard service-desk measures (HDI and ITIL
  service-management bodies of knowledge); definitions vary, so the rule used
  is stated above.
- CSAT, CES and NPS: standard survey instruments; NPS uses the 0-10 scale with
  9-10 promoters and 0-6 detractors, passives excluded from both.
