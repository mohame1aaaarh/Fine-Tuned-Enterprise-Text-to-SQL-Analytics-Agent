---
name: finance-accounting
description: Use for questions about revenue that reaches the books, P&L lines, COGS, gross and operating margin, EBITDA, receivables, payables, cash, burn and runway, budgets versus actual, and any figure that must tie to a ledger or an invoice. Owns accounting-basis definitions and overrides other skills on revenue, cost and cash.
---

# Finance and accounting analytics

Read `../../text-to-sql-report/SKILL.md` first: it owns the path, the read-only
guardrails and the report contract. This file owns the definitions.

## When this is the right skill

Ledger, journal, trial balance, invoices, bills, budgets, cash, margins that
must tie to the books. This skill wins over `../sales-ecommerce` whenever the
answer has to reconcile with accounting. Hand off:

- order-level revenue with no accounting tables present -> `../sales-ecommerce`
- recurring revenue metrics (MRR, NRR, ARR) -> `../saas-subscriptions`
- inventory quantities and turns on units -> `../inventory-supply-chain`

## Read this in the schema first

`accounts` (code, name, type: asset, liability, equity, revenue, expense),
`journal_entries` / `journal_lines` (entry_id, date, account_code, debit,
credit), `invoices` (customer, issue_date, due_date, amount, paid_at),
`bills` (vendor, due_date, amount, paid_at), `budgets` (period, account,
amount), `bank_transactions`.

Establish three things before any number: the **basis** (accrual or cash), the
**sign convention** (are credits negative?), and the **period convention**
(calendar month or fiscal month, and the fiscal year start).

## Metrics, with formulas

| Metric | Formula | Notes |
| --- | --- | --- |
| Recognised revenue | revenue accounts, period movement, accrual basis | not bookings, not billings, not cash collected |
| Gross profit | revenue - COGS | COGS excludes operating expenses |
| Gross margin % | gross profit / revenue | |
| Operating profit | gross profit - operating expenses | excludes interest and tax |
| Operating margin % | operating profit / revenue | |
| EBITDA | operating profit + depreciation + amortisation | not a cash measure and not a GAAP/IFRS line |
| Net margin % | net profit / revenue | |
| DSO | (average AR / credit sales) * days in period | average of open and close balances |
| DIO | (average inventory / COGS) * days | at cost |
| DPO | (average AP / COGS or purchases) * days | state which denominator |
| Cash conversion cycle | DIO + DSO - DPO | |
| Current ratio | current assets / current liabilities | |
| Quick ratio | (cash + short-term investments + AR) / current liabilities | excludes inventory |
| Working capital | current assets - current liabilities | |
| Net burn | cash out - cash in, per month | exclude financing and one-offs, state the definition |
| Runway (months) | cash on hand / average net burn of last 3 months | |
| Budget variance | actual - budget | sign convention stated |
| Aged AR over 90 days | AR with due_date < today - 90 / total AR | |

## Definitions that decide right vs wrong

- **Accrual vs cash.** Revenue is recognised when control transfers (IFRS 15 /
  ASC 606 five-step model), not when cash arrives. A cash-basis table answers a
  different question; never mix the two in one figure.
- **Bookings, billings, revenue, cash collected** are four different numbers.
  The question decides which one, and the answer names it.
- **Deferred revenue** is a liability: invoiced but not yet earned. It must not
  appear in revenue.
- **Average balances** for DSO, DIO and DPO. A single period-end balance
  produces a number that swings with one large payment.
- **Sign convention.** Debits positive and credits negative is common; so is
  the reverse. Check with a trial balance: it must sum to zero. If it does not,
  your filter dropped a line, and every total after that is wrong.
- **Fiscal periods.** A fiscal month is not always a calendar month. Read the
  period table if one exists.
- **One-offs.** A one-time gain or an asset sale inside "operating expenses"
  distorts margin. Flag it rather than quietly including it.

## Mistakes that produce plausible-but-wrong numbers

1. **Summing revenue and expenses with the same sign**, giving a total that
   looks like revenue.
2. **Mixing currencies** in a consolidated total without a rate table.
3. **Annualising a partial period** by multiplying a month by twelve, which
   ignores seasonality; say "run-rate" if you do it.
4. **DSO on total revenue** when most sales are cash; the credit-sales
   denominator is the correct one.
5. **EBITDA presented as cash flow.** It ignores working capital and capex.
6. **Budget variance computed as budget - actual**, flipping the sign of good
   news.
7. **Journal entries counted rather than posted lines summed**, missing
   multi-line entries.
8. **Ignoring that today's AR is incomplete** because invoices issued today are
   not yet in the extract.

## Questions worth asking

Revenue, gross margin and operating margin by month with the prior period;
margin by product line or cost centre; top customers by revenue and by
receivable balance; aged receivables buckets; DSO trend and which customers
drive it; spend versus budget by department; burn and runway; cash balance
trend; the ten largest expense accounts and their change.

## SQL patterns

Revenue and gross margin from posted journal lines, trial balance sanity check:

```sql
WITH scoped AS (
  SELECT a.type, jl.account_code, SUM(jl.debit - jl.credit) AS amount
  FROM journal_lines jl
  JOIN journal_entries je ON je.id = jl.entry_id
  JOIN accounts a ON a.code = jl.account_code
  WHERE je.entry_date >= DATE '2026-11-01' AND je.entry_date < DATE '2026-12-01'
    AND je.status = 'posted'
  GROUP BY a.type, jl.account_code
)
SELECT
  SUM(CASE WHEN type = 'revenue' THEN -amount ELSE 0 END) AS revenue,
  SUM(CASE WHEN type = 'expense' AND account_code LIKE '5%' THEN amount ELSE 0 END) AS cogs,
  SUM(amount) AS trial_balance_check
FROM scoped;
```

`trial_balance_check` must be 0. If it is not, stop and fix the filter.

DSO with average receivables:

```sql
WITH bal AS (
  SELECT
    SUM(CASE WHEN as_of = DATE '2026-10-31' THEN amount_open ELSE 0 END) AS ar_open,
    SUM(CASE WHEN as_of = DATE '2026-11-30' THEN amount_open ELSE 0 END) AS ar_close
  FROM ar_snapshots
)
SELECT ROUND((((ar_open + ar_close) / 2.0) / NULLIF(:credit_sales, 0)) * 30, 1) AS dso_days
FROM bal;
```

Bind `credit_sales` from the revenue query; do not retype it.

## What a useful report looks like

Answer sentence with the figure, the period, the basis and the comparison
("November gross margin was 34.1% on accrual basis, up 2.3 points on October").
Table with actual, prior, change and budget where it exists. Line chart for
monthly trend; bar for expense accounts. Method note stating basis, sign
convention, whether balances are averaged, and the fiscal calendar. Always name
the source table: ledger, invoice table, or snapshot.

## Sources

- Revenue recognition: IFRS 15, https://www.ifrs.org/issued-standards/list-of-standards/ifrs-15-revenue-from-contracts-with-customers/ ; US GAAP equivalent ASC 606.
- DSO, DIO, DPO, cash conversion cycle: standard working-capital analysis;
  formulas stated above with the denominator choice made explicit.
- EBITDA: an adjusted, non-standardised measure; its definition is stated
  rather than assumed.
