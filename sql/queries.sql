-- ============================================================================
-- Bluestock Fintech Mutual Fund Analytics Capstone
-- 10 Analytical SQL Queries (SQLite dialect, tested against db/bluestock_mf.db)
-- ============================================================================

-- Q1. Top 5 fund houses by latest AUM
SELECT
    date AS latest_date,
    fund_house,
    aum_lakh_crore,
    aum_crore,
    num_schemes
FROM fact_aum
WHERE date = (SELECT MAX(date) FROM fact_aum)
ORDER BY aum_crore DESC
LIMIT 5;

-- Q2. Average NAV per month (across all schemes)
SELECT
    printf('%04d-%02d', d.year, d.month) AS year_month,
    COUNT(DISTINCT n.amfi_code)          AS active_schemes,
    COUNT(*)                             AS nav_observations,
    ROUND(AVG(n.nav), 2)                 AS avg_nav,
    ROUND(MIN(n.nav), 2)                 AS min_nav,
    ROUND(MAX(n.nav), 2)                 AS max_nav
FROM fact_nav n
JOIN dim_date d
  ON n.date = d.date
GROUP BY d.year, d.month
ORDER BY d.year, d.month;

-- Q3. Monthly SIP inflow YoY growth (reported + SQL LAG verification)
SELECT
    month,
    sip_inflow_crore,
    LAG(sip_inflow_crore, 12) OVER (ORDER BY month) AS prev_year_inflow_crore,
    ROUND(
        (sip_inflow_crore - LAG(sip_inflow_crore, 12) OVER (ORDER BY month)) * 100.0
        / NULLIF(LAG(sip_inflow_crore, 12) OVER (ORDER BY month), 0),
        2
    ) AS calc_yoy_growth_pct,
    yoy_growth_pct AS reported_yoy_growth_pct
FROM fact_sip_industry
ORDER BY month;

-- Q4. Transactions (count & total amount) by state
SELECT
    state,
    COUNT(*)                                                                  AS tx_count,
    SUM(amount_inr)                                                           AS total_amount_inr,
    ROUND(SUM(amount_inr) / 10000000.0, 2)                                    AS total_amount_crore,
    ROUND(AVG(amount_inr), 2)                                                 AS avg_amount_inr,
    ROUND(SUM(amount_inr) * 100.0 / (SELECT SUM(amount_inr) FROM fact_transactions), 2) AS value_share_pct
FROM fact_transactions
GROUP BY state
ORDER BY total_amount_inr DESC;

-- Q5. Funds with expense_ratio_pct < 1%
SELECT
    amfi_code,
    scheme_name,
    fund_house,
    category,
    sub_category,
    plan,
    expense_ratio_pct
FROM dim_fund
WHERE expense_ratio_pct < 1.0
ORDER BY expense_ratio_pct ASC, scheme_name ASC;

-- Q6. Top 5 performing schemes by 3-year return (joined with dim_fund)
SELECT
    f.amfi_code,
    f.scheme_name,
    f.fund_house,
    f.sub_category,
    f.plan,
    p.return_1yr_pct,
    p.return_3yr_pct,
    p.return_5yr_pct,
    p.sharpe_ratio,
    p.morningstar_rating
FROM fact_performance p
JOIN dim_fund f
  ON p.amfi_code = f.amfi_code
ORDER BY p.return_3yr_pct DESC
LIMIT 5;

-- Q7. Transaction split by type (SIP vs Lumpsum vs Redemption)
SELECT
    transaction_type,
    COUNT(*)                                                                            AS tx_count,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM fact_transactions), 2)               AS count_share_pct,
    SUM(amount_inr)                                                                     AS total_amount_inr,
    ROUND(SUM(amount_inr) / 10000000.0, 2)                                              AS total_amount_crore,
    ROUND(SUM(amount_inr) * 100.0 / (SELECT SUM(amount_inr) FROM fact_transactions), 2) AS value_share_pct,
    ROUND(AVG(amount_inr), 2)                                                           AS avg_ticket_inr
FROM fact_transactions
GROUP BY transaction_type
ORDER BY total_amount_inr DESC;

-- Q8. T30 vs B30 city tier contribution
SELECT
    city_tier,
    COUNT(*)                                                                            AS tx_count,
    COUNT(DISTINCT investor_id)                                                         AS unique_investors,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM fact_transactions), 2)               AS count_share_pct,
    SUM(amount_inr)                                                                     AS total_amount_inr,
    ROUND(SUM(amount_inr) / 10000000.0, 2)                                              AS total_amount_crore,
    ROUND(SUM(amount_inr) * 100.0 / (SELECT SUM(amount_inr) FROM fact_transactions), 2) AS value_share_pct,
    ROUND(AVG(amount_inr), 2)                                                           AS avg_ticket_inr
FROM fact_transactions
GROUP BY city_tier
ORDER BY total_amount_inr DESC;

-- Q9. Top 5 sectors by average portfolio weight
SELECT
    sector,
    COUNT(*)                         AS holding_records,
    COUNT(DISTINCT amfi_code)        AS schemes_exposed,
    ROUND(AVG(weight_pct), 2)        AS avg_weight_pct,
    ROUND(SUM(market_value_cr), 2)   AS total_market_value_cr
FROM fact_portfolio
GROUP BY sector
ORDER BY avg_weight_pct DESC
LIMIT 5;

-- Q10. KYC status breakdown
SELECT
    kyc_status,
    COUNT(*)                                                                            AS tx_count,
    COUNT(DISTINCT investor_id)                                                         AS unique_investors,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM fact_transactions), 2)               AS count_share_pct,
    SUM(amount_inr)                                                                     AS total_amount_inr,
    ROUND(SUM(amount_inr) / 10000000.0, 2)                                              AS total_amount_crore,
    ROUND(SUM(amount_inr) * 100.0 / (SELECT SUM(amount_inr) FROM fact_transactions), 2) AS value_share_pct
FROM fact_transactions
GROUP BY kyc_status
ORDER BY tx_count DESC;
