# Phase 6: reports

Status: agreed 7 Dec 2026, built and awaiting the owner's test.

## Goal

Answer, from the records already in the app, the questions the owner and the accountant ask: what was sold and what was collected, who owes what and for how long, what was bought, what the remedies earned, and what went home. The figures for the accountant must come out the same whichever way they are cut, and must agree with what Home already shows.

## What the data already gives

| Question | Source | Already derived |
|---|---|---|
| What did we sell on a day | `charges` (charge_date, kind charge or discount, voided_at) | yes, per property |
| What did we collect | `payments` (paid_on, method, receipt number, voided_at) | yes, per property and this month on Home |
| Who owes | charges minus payments per property | yes, Home dues |
| What did we buy | `supplier_orders` and lines (order_date, status, discount and charge lines, manual purchases) | cost per remedy only |
| What did remedies earn | charge price minus `cost_on(purchases, charge_date)` | per remedy page only |
| What is on the shelf | `stock_levels` | today only |
| What went home | `stock_adjustments` kind home, valued at cost on its date | per remedy page only |

Goods and services split with no new data: a charge is goods when its catalog item is a remedy, and services otherwise (catalog services and typed lines such as the consultation fee). This is also the split GST needs.

## Principles

1. Reports are derived, never stored, like balances and stock. No report table.
2. Two bases, both shown and labelled: sales on the charge date (what was earned), receipts on the payment date (what was collected). Balances come from both, so the books always tie: opening dues + sales - discounts - receipts = closing dues.
3. Voided charges, payments and cancelled orders are left out of every total and listed on request, so the accountant can see them.
4. Costs and margins appear only in reports and on the Catalog, never on anything a client receives.
5. Whole rupees throughout.

## Reports

Each takes a period: a financial year (April to March, as in numbering), a month, or a date range.

1. **Summary**: sales (goods, services), discounts, net sales, collected (UPI, cash, bank transfer), dues at the end, purchases, earnings on remedies, home use at cost. One screen, with the month-by-month table underneath.
2. **Sales register**: one row per charge: date, client, property, description, quantity, rate, amount, goods or services. Discounts as negative rows.
3. **Receipts register**: date, receipt number, client, property, method, amount, voided ones marked.
4. **Dues**: per property, dues at a date with age (0 to 30, 31 to 60, 61 to 90, over 90 days by the oldest unpaid charge). Extends the list on Home.
5. **Purchases register**: date, vendor, reference, items total, discounts, delivery, net, source (synced, pasted, typed), status (received or on the way). Items marked not for business are shown on their own line group, so vouchers and personal items are visible and excluded from cost.
6. **Remedy earnings**: per remedy and per month: pieces sold, sales, cost at the cost on each sale's date, earned, and the share of sales earned. Reuses `cost_on`.
7. **Stock movement**: per remedy for the period: opening, received, sold, used at home, adjustments, closing, and closing value at the latest cost. Needs stock as of a date (see Risks).
8. **Home use**: pieces taken for use at home, with the cost on each date and the total, for the accountant as goods taken for own use.

Home gains one tile: earned this month on remedies.

## Output

- On screen: a Reports page with the period picker and one tab per report.
- PDF of any report, with the business letterhead, for reading and printing (same renderer as bills).
- CSV of any register, for the accountant to open in a spreadsheet. One file per register keeps it simple and needs no new dependency; a single workbook with a sheet per report is the alternative.

## Build order

1. Backend: a `services/reports.py` that returns plain rows for each report from the tables above, plus `GET /reports/{name}?from=&to=`. Tests with a small fixed data set whose totals are checked by hand, and a test that the Summary agrees with Home.
2. Summary, Sales, Receipts and Dues on screen, then Purchases, Earnings, Home use.
3. Stock movement (as-of-date stock).
4. PDF and CSV export.
5. Home tile and the reports link.

## Decisions (7 Dec 2026)

- Every report downloads as PDF and as CSV (one file per report).
- Reports are reached from a link on Home and one under Settings; the bottom bar stays as it is.
- Closing stock is valued at **average cost**: the weighted average of every purchase up to the date. Earnings on a sale keep the agreed rule (cost in the latest purchase on or before the sale).
- Items marked not for business (vouchers, personal items) are included in purchases as an expense, on their own column so they can be seen.
- GST is not decided: the owner is not registered and annual earnings are below the threshold. Only the goods and services split is kept.
- A stock count is done each 31 March, so closing values for past years are reliable.

## Risks and notes

- **Stock as of a date.** Stock is derived from the last count forward. A report for a past month needs the same rule evaluated on that date. The code can do it, but a past period with no count before it reads from the first purchase, so closing values for old periods are only as good as the counts. A stock count at each financial year end would make them reliable.
- **Supplier advance.** The prepaid advance is not tracked as a balance (agreed earlier). Purchases show the value bought, not how it was paid, so the accountant needs the advance and its use from the supplier's statement.
- **GST.** Not decided. If the owner registers later, GSTIN, HSN and SAC codes, tax lines and tax-inclusive prices are a separate phase.
- **Typed charge lines** are all treated as services. A typed line that is really goods would be mis-split; the cleanup done so far removed the known ones.

## Not in this phase

GST invoices and returns, a supplier advance ledger, bank statement matching, budgets.
