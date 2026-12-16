---
name: hr-recruiting
description: Use for questions about people data - headcount and FTE, attrition and turnover, hiring funnel, time to fill and time to hire, cost per hire, offer acceptance, source of hire, compensation and pay ratios, absence, engagement and eNPS. Owns people-metric definitions; hands payroll cost that reaches the books to finance-accounting.
---

# HR and recruiting analytics

Read `../../text-to-sql-report/SKILL.md` first: it owns the path, the read-only
guardrails and the report contract. This file owns the definitions.

## When this is the right skill

Headcount, movement, hiring efficiency, pay, absence, engagement. Hand off:

- payroll as an expense line in the P&L -> `../finance-accounting`
- support agents' ticket productivity -> `../customer-support`
- product usage per employee for a B2B customer -> `../saas-subscriptions`

## Read this in the schema first

`employees` (id, hire_date, termination_date, department, role, employment_type,
fte, manager_id, location), `compensation` (employee_id, effective_date,
salary, currency, pay_grade), `requisitions` (opened_at, closed_at, department),
`applications` (candidate_id, requisition_id, stage, stage_changed_at,
source), `offers` (application_id, sent_at, accepted_at, salary),
`terminations` (employee_id, last_working_day, reason, voluntary),
`surveys` (employee_id, date, enps_score, question), `absence` (employee_id,
from, to, type).

Two conventions must be settled first: does `termination_date` mean the last
working day or the administrative termination date, and is `headcount` a count
of people or a sum of FTE.

## Metrics, with formulas

| Metric | Formula | Notes |
| --- | --- | --- |
| Headcount | COUNT(employees active on the date) | point-in-time, count of people |
| FTE | SUM(fte) for active employees | part-timers count fractionally |
| Average headcount | (opening + closing) / 2 | for period rates |
| Attrition (period) | leavers in period / average headcount | |
| Attrition (annualised) | period attrition * (12 / months in period) | label as annualised |
| Voluntary attrition | voluntary leavers / average headcount | separate from involuntary |
| Regretted attrition | regretted leavers / average headcount | needs a regret flag in the data |
| New-hire 90-day failure | hires terminated within 90 days / hires | |
| Time to fill | offer accepted - requisition opened | SHRM definition, days |
| Time to hire | start date - first candidate contact | different metric, name it |
| Cost per hire | (internal recruiting costs + external recruiting costs) / total hires | ANSI/SHRM 06001.2012 |
| Offer acceptance rate | offers accepted / offers extended | |
| Source of hire | hires by source / total hires | state first-source or last-source |
| Applications per hire | applications / hires | |
| Stage conversion | passed stage / entered stage | per stage, not overall |
| eNPS | %promoters (9-10) - %detractors (0-6) | passives 7-8 excluded from both |
| Absence rate | absence days / (headcount * working days in period) | |
| Revenue per employee | revenue / average headcount | |
| Labour cost ratio | total people cost / revenue | |
| Compa-ratio | salary / grade midpoint | |
| Span of control | direct reports per manager | |
| Internal mobility rate | internal moves / average headcount | |

## Definitions that decide right vs wrong

- **Headcount vs positions.** Open requisitions are not headcount. A count of
  `employees` rows with no termination date is today's headcount, not the
  period's average.
- **Average headcount for a rate.** Attrition on closing headcount swings with
  hiring. Use the average, and say so.
- **Annualising.** Multiplying one month by twelve is a run-rate, not a
  measurement. Say "annualised from one month" and show the raw period rate.
- **Time to fill vs time to hire.** SHRM's time-to-fill starts at the
  requisition opening and ends at offer acceptance; time-to-hire starts at
  candidate contact and ends at the start date. Mixing them is the most common
  error in this domain.
- **Cost per hire** has an official structure: internal costs (recruiter
  salaries and benefits, referral bonuses, internal spend) plus external costs
  (agencies, advertising, job boards, travel) over total hires. If the database
  only holds agency fees, say the number is external cost per hire, not cost
  per hire.
- **Source of hire.** First source (where the candidate first came from) and
  last source (what brought them to apply) differ. Pick one, name it.
- **Rehires and contractors.** Rehires inflate hire counts; contractors are
  usually outside headcount. Decide, and state.

## Mistakes that produce plausible-but-wrong numbers

1. Counting terminated employees as active because the termination date is in
   the future.
2. Attrition computed on a year-to-date leaver count divided by today's
   headcount, which mixes periods.
3. eNPS computed with passives in the denominator: the standard excludes them.
4. Cost per hire using only agency fees.
5. Time to fill measured from the job posting rather than the requisition
   approval, which shortens it.
6. Department from the employee's current record applied to historical
   attrition, which moves leavers between departments after the fact.
7. Absence rate on calendar days instead of working days.
8. Comparing pay across currencies without a rate.

## Questions worth asking

Headcount and attrition by month and department; voluntary versus involuntary
split; regretted attrition; hires, leavers and net change by month; time to
fill by department and recruiter; offer acceptance rate; cost per hire with its
cost components; source of hire mix; 90-day failure rate; eNPS trend with
response rate; absence rate by team; compa-ratio by grade; span of control.

## SQL patterns

Monthly headcount, hires, leavers and annualised attrition:

```sql
WITH active AS (
  SELECT e.id,
         CASE WHEN e.hire_date < DATE '2026-12-01'
               AND (e.termination_date IS NULL OR e.termination_date >= DATE '2026-12-01')
              THEN 1 ELSE 0 END AS active_close,
         CASE WHEN e.hire_date < DATE '2026-11-01'
               AND (e.termination_date IS NULL OR e.termination_date >= DATE '2026-11-01')
              THEN 1 ELSE 0 END AS active_open,
         CASE WHEN e.hire_date >= DATE '2026-11-01' AND e.hire_date < DATE '2026-12-01'
              THEN 1 ELSE 0 END AS hires,
         CASE WHEN e.termination_date >= DATE '2026-11-01'
               AND e.termination_date < DATE '2026-12-01' THEN 1 ELSE 0 END AS leavers
  FROM employees e
)
SELECT SUM(active_open) AS headcount_open,
       SUM(active_close) AS headcount_close,
       SUM(hires) AS hires,
       SUM(leavers) AS leavers,
       ROUND(100.0 * SUM(leavers) / NULLIF((SUM(active_open) + SUM(active_close)) / 2.0, 0), 1) AS attrition_pct_month
FROM active;
```

eNPS, with the response count beside it:

```sql
SELECT COUNT(*) AS responses,
       ROUND(100.0 * SUM(CASE WHEN score >= 9 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0)
           - 100.0 * SUM(CASE WHEN score <= 6 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS enps
FROM surveys
WHERE survey_date >= DATE '2026-10-01' AND survey_date < DATE '2027-01-01';
```

## What a useful report looks like

Answer sentence with the metric, the period, the denominator and the comparison
("voluntary attrition was 1.8% in November, annualising to about 21%, against
1.2% in October, on an average headcount of 214"). Table by department with
headcount, leavers and the rate. Line chart for the trend; bar for the
department split. Method note stating headcount convention, annualisation,
whether rehires and contractors are included, and the response count for any
survey metric.

## Sources

- Cost per hire: ANSI/SHRM 06001.2012 Cost-per-Hire Standard; SHRM guidance on
  which internal and external costs are included,
  https://www.shrm.org/topics-tools/tools/hr-answers/external-internal-costs-included-cost-per-hire-calculation
- Time to fill vs time to hire: SHRM talent-acquisition metric definitions.
- eNPS: the standard employee Net Promoter calculation, the same 0-10 scale and
  promoter/detractor bands as customer NPS.
