# Bluestock Fintech Mutual Fund Analytics Capstone — Data Dictionary

- **Database**: `db/bluestock_mf.db` (SQLite 3, `PRAGMA foreign_keys = ON`)
- **Schema Script**: `sql/schema.sql`
- **ETL Script**: `scripts/data_cleaning.py`
- **Total Tables**: 11 (2 dimension tables, 9 fact tables)
- **Date Spine**: `2022-01-03` to `2026-05-29` (1,608 continuous calendar days, covering all weekday trading dates plus weekend transaction and quarter-end AUM dates)

---

## Table Overview

| Table Name | Role | Source CSV | Processed CSV | Rows | Primary Key |
|---|---|---|---|---:|---|
| `dim_fund` | Dimension | `01_fund_master.csv` | `clean_fund_master.csv` | 40 | `amfi_code` |
| `dim_date` | Dimension | Generated from NAV + fact dates | `dim_date.csv` | 1,608 | `date_id` |
| `fact_nav` | Fact | `02_nav_history.csv` | `clean_nav.csv` | 46,000 | `(amfi_code, date)` |
| `fact_transactions` | Fact | `08_investor_transactions.csv` | `clean_transactions.csv` | 32,778 | `tx_id` |
| `fact_performance` | Fact | `07_scheme_performance.csv` | `clean_performance.csv` | 40 | `amfi_code` |
| `fact_portfolio` | Fact | `09_portfolio_holdings.csv` | `clean_portfolio_holdings.csv` | 322 | `(amfi_code, stock_symbol, portfolio_date)` |
| `fact_aum` | Fact | `03_aum_by_fund_house.csv` | `clean_aum_by_fund_house.csv` | 90 | `(date, fund_house)` |
| `fact_sip_industry` | Fact | `04_monthly_sip_inflows.csv` | `clean_monthly_sip_inflows.csv` | 48 | `month` |
| `fact_category_inflows` | Fact | `05_category_inflows.csv` | `clean_category_inflows.csv` | 144 | `(month, category)` |
| `fact_industry_folios` | Fact | `06_industry_folio_count.csv` | `clean_industry_folio_count.csv` | 21 | `month` |
| `fact_benchmarks` | Fact | `10_benchmark_indices.csv` | `clean_benchmark_indices.csv` | 8,050 | `(date, index_name)` |

---

## 1. `dim_fund`
**Source**: `data/raw/01_fund_master.csv` | **Processed**: `data/processed/clean_fund_master.csv` | **Rows**: 40

| Column | SQLite Type | Key / Constraint | Description |
|---|---|---|---|
| `amfi_code` | `INTEGER` | `PK` | Unique AMFI scheme code identifier |
| `fund_house` | `TEXT` | `NOT NULL` | Asset Management Company (AMC) name (10 fund houses) |
| `scheme_name` | `TEXT` | `NOT NULL` | Full mutual fund scheme name |
| `category` | `TEXT` | `NOT NULL` | Broad category (`Equity`, `Debt`) |
| `sub_category` | `TEXT` | `NOT NULL` | SEBI sub-category (12 values, e.g., `Large Cap`, `Small Cap`, `Liquid`, `Gilt`) |
| `plan` | `TEXT` | `NOT NULL`, CHECK (`Direct`/`Regular`) | Investment plan type |
| `launch_date` | `TEXT` | `NOT NULL` | Scheme launch date (`YYYY-MM-DD`) |
| `benchmark` | `TEXT` | `NOT NULL` | Assigned benchmark TRI index name |
| `expense_ratio_pct` | `REAL` | `NOT NULL`, `>= 0` | Total expense ratio (%) |
| `exit_load_pct` | `REAL` | `NOT NULL`, `>= 0` | Exit load percentage |
| `min_sip_amount` | `INTEGER` | `NOT NULL`, `>= 0` | Minimum SIP installment amount (INR) |
| `min_lumpsum_amount` | `INTEGER` | `NOT NULL`, `>= 0` | Minimum lumpsum investment amount (INR) |
| `fund_manager` | `TEXT` | `NOT NULL` | Name of primary fund manager |
| `risk_category` | `TEXT` | `NOT NULL` | Riskometer grade (`Low`, `Moderate`, `Moderately High`, `High`, `Very High`) |
| `sebi_category_code` | `TEXT` | `NOT NULL` | SEBI internal category code (9 codes, e.g., `EC01`, `DC01`, `EI01`) |

---

## 2. `dim_date`
**Source**: Derived continuous calendar range spanning `02_nav_history.csv` and all date-based fact tables | **Processed**: `data/processed/dim_date.csv` | **Rows**: 1,608

| Column | SQLite Type | Key / Constraint | Description |
|---|---|---|---|
| `date_id` | `INTEGER` | `PK` | Surrogate date key in `YYYYMMDD` integer format |
| `date` | `TEXT` | `NOT NULL UNIQUE` | ISO calendar date (`YYYY-MM-DD`) |
| `year` | `INTEGER` | `NOT NULL` | Calendar year (2022–2026) |
| `month` | `INTEGER` | `NOT NULL`, 1–12 | Calendar month number |
| `quarter` | `INTEGER` | `NOT NULL`, 1–4 | Calendar quarter number |
| `is_weekday` | `INTEGER` | `NOT NULL`, 0/1 | `1` for Monday–Friday, `0` for Saturday–Sunday |

---

## 3. `fact_nav`
**Source**: `data/raw/02_nav_history.csv` | **Processed**: `data/processed/clean_nav.csv` | **Rows**: 46,000 (40 schemes × 1,150 trading days)

| Column | SQLite Type | Key / Constraint | Description |
|---|---|---|---|
| `amfi_code` | `INTEGER` | `PK`, `FK -> dim_fund(amfi_code)` | AMFI scheme identifier |
| `date` | `TEXT` | `PK`, `FK -> dim_date(date)` | NAV reporting date (`YYYY-MM-DD`, range `2022-01-03` to `2026-05-29`) |
| `nav` | `REAL` | `NOT NULL`, `> 0` | Net Asset Value per unit (INR), forward-filled per scheme if missing |
| `daily_return_pct` | `REAL` | Nullable (first date per scheme) | Day-over-day percentage return: `(nav_t / nav_{t-1} - 1) * 100` |

---

## 4. `fact_transactions`
**Source**: `data/raw/08_investor_transactions.csv` | **Processed**: `data/processed/clean_transactions.csv` | **Rows**: 32,778 (`2024-01-01` to `2025-05-30`)

| Column | SQLite Type | Key / Constraint | Description |
|---|---|---|---|
| `tx_id` | `TEXT` | `PK` | Generated unique transaction key (`TX000001`–`TX032778`) |
| `investor_id` | `TEXT` | `NOT NULL` | Investor identifier (e.g., `INV003054`) |
| `transaction_date` | `TEXT` | `NOT NULL`, `FK -> dim_date(date)` | Transaction date (`YYYY-MM-DD`; includes weekend transactions) |
| `amfi_code` | `INTEGER` | `NOT NULL`, `FK -> dim_fund(amfi_code)` | AMFI scheme identifier |
| `transaction_type` | `TEXT` | `NOT NULL`, CHECK | Standardized type (`SIP`, `Lumpsum`, `Redemption`) |
| `amount_inr` | `INTEGER` | `NOT NULL`, `> 0` | Transaction value in INR |
| `state` | `TEXT` | `NOT NULL` | Investor state (12 states) |
| `city` | `TEXT` | `NOT NULL` | Investor city |
| `city_tier` | `TEXT` | `NOT NULL`, CHECK (`T30`/`B30`) | AMFI city classification (Top 30 vs Beyond 30) |
| `age_group` | `TEXT` | `NOT NULL` | Age bracket (`18-25`, `26-35`, `36-45`, `46-55`, `56+`) |
| `gender` | `TEXT` | `NOT NULL` | Investor gender (`Male`, `Female`) |
| `annual_income_lakh` | `REAL` | `NOT NULL`, `>= 0` | Reported annual income in INR lakh |
| `payment_mode` | `TEXT` | `NOT NULL` | Payment channel (`UPI`, `Mandate`, `Net Banking`, `Cheque`) |
| `kyc_status` | `TEXT` | `NOT NULL`, CHECK | KYC verification status (`Verified`, `Pending`) |

---

## 5. `fact_performance`
**Source**: `data/raw/07_scheme_performance.csv` | **Processed**: `data/processed/clean_performance.csv` | **Rows**: 40

| Column | SQLite Type | Key / Constraint | Description |
|---|---|---|---|
| `amfi_code` | `INTEGER` | `PK`, `FK -> dim_fund(amfi_code)` | AMFI scheme identifier |
| `scheme_name` | `TEXT` | `NOT NULL` | Scheme name |
| `fund_house` | `TEXT` | `NOT NULL` | AMC name |
| `category` | `TEXT` | `NOT NULL` | Fund sub-category label |
| `plan` | `TEXT` | `NOT NULL` | Plan type (`Direct`, `Regular`) |
| `return_1yr_pct` | `REAL` | `NOT NULL` | 1-year trailing return (%) |
| `return_3yr_pct` | `REAL` | `NOT NULL` | 3-year annualized return (%) |
| `return_5yr_pct` | `REAL` | `NOT NULL` | 5-year annualized return (%) |
| `benchmark_3yr_pct` | `REAL` | `NOT NULL` | Benchmark 3-year annualized return (%) |
| `alpha` | `REAL` | `NOT NULL` | Jensen's alpha (excess return vs benchmark) |
| `beta` | `REAL` | `NOT NULL` | Portfolio beta (sensitivity to benchmark) |
| `sharpe_ratio` | `REAL` | `NOT NULL` | Risk-adjusted return (Sharpe ratio) |
| `sortino_ratio` | `REAL` | `NOT NULL` | Downside risk-adjusted return (Sortino ratio) |
| `std_dev_ann_pct` | `REAL` | `NOT NULL` | Annualized standard deviation (%) |
| `max_drawdown_pct` | `REAL` | `NOT NULL` | Maximum peak-to-trough drawdown (%) |
| `aum_crore` | `INTEGER` | `NOT NULL`, `>= 0` | Scheme AUM in INR crore |
| `expense_ratio_pct` | `REAL` | `NOT NULL`, `>= 0` | Expense ratio (%) |
| `morningstar_rating` | `INTEGER` | `NOT NULL`, 1–5 | Star rating (1–5) |
| `risk_grade` | `TEXT` | `NOT NULL` | Risk grade (matches `dim_fund.risk_category`) |
| `is_negative_sharpe` | `INTEGER` | `NOT NULL`, 0/1 | Derived flag: `1` if `sharpe_ratio < 0` (0 flagged in current data) |
| `expense_ratio_in_range` | `INTEGER` | `NOT NULL`, 0/1 | Derived flag: `1` if `expense_ratio_pct` between `0.1` and `2.5` (40/40 pass) |

---

## 6. `fact_portfolio`
**Source**: `data/raw/09_portfolio_holdings.csv` | **Processed**: `data/processed/clean_portfolio_holdings.csv` | **Rows**: 322 (34 Equity schemes; 6 Debt schemes excluded as expected)

| Column | SQLite Type | Key / Constraint | Description |
|---|---|---|---|
| `amfi_code` | `INTEGER` | `PK`, `FK -> dim_fund(amfi_code)` | AMFI scheme identifier |
| `stock_symbol` | `TEXT` | `PK` | Uppercase NSE ticker symbol (e.g., `HDFCBANK`, `POWERGRID`) |
| `stock_name` | `TEXT` | `NOT NULL` | Full company name |
| `sector` | `TEXT` | `NOT NULL` | Industry sector (14 sectors) |
| `weight_pct` | `REAL` | `NOT NULL`, `>= 0` | Portfolio holding weight (%) |
| `market_value_cr` | `REAL` | `NOT NULL`, `>= 0` | Holding market value in INR crore |
| `current_price_inr` | `REAL` | `NOT NULL`, `>= 0` | Reference stock price (INR) |
| `portfolio_date` | `TEXT` | `PK`, `FK -> dim_date(date)` | Portfolio disclosure date (`2025-12-31`) |

---

## 7. `fact_aum`
**Source**: `data/raw/03_aum_by_fund_house.csv` | **Processed**: `data/processed/clean_aum_by_fund_house.csv` | **Rows**: 90 (10 AMCs × 9 reporting dates)

| Column | SQLite Type | Key / Constraint | Description |
|---|---|---|---|
| `date` | `TEXT` | `PK`, `FK -> dim_date(date)` | Quarter-end/reporting date (`2022-03-31` to `2025-12-31`) |
| `fund_house` | `TEXT` | `PK` | AMC name (10 fund houses) |
| `aum_lakh_crore` | `REAL` | `NOT NULL`, `>= 0` | Assets Under Management in INR lakh crore |
| `aum_crore` | `INTEGER` | `NOT NULL`, `>= 0` | Assets Under Management in INR crore |
| `num_schemes` | `INTEGER` | `NOT NULL`, `>= 0` | Number of active schemes reported |

---

## 8. `fact_sip_industry`
**Source**: `data/raw/04_monthly_sip_inflows.csv` | **Processed**: `data/processed/clean_monthly_sip_inflows.csv` | **Rows**: 48 (`2022-01` to `2025-12`)

| Column | SQLite Type | Key / Constraint | Description |
|---|---|---|---|
| `month` | `TEXT` | `PK` | Reporting month (`YYYY-MM`) |
| `sip_inflow_crore` | `INTEGER` | `NOT NULL`, `>= 0` | Total industry SIP contribution in INR crore |
| `active_sip_accounts_crore` | `REAL` | `NOT NULL`, `>= 0` | Active SIP accounts (crore) |
| `new_sip_accounts_lakh` | `REAL` | `NOT NULL`, `>= 0` | New SIP registrations in the month (lakh) |
| `sip_aum_lakh_crore` | `REAL` | `NOT NULL`, `>= 0` | Industry SIP AUM in INR lakh crore |
| `yoy_growth_pct` | `REAL` | Nullable (12 nulls in 2022) | Year-over-year SIP inflow growth (%) |

---

## 9. `fact_category_inflows`
**Source**: `data/raw/05_category_inflows.csv` | **Processed**: `data/processed/clean_category_inflows.csv` | **Rows**: 144 (`2024-04` to `2025-03` × 12 categories)

| Column | SQLite Type | Key / Constraint | Description |
|---|---|---|---|
| `month` | `TEXT` | `PK` | Reporting month (`YYYY-MM`) |
| `category` | `TEXT` | `PK` | Mutual fund category (12 categories) |
| `net_inflow_crore` | `REAL` | `NOT NULL` | Net inflow (positive) or outflow (negative) in INR crore |

---

## 10. `fact_industry_folios`
**Source**: `data/raw/06_industry_folio_count.csv` | **Processed**: `data/processed/clean_industry_folio_count.csv` | **Rows**: 21 (`2022-01` to `2025-12`, quarterly/monthly snapshots)

| Column | SQLite Type | Key / Constraint | Description |
|---|---|---|---|
| `month` | `TEXT` | `PK` | Reporting month (`YYYY-MM`) |
| `total_folios_crore` | `REAL` | `NOT NULL`, `>= 0` | Total industry folios (crore) |
| `equity_folios_crore` | `REAL` | `NOT NULL`, `>= 0` | Equity scheme folios (crore) |
| `debt_folios_crore` | `REAL` | `NOT NULL`, `>= 0` | Debt scheme folios (crore) |
| `hybrid_folios_crore` | `REAL` | `NOT NULL`, `>= 0` | Hybrid scheme folios (crore) |
| `others_folios_crore` | `REAL` | `NOT NULL`, `>= 0` | Index/ETF/FoF/other folios (crore) |

---

## 11. `fact_benchmarks`
**Source**: `data/raw/10_benchmark_indices.csv` | **Processed**: `data/processed/clean_benchmark_indices.csv` | **Rows**: 8,050 (7 indices × 1,150 trading days)

| Column | SQLite Type | Key / Constraint | Description |
|---|---|---|---|
| `date` | `TEXT` | `PK`, `FK -> dim_date(date)` | Trading date (`YYYY-MM-DD`, `2022-01-03` to `2026-05-29`) |
| `index_name` | `TEXT` | `PK` | Benchmark index code (`NIFTY50`, `NIFTY100`, `NIFTY500`, `NIFTY_MIDCAP150`, `BSE_SMALLCAP`, `CRISIL_GILT`, `CRISIL_LIQUID`) |
| `close_value` | `REAL` | `NOT NULL`, `> 0` | Daily closing index level |

---

## Data Quality Notes
1. **AMFI Referential Integrity**: All 40 schemes in `01_fund_master.csv` match 100% across `02_nav_history.csv`, `07_scheme_performance.csv`, and `08_investor_transactions.csv`. Six Debt schemes (`119120`, `100025`, `120507`, `118636`, `120844`, `101208`) are absent from `09_portfolio_holdings.csv` because it contains equity stock holdings only.
2. **Continuous `dim_date` Spine**: `08_investor_transactions.csv` includes weekend transactions (146 distinct weekend dates) and `03_aum_by_fund_house.csv` includes weekend quarter-end dates (`2023-09-30`, `2024-03-31`). Building `dim_date` as a continuous calendar ensures zero foreign-key violations.
3. **Expected Nulls**: Only `fact_sip_industry.yoy_growth_pct` contains nulls (12 rows for `2022-01` through `2022-12`, where no 2021 baseline exists).
4. **Performance Checks**: 0 schemes have negative Sharpe ratios; all 40 schemes have `expense_ratio_pct` between `0.55%` and `1.64%` (within the `0.1%–2.5%` validation range).
5. **Transaction Keys**: `08_investor_transactions.csv` lacks a native primary key; deterministic surrogate keys `tx_id` (`TX000001`–`TX032778`) were generated during cleaning.
