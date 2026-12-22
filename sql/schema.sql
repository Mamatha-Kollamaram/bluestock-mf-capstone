-- ============================================================================
-- Bluestock Fintech Mutual Fund Analytics Capstone
-- SQLite Star Schema (db/bluestock_mf.db)
-- Column names match exact cleaned CSV headers from data/processed/.
-- ============================================================================

PRAGMA foreign_keys = ON;

-- Drop fact tables first (respecting FK dependencies), then dimensions
DROP TABLE IF EXISTS fact_benchmarks;
DROP TABLE IF EXISTS fact_industry_folios;
DROP TABLE IF EXISTS fact_category_inflows;
DROP TABLE IF EXISTS fact_sip_industry;
DROP TABLE IF EXISTS fact_aum;
DROP TABLE IF EXISTS fact_portfolio;
DROP TABLE IF EXISTS fact_performance;
DROP TABLE IF EXISTS fact_transactions;
DROP TABLE IF EXISTS fact_nav;
DROP TABLE IF EXISTS dim_date;
DROP TABLE IF EXISTS dim_fund;

-- ----------------------------------------------------------------------------
-- DIMENSION 1: dim_fund (source: 01_fund_master.csv)
-- ----------------------------------------------------------------------------
CREATE TABLE dim_fund (
    amfi_code           INTEGER PRIMARY KEY,
    fund_house          TEXT    NOT NULL,
    scheme_name         TEXT    NOT NULL,
    category            TEXT    NOT NULL,
    sub_category        TEXT    NOT NULL,
    plan                TEXT    NOT NULL CHECK (plan IN ('Direct', 'Regular')),
    launch_date         TEXT    NOT NULL,
    benchmark           TEXT    NOT NULL,
    expense_ratio_pct   REAL    NOT NULL CHECK (expense_ratio_pct >= 0),
    exit_load_pct       REAL    NOT NULL CHECK (exit_load_pct >= 0),
    min_sip_amount      INTEGER NOT NULL CHECK (min_sip_amount >= 0),
    min_lumpsum_amount  INTEGER NOT NULL CHECK (min_lumpsum_amount >= 0),
    fund_manager        TEXT    NOT NULL,
    risk_category       TEXT    NOT NULL,
    sebi_category_code  TEXT    NOT NULL
);

-- ----------------------------------------------------------------------------
-- DIMENSION 2: dim_date (generated continuous calendar spine)
-- ----------------------------------------------------------------------------
CREATE TABLE dim_date (
    date_id     INTEGER PRIMARY KEY,           -- YYYYMMDD
    date        TEXT    NOT NULL UNIQUE,       -- YYYY-MM-DD
    year        INTEGER NOT NULL,
    month       INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
    quarter     INTEGER NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    is_weekday  INTEGER NOT NULL CHECK (is_weekday IN (0, 1))
);

-- ----------------------------------------------------------------------------
-- FACT 1: fact_nav (source: 02_nav_history.csv -> clean_nav.csv)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_nav (
    amfi_code         INTEGER NOT NULL,
    date              TEXT    NOT NULL,
    nav               REAL    NOT NULL CHECK (nav > 0),
    daily_return_pct  REAL,
    PRIMARY KEY (amfi_code, date),
    FOREIGN KEY (amfi_code) REFERENCES dim_fund (amfi_code),
    FOREIGN KEY (date)      REFERENCES dim_date (date)
);

-- ----------------------------------------------------------------------------
-- FACT 2: fact_transactions (source: 08_investor_transactions.csv -> clean_transactions.csv)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_transactions (
    tx_id               TEXT    PRIMARY KEY,
    investor_id         TEXT    NOT NULL,
    transaction_date    TEXT    NOT NULL,
    amfi_code           INTEGER NOT NULL,
    transaction_type    TEXT    NOT NULL CHECK (transaction_type IN ('SIP', 'Lumpsum', 'Redemption')),
    amount_inr          INTEGER NOT NULL CHECK (amount_inr > 0),
    state               TEXT    NOT NULL,
    city                TEXT    NOT NULL,
    city_tier           TEXT    NOT NULL CHECK (city_tier IN ('T30', 'B30')),
    age_group           TEXT    NOT NULL,
    gender              TEXT    NOT NULL,
    annual_income_lakh  REAL    NOT NULL CHECK (annual_income_lakh >= 0),
    payment_mode        TEXT    NOT NULL,
    kyc_status          TEXT    NOT NULL CHECK (kyc_status IN ('Verified', 'Pending')),
    FOREIGN KEY (amfi_code)        REFERENCES dim_fund (amfi_code),
    FOREIGN KEY (transaction_date) REFERENCES dim_date (date)
);

-- ----------------------------------------------------------------------------
-- FACT 3: fact_performance (source: 07_scheme_performance.csv -> clean_performance.csv)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_performance (
    amfi_code               INTEGER PRIMARY KEY,
    scheme_name             TEXT    NOT NULL,
    fund_house              TEXT    NOT NULL,
    category                TEXT    NOT NULL,
    plan                    TEXT    NOT NULL,
    return_1yr_pct          REAL    NOT NULL,
    return_3yr_pct          REAL    NOT NULL,
    return_5yr_pct          REAL    NOT NULL,
    benchmark_3yr_pct       REAL    NOT NULL,
    alpha                   REAL    NOT NULL,
    beta                    REAL    NOT NULL,
    sharpe_ratio            REAL    NOT NULL,
    sortino_ratio           REAL    NOT NULL,
    std_dev_ann_pct         REAL    NOT NULL,
    max_drawdown_pct        REAL    NOT NULL,
    aum_crore               INTEGER NOT NULL CHECK (aum_crore >= 0),
    expense_ratio_pct       REAL    NOT NULL CHECK (expense_ratio_pct >= 0),
    morningstar_rating      INTEGER NOT NULL CHECK (morningstar_rating BETWEEN 1 AND 5),
    risk_grade              TEXT    NOT NULL,
    is_negative_sharpe      INTEGER NOT NULL CHECK (is_negative_sharpe IN (0, 1)),
    expense_ratio_in_range  INTEGER NOT NULL CHECK (expense_ratio_in_range IN (0, 1)),
    FOREIGN KEY (amfi_code) REFERENCES dim_fund (amfi_code)
);

-- ----------------------------------------------------------------------------
-- FACT 4: fact_portfolio (source: 09_portfolio_holdings.csv)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_portfolio (
    amfi_code          INTEGER NOT NULL,
    stock_symbol       TEXT    NOT NULL,
    stock_name         TEXT    NOT NULL,
    sector             TEXT    NOT NULL,
    weight_pct         REAL    NOT NULL CHECK (weight_pct >= 0),
    market_value_cr    REAL    NOT NULL CHECK (market_value_cr >= 0),
    current_price_inr  REAL    NOT NULL CHECK (current_price_inr >= 0),
    portfolio_date     TEXT    NOT NULL,
    PRIMARY KEY (amfi_code, stock_symbol, portfolio_date),
    FOREIGN KEY (amfi_code)      REFERENCES dim_fund (amfi_code),
    FOREIGN KEY (portfolio_date) REFERENCES dim_date (date)
);

-- ----------------------------------------------------------------------------
-- FACT 5: fact_aum (source: 03_aum_by_fund_house.csv)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_aum (
    date            TEXT    NOT NULL,
    fund_house      TEXT    NOT NULL,
    aum_lakh_crore  REAL    NOT NULL CHECK (aum_lakh_crore >= 0),
    aum_crore       INTEGER NOT NULL CHECK (aum_crore >= 0),
    num_schemes     INTEGER NOT NULL CHECK (num_schemes >= 0),
    PRIMARY KEY (date, fund_house),
    FOREIGN KEY (date) REFERENCES dim_date (date)
);

-- ----------------------------------------------------------------------------
-- FACT 6: fact_sip_industry (source: 04_monthly_sip_inflows.csv)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_sip_industry (
    month                      TEXT    PRIMARY KEY,  -- YYYY-MM
    sip_inflow_crore           INTEGER NOT NULL CHECK (sip_inflow_crore >= 0),
    active_sip_accounts_crore  REAL    NOT NULL CHECK (active_sip_accounts_crore >= 0),
    new_sip_accounts_lakh      REAL    NOT NULL CHECK (new_sip_accounts_lakh >= 0),
    sip_aum_lakh_crore         REAL    NOT NULL CHECK (sip_aum_lakh_crore >= 0),
    yoy_growth_pct             REAL
);

-- ----------------------------------------------------------------------------
-- FACT 7: fact_category_inflows (source: 05_category_inflows.csv)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_category_inflows (
    month             TEXT NOT NULL,  -- YYYY-MM
    category          TEXT NOT NULL,
    net_inflow_crore  REAL NOT NULL,
    PRIMARY KEY (month, category)
);

-- ----------------------------------------------------------------------------
-- FACT 8: fact_industry_folios (source: 06_industry_folio_count.csv)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_industry_folios (
    month                TEXT PRIMARY KEY,  -- YYYY-MM
    total_folios_crore   REAL NOT NULL CHECK (total_folios_crore >= 0),
    equity_folios_crore  REAL NOT NULL CHECK (equity_folios_crore >= 0),
    debt_folios_crore    REAL NOT NULL CHECK (debt_folios_crore >= 0),
    hybrid_folios_crore  REAL NOT NULL CHECK (hybrid_folios_crore >= 0),
    others_folios_crore  REAL NOT NULL CHECK (others_folios_crore >= 0)
);

-- ----------------------------------------------------------------------------
-- FACT 9: fact_benchmarks (source: 10_benchmark_indices.csv)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_benchmarks (
    date         TEXT NOT NULL,
    index_name   TEXT NOT NULL,
    close_value  REAL NOT NULL CHECK (close_value > 0),
    PRIMARY KEY (date, index_name),
    FOREIGN KEY (date) REFERENCES dim_date (date)
);

-- ----------------------------------------------------------------------------
-- INDEXES for fast analytical queries
-- ----------------------------------------------------------------------------
CREATE INDEX idx_dim_fund_house        ON dim_fund (fund_house);
CREATE INDEX idx_dim_fund_category     ON dim_fund (category, sub_category);
CREATE INDEX idx_dim_date_year_month   ON dim_date (year, month);

CREATE INDEX idx_fact_nav_amfi_code    ON fact_nav (amfi_code);
CREATE INDEX idx_fact_nav_date         ON fact_nav (date);

CREATE INDEX idx_fact_tx_amfi_code     ON fact_transactions (amfi_code);
CREATE INDEX idx_fact_tx_date          ON fact_transactions (transaction_date);
CREATE INDEX idx_fact_tx_state         ON fact_transactions (state);
CREATE INDEX idx_fact_tx_type_kyc      ON fact_transactions (transaction_type, kyc_status);
CREATE INDEX idx_fact_tx_city_tier     ON fact_transactions (city_tier);

CREATE INDEX idx_fact_perf_amfi_code   ON fact_performance (amfi_code);
CREATE INDEX idx_fact_perf_return_3yr  ON fact_performance (return_3yr_pct DESC);

CREATE INDEX idx_fact_port_amfi_code   ON fact_portfolio (amfi_code);
CREATE INDEX idx_fact_port_date        ON fact_portfolio (portfolio_date);
CREATE INDEX idx_fact_port_sector      ON fact_portfolio (sector);

CREATE INDEX idx_fact_aum_date         ON fact_aum (date);
CREATE INDEX idx_fact_aum_fund_house   ON fact_aum (fund_house);

CREATE INDEX idx_fact_cat_inflows_cat  ON fact_category_inflows (category);
CREATE INDEX idx_fact_bench_date       ON fact_benchmarks (date);
CREATE INDEX idx_fact_bench_index      ON fact_benchmarks (index_name);
