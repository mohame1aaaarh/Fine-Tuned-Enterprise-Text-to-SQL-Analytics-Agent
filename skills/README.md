# Ask-the-database skill pack

A portable set of agent skills for one job: a person asks a question in plain
language about a company database, and gets back a number they can defend.

The pack is deliberately split in two. One main skill owns the whole path
(question -> schema -> SQL -> run -> report). Twelve domain skills own the
methodology for one specialism each: which metrics exist, the exact formula
for each, the edge cases that decide whether the number is right, the mistakes
people usually make with that domain's data, and what a report for that domain
should contain. The main skill is shallow on purpose; it calls exactly one
domain skill per question.

Nothing here is specific to one model, one vendor, or one database engine. The
skills are plain markdown with YAML frontmatter, so any agent that can read
files and run read-only SQL can use them.

## What is in the pack

| Skill | Path | Use it for |
| --- | --- | --- |
| main | `text-to-sql-report/SKILL.md` | the whole path, every question |
| sales & e-commerce | `domains/sales-ecommerce/SKILL.md` | orders, revenue, baskets, returns, customers |
| marketing & attribution | `domains/marketing-attribution/SKILL.md` | spend, channels, campaigns, CAC, ROAS, credit |
| finance & accounting | `domains/finance-accounting/SKILL.md` | P&L lines, margins, receivables, payables, cash, burn |
| operations & logistics | `domains/operations-logistics/SKILL.md` | fulfilment, delivery, SLA, cycle time, cost per shipment |
| HR & recruiting | `domains/hr-recruiting/SKILL.md` | headcount, attrition, hiring funnel, cost per hire |
| customer support | `domains/customer-support/SKILL.md` | ticket volume, response and resolution time, CSAT, backlog |
| product & UX | `domains/product-ux/SKILL.md` | activation, engagement, funnels, retention, experiments |
| subscriptions & SaaS | `domains/saas-subscriptions/SKILL.md` | MRR/ARR movements, churn, NRR/GRR, CAC payback |
| pricing & revenue | `domains/pricing-revenue/SKILL.md` | price realisation, discounting, elasticity, mix |
| inventory & supply chain | `domains/inventory-supply-chain/SKILL.md` | stock, turns, fill rate, safety stock, forecasting |
| risk & fraud | `domains/risk-fraud/SKILL.md` | fraud rate, chargebacks, declines, false positives |
| web analytics | `domains/web-analytics/SKILL.md` | sessions, engagement, on-site conversion, Core Web Vitals |

## Load order

1. Read `text-to-sql-report/SKILL.md`. It is the entry point and the only file
   an agent must read before starting.
2. Route the question to one domain skill using the routing table in the main
   skill, and read that one file.
3. Do not preload the other domains. Load a second domain only when the
   question genuinely needs a second specialism, and then say in the report
   which definitions came from where.

## How the parts compose

- The main skill owns the sequence, the guardrails, the statistics rules and
  the report contract. It never states a domain formula of its own; it asks the
  domain skill for one.
- Every domain skill names the main skill and the guardrail rules it depends
  on, so a domain can be read on its own without inventing a different safety
  story or a different report shape.
- Every domain skill returns the same three things to the main skill: the
  metric definition block (name, formula, denominator, window, filters), the
  SQL pattern that produces it, and the caveats that must appear in the
  report.
- A domain skill may say "hand this part to <other domain>" for a metric it
  does not own. That is a pointer, not a fork: the other skill's definition
  wins.

## When two domains both look relevant

Pick the skill that owns the metric named in the answer, not the skill that
owns the noun in the question. "Revenue per marketing channel" is answered by
marketing's channel-attribution rules but the revenue definition comes from
sales/finance; use sales/finance revenue, say so, and use marketing only for
the channel split. Precedence when it is still unclear:

1. finance & accounting owns any figure that reaches the books (revenue,
   COGS, margin, receivables, cash).
2. subscriptions & SaaS owns anything billed on a recurring schedule, and
   overrides sales for MRR/ARR.
3. inventory & supply chain owns stock quantities and stock-based rates;
   operations & logistics owns movement, delivery and cost to serve.
4. web analytics owns on-site behaviour (sessions, pageviews, engagement);
   product & UX owns in-product behaviour (activation, feature use,
   retention of accounts or users).
5. risk & fraud owns any figure about fraud, disputes or declines, and is the
   only skill allowed to define those denominators.

If a question truly straddles two domains, answer it once with one primary
skill and one sentence naming the second definition used. Two reports stapled
together is worse than one report with a stated assumption.

## No domain fits

Use the generic path in the main skill (section 6). That path is: name the
entity, name the measure, name the period, name the comparison, compute from
the rawest table that holds the fact, and state every assumption. Do not
borrow a domain formula that does not match the data you have.

## Quality bar

A report is not shown to a person until all of these are true. The main skill
runs this as a checklist before it renders anything.

1. The question is restated as a measurable claim: metric, entity, filter,
   period, comparison.
2. The metric's formula is written down, with its denominator, and it matches
   the domain skill's definition or the deviation is stated.
3. The SQL reads only, touches one statement, and carries a row cap and a
   timeout.
4. Denominators match numerators: same period, same population, same filters,
   same currency, same grain.
5. Small denominators are flagged. Anything under 30 rows in a cell is
   labelled as unstable; under 5 is not reported as a rate at all.
6. Partial or immature periods are labelled as such (a month in progress, a
   cohort younger than its window, disputes still arriving).
7. The answer sentence contains the number, the unit, the period and the
   comparison, and contains no claim the query does not support.
8. The method note lets a reader rebuild the number: tables used, filters,
   definition, engine, and the SQL itself.
9. Any number the model could not compute is reported as unavailable, not
   estimated.

## Adding a domain

Copy the structure of an existing domain skill. Keep the section order: when to
use, what to read in the schema, metric table with formulas, edge cases, common
mistakes, questions worth asking, SQL patterns, report shape, sources. Then
register it in two places: the routing table in `text-to-sql-report/SKILL.md`
and the table above. A domain with thin material should stay short rather than
invent formulas.

## Sources

Each domain skill ends with the sources its definitions rest on. Where a metric
has competing standard definitions, the skill says which one it uses and why.
Programme thresholds and vendor-defined metrics change: those skills tell the
agent to re-check the current rule instead of quoting a number from memory.
