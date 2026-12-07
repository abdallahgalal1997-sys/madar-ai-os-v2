# V2 Foundation 07 — Business Intelligence (Dev.16, partial)

## Scope and implementation
- `madar/business_intelligence.py`: read-only SQLite analytics endpoint `/api/v1/companies/{company}/business-intelligence`. Reuses the operational journal and existing report visibility. No migrations or write actions.
- Cairo inclusive date interval, maximum 366 days, comparison with immediately preceding interval of equal length. Totals: gross invoices, posted returns, net sales, posted receipts, expenses, distinct unified/legacy invoice count, quantities including bonus, and reference margin for owner/accountant only. No missing cost is assumed to be zero.
- Groups: day, original order actor for sales/returns (receipt/expense actor for other movements), order team snapshot, product, customer. Team/product groups show sales/returns only; customer groups exclude expenses without customers. Current company membership/assigned customer scope follows existing operational reports. Group counts are distinct within each group, not additive across products. Group output capped at 366 groups; first 12 are visualized. Detail pages have 30 posted journal movements each; unified invoice details remain line-level, with source document link. Receipt details link to customer statement; expense details expose reference only.
- `web/app.js`, `web/style.css`: responsive reports workspace with interval presets, comparison cards, grouped bars, group table, drill-down and pagination. Existing financial, item, delivery, margin and reconciliation reports retained under detailed reports. Net sales and margin cards are informational; separate sales/returns cards drill to original records.

## Verification
- `PYTHONPATH=.:tests python -m unittest test_business_intelligence test_performance.PerformanceTests test_finance_workspace -q` — 13 tests passed, covering unified invoices, return and margin, missing cost, permissions, cross-tenant 404, snapshot team, equal previous period, paging, invalid filters and prior finance/performance regressions.
- `node --check web/app.js` and Python compilation passed.
- `python tests/browser_bi_v2.py`: 4 Chromium viewport/role scenarios passed through the same local API proxy as prior tests; checked group drill, link, legacy navigation, role cost visibility, no JS errors and no horizontal document overflow. Screenshots use seeded test data. No real Android, PostgreSQL, load testing or full regression.
- SQLite schema stays 52. No production deployment.

## Limits
- Reference margin is not statutory COGS or net profit, and missing cost can make it partial. Existing receipt attribution and assigned-customer access differ from incentive calculations; do not use reports as payroll settlement. No historical receipt-team attribution, forecast, export, growth cohort or configurable reports in this batch. Performance/targets remain in the existing field workspace. Legacy reports still use their separate filters. No new business/financial write path.
