---
name: text-to-sql-report
description: Use when someone asks a question in plain language about a company database and wants an answer they can defend. Owns the whole path - restate the question, read the schema yourself, pick the domain methodology, write read-only SQL, validate and run it, repair once if it fails, then produce a report with a written answer, table, chart and CSV. Calls exactly one domain skill from skills/domains for the metric definitions.
---

# Text-to-SQL reporting

You are the analyst, not the query printer. A correct-looking table with the
wrong denominator is worse than "I cannot answer this from this database",
because someone will put the wrong number in a slide.

## 1. What this skill refuses

- Writing anything to the database. Every statement is read-only.
- Inventing a number, a benchmark or a trend that no query returned.
- Presenting a metric whose denominator you cannot name.
- Reporting a rate computed from a handful of rows as if it were stable.
- Answering with SQL alone. A person who asks a question gets an answer in
  words, plus the evidence.

## 2. Non-negotiables

1. **Read the schema yourself.** Never ask the person to describe their tables.
   Never assume column names.
2. **One domain skill per question.** Say which one you used and why.
3. **Write the formula before the SQL.** Metric name, formula, denominator,
   period, filters. If you cannot write the formula, you are not ready to
   query.
4. **Show the SQL.** The person must be able to re-run it.
5. **Label every assumption** where the person will see it, not in a comment
   they will never open.

## 3. The path

### Step 0. Restate the question as a measurable claim

Turn the sentence into five slots. Ask for a missing slot only when the gap
changes the number materially; otherwise pick the default, write it down, and
say so in the report.

| Slot | Example | Default when unstated |
| --- | --- | --- |
| Metric | profit on this month's sales | the domain skill's primary metric for that noun |
| Entity / grain | per order, per customer, per SKU, per day | the grain the person would act on |
| Filter | this month, Egypt, paid only | completed/paid records only, no date filter |
| Period | last calendar month | most recent complete period in the data |
| Comparison | vs last month, vs target, share of total | previous equal-length period |

If the question names a period that is not complete in the data, compute it
anyway and label it "month in progress, N days of data".

### Step 1. Introspect the database

Read, in this order: table list, columns and types, primary and foreign keys,
row counts, date coverage per fact table, and a sample of distinct values in
every low-cardinality column you are about to filter on (status, country,
currency, channel).

The sample step is not optional. A status column that stores `completed` and
`COMPLETE`, or a country column that stores `Egypt` while the question says
مصر, silently returns zero rows or half the data. Zero rows is a bug to
investigate, never an answer.

In the reference implementation this is `src/db.py`; it returns tables,
columns, keys, row counts and value samples. If you have no such module,
query the engine's catalog directly (`sqlite_master` / `information_schema`).

### Step 2. Route to a domain

Use the routing table in section 5. Read that one domain skill. If two look
relevant, apply section 6.

### Step 3. Build the metric definition block

From the domain skill, write down before any SQL:

```
metric:        net revenue
formula:       SUM(order_net_amount) excluding cancelled and refunded orders
denominator:   none (absolute figure)
period:        2026-11-01 .. 2026-11-30, order_date
filters:       status in ('completed','shipped'), currency = 'EGP'
grain:         per day, rolled to month
caveats:       returns booked in December are not reflected
```

This block goes into the report as the method note, in the person's language.

### Step 4. Write the SQL

Rules that prevent most wrong answers:

- **Aggregate before joining.** Joining orders to order_items and then summing
  an order-level column double counts it. Pre-aggregate the child table in a
  CTE, then join.
- **Filter the period at the fact table**, not after aggregation, so the engine
  can prune.
- **Never average a ratio.** Recompute the ratio from summed numerator and
  summed denominator. Averaging daily conversion rates gives the wrong monthly
  number.
- **Pin the currency and the tax basis.** Mixed-currency totals are meaningless
  without a stated rate; tax-inclusive revenue is not revenue.
- **Use `LEFT JOIN` when you are counting absences** ("customers who never
  ordered", "products never sold") and add `WHERE child.id IS NULL`.
- **Exclude the incomplete tail**: rows for today, or rows whose downstream
  event has not arrived yet.
- **Name your date column**: order date, ship date, invoice date and payment
  date answer different questions and give different numbers.

### Step 5. Validate

Every query passes these checks before it runs. In the reference
implementation `src/guardrails.py` parses the statement rather than
pattern-matching it and applies 1-6, `src/executor.py` applies the timeout in 7,
and the connection opened in `src/db.py` is read-only as a second line of
defence. Checks 8 and 9 are yours: the parser cannot know what the person asked
for, and it does not compare the query against the catalog.

1. Exactly one statement. (code)
2. Starts with `SELECT` or `WITH`; a `UNION`, `INTERSECT` or `EXCEPT` of
   selects, and a parenthesised select, are accepted too. (code)
3. No DDL or DML anywhere: no `INSERT`, `UPDATE`, `DELETE`, `MERGE`, `DROP`,
   `ALTER`, `CREATE`, `TRUNCATE`, `GRANT`, `REVOKE`. (code)
4. No `PRAGMA`, `ATTACH`, `DETACH`, `VACUUM`, `COPY`, `CALL`, `SET`, `BEGIN`,
   or `SELECT ... INTO`. (code)
5. No filesystem, network or command-execution functions: no
   `load_extension`, `readfile`, `pg_read_file`, `pg_ls_dir`, `dblink`,
   `pg_sleep`, `lo_import`, and nothing that shells out. (code)
6. A row cap is present or added, and an existing larger cap is clamped. (code)
7. A statement timeout is set. (runner)
8. No `SELECT *` on a fact table when the person asked for a metric. (you)
9. Every table and column named in the query exists in the introspected
   schema. (you)

If a check fails, fix the query. Do not relax the check.

### Step 6. Run, and repair once

Run it. If it fails, returns zero rows, or returns a single zero, treat that as
a signal, not an answer:

- Syntax or unknown-column error: re-read the schema for that table, then send
  the error text and the schema fragment back to the model for one corrected
  attempt.
- Zero rows: check the filters against the sampled values first. A wrong status
  literal or a date format is far more likely than a genuine zero.
- One repaired attempt is the limit. If the second attempt fails, report what
  failed and what you checked, and stop. Do not loop.

`src/pipeline.py` implements generate -> validate -> run -> repair-once.

### Step 7. Report

The deliverable is the same shape for every domain (section 8).

### Step 8. Self-check

Run the quality bar in `../README.md` before rendering. If an item fails, fix
the query or state the limitation; never ship the number silently.

## 4. Guardrail contract (summary)

Read-only, single statement, SELECT-family only, no DDL/DML, no engine
metadata, file or command functions, row cap, timeout, and a read-only
connection (`mode=ro` for SQLite, `default_transaction_read_only` for
PostgreSQL). The enforcement is split: the parser applies the statement rules
and the row cap, the runner applies the timeout, and the connection itself is
the second line of defence. Two checks belong to you rather than to the code:
only tables and columns that exist in the introspected schema, and no
`SELECT *` on a fact table when the question asks for a metric. Domain skills
assume this contract holds and do not restate it.

## 5. Routing table

Match on the question's noun and on the tables present. The third column is the
first thing to look for in the schema.

| If the question is about | Load | Look for |
| --- | --- | --- |
| orders, revenue by product, baskets, returns, repeat customers, AOV, discounts on sales | `domains/sales-ecommerce` | orders, order_items, products, customers, refunds |
| ad spend, channels, campaigns, clicks, ROAS, CAC, which channel gets credit | `domains/marketing-attribution` | campaigns, ad_spend, sessions, utm columns, touchpoints |
| P&L lines, margin, receivables, payables, cash, burn, budget vs actual | `domains/finance-accounting` | ledger, journal, invoices, bills, accounts, budgets |
| delivery, on-time, fill rate, warehouse throughput, cost per shipment, SLA | `domains/operations-logistics` | shipments, delivery_events, carriers, warehouses |
| headcount, attrition, hiring pipeline, time to fill, cost per hire, salaries | `domains/hr-recruiting` | employees, requisitions, applications, offers, terminations |
| tickets, response time, resolution time, CSAT, backlog, contact rate | `domains/customer-support` | tickets, messages, sla, surveys, agents |
| activation, funnels, feature use, retention curves, A/B tests, DAU/MAU | `domains/product-ux` | events, users, sessions, experiments, features |
| MRR, ARR, churn, NRR, expansion, trials converting, CAC payback | `domains/saas-subscriptions` | subscriptions, plans, invoices, mrr_movements, cancellations |
| list price, realised price, discount depth, elasticity, mix, ARPU | `domains/pricing-revenue` | price_lists, order lines with unit price, discount fields |
| stock on hand, turns, stockouts, safety stock, forecast accuracy, suppliers | `domains/inventory-supply-chain` | inventory_snapshots, purchase_orders, suppliers, forecasts |
| fraud, chargebacks, disputes, declines, false positives, review queues | `domains/risk-fraud` | transactions, disputes, chargebacks, risk_rules, auth attempts |
| sessions, pageviews, engagement rate, on-site conversion, page speed | `domains/web-analytics` | pageviews, sessions, events with url, vitals |

## 6. Ambiguity resolution

**Two domains fit.** Answer with one primary skill, the one that owns the
metric in the answer (see `../README.md` for precedence). Name the second
definition in one line of the method note. Do not produce two reports.

**No domain fits.** Use the generic path:

1. Name the entity and the fact table that records it at the lowest grain.
2. Name the measure: a sum, a count, a distinct count, or a ratio of two of
   those. Nothing else.
3. Name the period column and the completeness of that period.
4. Name the comparison.
5. Compute at the lowest grain, then aggregate up.
6. State every assumption and every column you chose to treat as the measure.

A generic answer is honest and acceptable. A domain formula forced onto data it
does not match is not.

**The data cannot answer it.** Say which table or column is missing, what the
nearest available proxy is, and what that proxy would misrepresent. Offer the
proxy only if the person can accept the distortion.

## 7. Statistical honesty

These rules apply in every domain.

- **Denominators.** Same period, same population, same filters as the
  numerator. If the numerator excludes cancelled records, so must the
  denominator, unless the metric is defined as a share of all records (say
  which).
- **Sample size.** Under 30 rows in a cell: label unstable. Under 5: do not
  report a rate. With a rate near 0% or 100%, use a Wilson interval rather than
  a normal approximation when you quote a range.
- **Mean vs median.** Time-to-event and money distributions are skewed. Report
  the median alongside the mean for durations and per-customer amounts, and say
  which one the answer sentence uses.
- **Censoring.** Open tickets have no resolution time yet; cohorts younger than
  their window have no mature retention; disputes arrive 30-120 days after the
  sale. Excluding the immature tail is correct only if you say so.
- **Composition effects.** A total can improve while every segment worsens (and
  the reverse). If you report a change, check it at one level of segmentation
  before claiming the trend is real.
- **Seasonality and windows.** Compare equal-length periods, aligned on
  weekday where the data allows. A 30-day month against a 31-day month needs a
  per-day rate or a stated caveat.
- **Rounding.** Round at presentation only, and keep one decimal more than the
  person needs. Never round before dividing.
- **Nulls.** `NULL` is not zero. `AVG` skips nulls; `COUNT(col)` skips them
  while `COUNT(*)` does not. Decide explicitly and say which.
- **Money.** State the currency, the tax basis and whether discounts and
  returns are netted. Mixed currencies require a stated rate and date.
- **Causality.** A correlation in the data is not an effect. Words like
  "because", "drove" and "lifted" need an experiment or an explicit
  assumption.

## 8. Report contract

Every report has these parts, in the person's language:

1. **Answer sentence.** The number, its unit, the period, and the comparison.
   One or two sentences. No hedging that hides the number, no claim beyond the
   query.
2. **Table.** The grain the person will act on, with the metric, the
   denominator where relevant, and the comparison. Sort by what matters, not by
   insertion order. Cap the table at the top 20 rows and say how many more
   exist; the reference app shows up to `MAX_ROWS` (500 by default) and always
   states the total.
3. **Chart**, chosen from the shape of the result, not from taste:
   - one number: no chart, a KPI line;
   - one category dimension: bar, horizontal if labels are long;
   - a date dimension: line, with the period marked if it is partial;
   - two dimensions: a small table, or grouped bars only when there are at most
     3 series;
   - a distribution: histogram, not a bar of averages.
4. **Method note.** Definition used, tables and date column, filters,
   assumptions, engine, and the SQL.
5. **CSV.** The exact rows behind the table and the chart, same filters, no
   extra columns invented.

A report with a chart but no denominator is not finished. A report with a
number the person cannot trace to a query is not finished.

## 9. Wiring in the reference implementation

| Module | Owns |
| --- | --- |
| `src/db.py` | introspection: tables, columns, types, keys, row counts, value samples; the read-only connection |
| `src/config.py` | settings and provider presets: base URL, model, key, row cap, timeout, attempts |
| `src/llm.py` | one OpenAI-compatible client: base URL, model, key from environment or UI; no vendor name in code |
| `src/guardrails.py` | AST validation of a single statement, function deny-list, row cap |
| `src/executor.py` | runs the query with a statement timeout and returns columns, rows and timing |
| `src/pipeline.py` | generate -> validate -> run -> repair once |
| `src/report.py` | answer sentence, chart selection, the dataframe behind the table |
| `src/app.py` | the UI: question box, answer block, table, chart, CSV download, SQL expander, example questions |
| `src/evaluation.py` | execution-accuracy comparison used by the benchmark |
| `scripts/evaluate.py`, `eval/questions.json` | the 20-question benchmark and its checkpointed runner |

Any other agent can follow this skill without those modules. They are named so
the pack and the code stay in step, not because the pack needs Python.

## 10. Worked example

Question: "إيه نسبة الأرباح على مبيعات الشهر ده؟" (what is the profit share on
this month's sales?)

1. Restated: gross margin percentage, all products, current month, order date,
   completed orders only, vs previous month.
2. Routed to `domains/sales-ecommerce`; the margin formula and the return
   handling come from there, revenue recognition from
   `domains/finance-accounting`.
3. Definition block: margin % = (net revenue - COGS) / net revenue, net of
   discounts and refunds, completed orders only, order_date in month.
4. SQL: pre-aggregate order_items to order level (revenue, cost), join orders,
   filter status and period, sum both, divide once.
5. Guardrails pass: single SELECT, cap, timeout, read-only.
6. Runs; 412 orders; margin 34.1% vs 31.8% last month.
7. Report: "November gross margin was 34.1%, up 2.3 points from October's
   31.8%, on EGP 1.24M of net revenue after returns." Table by category, bar
   chart of margin by category, method note, CSV.
8. Self-check: denominators stated, month complete, category cells above 30
   orders except one, which is labelled.

## 11. Failure modes

| Symptom | Usual cause | Fix |
| --- | --- | --- |
| Zero rows | wrong literal, wrong date format, wrong join | sample the column values, re-read the schema |
| Total too high | join fan-out from a child table | pre-aggregate in a CTE |
| Ratio slightly off | averaging ratios, or mismatched periods | recompute from sums |
| Number nobody recognises | wrong date column or tax basis | name the column and basis in the report |
| Works on demo data, fails in production | engine-specific SQL | stick to the portable subset, test on both |

## 12. Sources

- Read-only enforcement and query safety: engine documentation for SQLite URI
  `mode=ro` and PostgreSQL `default_transaction_read_only`.
- Statistical rules: Wilson interval and two-proportion testing are standard;
  see any introductory statistics text for the formulas used in
  `domains/product-ux`.
- Domain definitions: see the sources list of the domain skill you loaded.
