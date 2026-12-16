---
name: product-ux
description: Use for questions about product usage and behaviour - active users, DAU/WAU/MAU and stickiness, activation, funnels and step conversion, feature adoption, retention and cohort curves, session behaviour, and A/B experiment results with significance. Owns in-product behavioural definitions and the experiment statistics; hands on-site traffic and page metrics to web-analytics.
---

# Product and UX analytics

Read `../../text-to-sql-report/SKILL.md` first: it owns the path, the read-only
guardrails and the report contract. This file owns the definitions.

## When this is the right skill

What users do inside the product: who came back, where they stopped, which
feature they use, whether a change moved a number. Hand off:

- sessions, pageviews, bounce, referrers -> `../web-analytics`
- revenue, plans, churn of paying accounts -> `../saas-subscriptions`
- support contacts as a product signal -> `../customer-support`

## Read this in the schema first

`events` (user_id, event_name, occurred_at, properties), `users` (created_at,
signup_source, plan), `sessions` if the pipeline builds them, `features`
(key, released_at), `experiments` (key, variants, started_at, ended_at) and
`experiment_assignments` (user_id, experiment_key, variant, assigned_at).

Event data needs three checks before any metric: is there one row per event or
pre-aggregated counters; are events de-duplicated (mobile retries duplicate
rows); and are internal, test and bot users flagged.

## Metrics, with formulas

| Metric | Formula | Notes |
| --- | --- | --- |
| DAU / WAU / MAU | COUNT(DISTINCT user_id) with an event in the window | never the sum of daily counts |
| Stickiness | DAU / MAU | same date basis for both |
| New users | users with first event in the period | not users created in the period, if creation is separate |
| Activation rate | users completing the activation event within N days of signup / users who signed up | the activation event must be defined, not implied |
| Funnel step conversion | users reaching step n+1 / users reaching step n | same cohort, same window |
| End-to-end conversion | users completing the last step / users entering the funnel | |
| Feature adoption | users using a feature in the last 30 days / active users in the last 30 days | |
| Retention Dn | users active on day n after signup / users who signed up that day | cohort table, not a single average |
| Session length | session end - session start | median |
| Events per session | events / sessions | |
| Power-user concentration | events from top 1% of users / all events | flags instrumentation skew |
| Experiment lift | (rate in variant - rate in control) / rate in control | with an interval |
| Two-proportion z | (p1 - p2) / sqrt(p_pool(1-p_pool)(1/n1 + 1/n2)) | p_pool = (x1+x2)/(n1+n2) |
| Required sample per arm | 2 * (z_(1-a/2) + z_(1-b))^2 * p(1-p) / delta^2 | delta = minimum detectable absolute effect |

## Definitions that decide right vs wrong

- **Distinct users, not events.** "Monthly active users" is a distinct count
  over the month. Averaging 30 daily counts understates it; summing them
  overstates it.
- **Activation needs a definition.** Pick the event that correlates with
  retention, fix the window (usually 7 or 14 days), and state both. A different
  definition gives a different number, and both can be right.
- **Cohort basis.** Retention cohorts by signup date, and the cohort must be
  mature: a D30 metric on a cohort 12 days old is undefined, not zero.
- **Funnel denominators.** Everyone who entered step 1 in the period, then
  track them forward. Recomputing the denominator at each step with the whole
  period's users produces a ratio that can exceed 100%.
- **Event naming drift.** The same action under `signup_complete`,
  `sign_up_completed` and `SignupComplete` splits one metric into three. Check
  the distinct event names for the action before trusting a count.
- **Experiment statistics.** Fix the sample size before looking, do not peek
  and stop, check the assignment ratio (a sample ratio mismatch means the
  randomisation broke), correct for multiple metrics, and report the effect
  with a confidence interval rather than a bare p-value. A result that is not
  significant is "not detected at this sample size", not "no effect".
- **Novelty and seasonality.** Compare the same weekdays, and check whether the
  effect decays after the first week.

## Mistakes that produce plausible-but-wrong numbers

1. `AVG(daily_users)` reported as MAU.
2. Retention computed as "users active in month 2 / all users ever", which
   improves as the product grows.
3. Funnel conversion with different cohorts at each step.
4. Counting events instead of users when a small group is heavy on events.
5. Test and internal accounts left in the data.
6. Duplicate events from client retries.
7. Reporting a 4% lift from a test with 200 users per arm and no interval.
8. Segment fishing: slicing until something is significant.

## Questions worth asking

DAU, WAU, MAU and stickiness by month; activation rate with the definition
stated; funnel from signup to the value moment, step by step; D1/D7/D30
retention by signup cohort; feature adoption for the last release; session
length distribution; the effect of the current experiment with its interval and
sample size; power-user concentration; usage by plan.

## SQL patterns

MAU, DAU and stickiness for a month:

```sql
WITH monthly AS (
  SELECT COUNT(DISTINCT user_id) AS mau
  FROM events
  WHERE occurred_at >= DATE '2026-11-01' AND occurred_at < DATE '2026-12-01'
    AND is_internal = 0
),
daily AS (
  SELECT occurred_at::date AS d, COUNT(DISTINCT user_id) AS dau
  FROM events
  WHERE occurred_at >= DATE '2026-11-01' AND occurred_at < DATE '2026-12-01'
    AND is_internal = 0
  GROUP BY 1
)
SELECT m.mau,
       ROUND(AVG(d.dau), 0) AS avg_dau,
       ROUND(AVG(d.dau) / NULLIF(m.mau, 0), 3) AS stickiness
FROM monthly m, daily d
GROUP BY m.mau;
```

In SQLite use `DATE(occurred_at)` instead of the `::date` cast.

Retention by signup cohort, mature cohorts only:

```sql
WITH signups AS (
  SELECT user_id, MIN(DATE(created_at)) AS cohort_day
  FROM users
  WHERE created_at >= DATE '2026-10-01' AND created_at < DATE '2026-11-01'
  GROUP BY user_id
),
activity AS (
  SELECT s.cohort_day,
         CAST(julianday(DATE(e.occurred_at)) - julianday(s.cohort_day) AS INTEGER) AS day_n,
         COUNT(DISTINCT e.user_id) AS users
  FROM signups s
  JOIN events e ON e.user_id = s.user_id
  GROUP BY 1, 2
),
cohort_size AS (
  SELECT cohort_day, COUNT(*) AS cohort_users FROM signups GROUP BY 1
)
SELECT a.cohort_day, a.day_n, a.users, c.cohort_users,
       ROUND(100.0 * a.users / c.cohort_users, 1) AS retention_pct
FROM activity a
JOIN cohort_size c ON c.cohort_day = a.cohort_day
WHERE a.day_n IN (1, 7, 30)
ORDER BY a.cohort_day, a.day_n;
```

## What a useful report looks like

Answer sentence with the number, the period, the definition and the comparison
("activation, defined as a completed project within 14 days of signup, was 38%
for October signups, against 33% for September"). Table of the funnel with the
count at each step and the step conversion. Line for retention curves by
cohort. For an experiment, a table with control and variant rates, the absolute
and relative lift, the interval, the sample sizes and the assignment-ratio
check. Method note stating the activation definition, the event names used and
the deduplication rule.

## Sources

- Two-proportion z-test, confidence intervals and sample-size formula: standard
  frequentist statistics; the formulas used are stated above.
- Sample ratio mismatch and peeking problems: standard A/B testing practice
  (see Kohavi, Tang and Xu, Trustworthy Online Controlled Experiments).
- Retention and cohort definitions: standard product-analytics conventions; the
  activation definition is product-specific and must be stated, never assumed.
