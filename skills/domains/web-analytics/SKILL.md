---
name: web-analytics
description: Use for questions about website traffic and on-site behaviour - sessions and users, pageviews, engagement and bounce rate, channel grouping, landing pages, on-site conversion, and page performance metrics such as Core Web Vitals. Owns on-site session definitions; hands in-product behaviour to product-ux and campaign credit to marketing-attribution.
---

# Web analytics

Read `../../text-to-sql-report/SKILL.md` first: it owns the path, the read-only
guardrails and the report contract. This file owns the definitions.

## When this is the right skill

Traffic, on-site behaviour, and whether pages load well enough to be used.
Hand off:

- who gets credit for the visit and what it cost -> `../marketing-attribution`
- what a signed-in user does inside the product -> `../product-ux`
- orders and revenue -> `../sales-ecommerce`

## Read this in the schema first

`pageviews` / `events` (user_pseudo_id or user_id, session_id, event_name,
page_location, page_title, occurred_at, device_category, country, traffic_source,
medium, campaign), `sessions` if the pipeline builds them, `vitals` (url,
lcp_ms, inp_ms, cls, captured_at, device).

Before any metric, establish: is the data the raw event export or the
pre-aggregated GA4 report; are sessions already built; are internal traffic and
bots filtered.

## Metrics, with formulas

Definitions below follow GA4 where a GA4 definition exists, because that is
what most company databases are fed by. If the data comes from another
platform, check its definition before reusing the name.

| Metric | Formula | Notes |
| --- | --- | --- |
| Sessions | count of distinct sessions in the period | GA4 ends a session after 30 minutes of inactivity |
| Users | COUNT(DISTINCT user id) | active users = any session in the period |
| New users | users whose first session falls in the period | |
| Pageviews | count of page_view events | |
| Engaged session | a session lasting over 10 seconds, or with a key event, or with 2+ pageviews or screenviews | GA4 definition |
| Engagement rate | engaged sessions / sessions | GA4; `first_visit`, `first_open` and `session_start` are excluded from the engaged criteria even if marked as key events |
| Bounce rate | 1 - engagement rate (sessions that were not engaged / sessions) | GA4's bounce rate is the complement of engagement rate |
| Pages per session | pageviews / sessions | |
| Average session duration | total engaged time / sessions | GA4 reports average engagement time per active user, a different metric; say which |
| On-site conversion rate | sessions with a key event / sessions | not orders/clicks |
| Landing page conversion | sessions whose first page is X and convert / sessions landing on X | |
| New vs returning split | users by first-session date | |
| Channel grouping | derived from source and medium | state the mapping used |
| Core Web Vitals pass rate | URLs meeting LCP, INP and CLS thresholds at p75 / URLs measured | thresholds below |

Core Web Vitals thresholds, at the 75th percentile of page loads: LCP "good" at
2.5 seconds or less, INP "good" at 200 milliseconds or less, CLS "good" at 0.1
or less. Report the p75, not the average: an average hides the slow tail the
thresholds are about.

## Definitions that decide right vs wrong

- **Sessions are not users and not visits in another tool.** A session is a
  defined, engine-specific construct. Comparing a session count from one
  platform with another platform's visit count produces a number that looks
  like a drop and is not.
- **Engagement rate changed meaning.** Universal Analytics' bounce rate was a
  single-pageview session share. GA4's engagement rate is based on the engaged
  session criteria above. Never compare the two across the migration.
- **Attribution of a channel** belongs to `../marketing-attribution`. Here,
  channel is a grouping for slicing traffic, not a credit model.
- **Internal traffic and bots.** Test traffic from the office and known bots
  inflate sessions. Filter and say so.
- **Thresholding and sampling.** GA4 applies thresholding when demographics are
  on and samples large reports. If the export is sampled, state it; the totals
  will not reconcile with an unsampled view.
- **"(not set)" and "direct".** Both absorb unattributed traffic. A large
  direct share usually means a tagging gap, not brand strength.
- **Partial periods.** The current day and the current week are incomplete.
  Compare complete periods or normalise per day.

## Mistakes that produce plausible-but-wrong numbers

1. Summing daily users to get monthly users.
2. Comparing UA bounce rate with GA4 engagement rate.
3. Conversion rate on clicks (an ad-platform denominator) instead of sessions.
4. Landing page conversion computed on all sessions rather than sessions that
   landed there.
5. Core Web Vitals averaged rather than read at p75.
6. Bot traffic left in, especially on high-volume marketing pages.
7. Sessions counted from a table where one session has several rows and no
   session id, so `COUNT(*)` becomes a pageview count.
8. Week-over-week comparison with a holiday week and no note.

## Questions worth asking

Sessions, users and engagement rate by week and channel; landing pages ranked by
sessions and by conversion; new versus returning trend; device split of
engagement; pages with high traffic and low engagement; Core Web Vitals pass
rate by template or URL group; the effect of the last site change on sessions
and conversion; direct traffic share over time.

## SQL patterns

Weekly sessions, engaged sessions and engagement rate:

```sql
WITH s AS (
  SELECT DATE_TRUNC('week', occurred_at)::date AS wk,
         session_id,
         MAX(CASE WHEN event_name = 'page_view' THEN 1 ELSE 0 END) AS has_pv,
         SUM(CASE WHEN event_name = 'page_view' THEN 1 ELSE 0 END) AS pv,
         MAX(CASE WHEN event_name = 'purchase' THEN 1 ELSE 0 END) AS converted
  FROM events
  WHERE occurred_at >= DATE '2026-10-01' AND occurred_at < DATE '2026-12-01'
    AND is_internal = 0
  GROUP BY 1, 2
)
SELECT wk,
       COUNT(*) AS sessions,
       ROUND(100.0 * SUM(CASE WHEN pv >= 2 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS engaged_pct,
       ROUND(100.0 * SUM(converted) / NULLIF(COUNT(*), 0), 2) AS conversion_pct
FROM s
GROUP BY wk
ORDER BY wk;
```

This approximates GA4's engaged-session rule using the pageview criterion only.
If session duration and key events are in the table, add those two criteria;
say which criteria the number used.

Core Web Vitals pass rate:

```sql
SELECT COUNT(*) AS urls,
       ROUND(100.0 * SUM(CASE WHEN lcp_ms <= 2500 AND inp_ms <= 200 AND cls <= 0.1 THEN 1 ELSE 0 END)
             / NULLIF(COUNT(*), 0), 1) AS all_good_pct
FROM (
  SELECT url,
         PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY lcp_ms) AS lcp_ms,
         PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY inp_ms) AS inp_ms,
         PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY cls)    AS cls
  FROM vitals
  WHERE captured_at >= DATE '2026-11-01'
  GROUP BY url
) per_url;
```

SQLite: compute the p75 by ordering within a window and taking the row at
`CEIL(0.75 * COUNT(*))`.

## What a useful report looks like

Answer sentence with the metric, the period, the platform definition used and
the comparison ("sessions were 182,400 in November, up 6%, with engagement rate
at 61% on the GA4 engaged-session rule"). Table by channel or landing page with
sessions, engagement and conversion. Line chart for the trend, bar for the
channel split. Method note naming the source platform, the session definition,
the filters applied for internal traffic and bots, and any sampling.

## Sources

- Engagement rate, bounce rate and the engaged-session criteria: Google
  Analytics Help, https://support.google.com/analytics/answer/12195621
- Core Web Vitals thresholds (LCP 2.5 s, INP 200 ms, CLS 0.1 at p75): web.dev,
  https://web.dev/articles/vitals and
  https://web.dev/articles/defining-core-web-vitals-thresholds
- Session timeout and sessionisation: Google Analytics Help documentation for
  session definition.
