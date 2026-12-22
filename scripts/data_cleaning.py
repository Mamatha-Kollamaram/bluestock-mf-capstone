"""Day 2 Data Cleaning & SQLite Star-Schema ETL Pipeline.

Cleans all 10 raw CSV datasets from data/raw/, builds dim_date, saves
processed CSVs into data/processed/, executes sql/schema.sql, loads every
table into db/bluestock_mf.db via SQLAlchemy, and verifies row counts.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, event, text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
SCHEMA_PATH = PROJECT_ROOT / "sql" / "schema.sql"
DB_PATH = PROJECT_ROOT / "db" / "bluestock_mf.db"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def standardize_strings(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize column names and trim whitespace on all string columns."""
    df = df.copy()
    df.columns = [col.strip().lower() for col in df.columns]
    for col in df.select_dtypes(include=["object", "string"]).columns:
        df[col] = df[col].astype("string").str.strip()
    return df


def format_iso_date(series: pd.Series) -> pd.Series:
    """Parse date strings flexibly into ISO YYYY-MM-DD format."""
    parsed = pd.to_datetime(series, errors="coerce")
    bad_count = int(parsed.isna().sum())
    if bad_count > 0:
        logger.warning("Found %d unparseable date value(s); they will become NaT/null.", bad_count)
    return parsed.dt.strftime("%Y-%m-%d")


def format_year_month(series: pd.Series) -> pd.Series:
    """Normalize month values into YYYY-MM strings."""
    parsed = pd.to_datetime(series.astype(str).str.strip(), format="mixed", errors="coerce")
    bad_count = int(parsed.isna().sum())
    if bad_count > 0:
        logger.warning("Found %d unparseable month value(s).", bad_count)
    return parsed.dt.strftime("%Y-%m")


def clean_fund_master(path: Path) -> pd.DataFrame:
    df = standardize_strings(pd.read_csv(path, encoding="utf-8"))
    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="raise").astype("int64")
    df["launch_date"] = format_iso_date(df["launch_date"])
    for col in ["expense_ratio_pct", "exit_load_pct"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").round(4)
    for col in ["min_sip_amount", "min_lumpsum_amount"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("int64")
    df = df.drop_duplicates(subset=["amfi_code"]).sort_values("amfi_code").reset_index(drop=True)
    return df


def clean_nav_history(path: Path) -> pd.DataFrame:
    df = standardize_strings(pd.read_csv(path, encoding="utf-8"))
    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="raise").astype("int64")
    df["date"] = format_iso_date(df["date"])
    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")

    # Drop invalid dates and sort by scheme + date before deduplication & ffill
    df = df.dropna(subset=["amfi_code", "date"])
    before_dedup = len(df)
    df = df.sort_values(["amfi_code", "date"]).drop_duplicates(
        subset=["amfi_code", "date"], keep="last"
    )
    dropped_dups = before_dedup - len(df)
    if dropped_dups > 0:
        logger.info("Removed %d duplicate (amfi_code, date) rows from NAV history.", dropped_dups)

    # Forward-fill missing NAVs within each scheme (handles weekends/holidays)
    missing_before = int(df["nav"].isna().sum())
    df["nav"] = df.groupby("amfi_code")["nav"].ffill()
    missing_after = int(df["nav"].isna().sum())
    if missing_before > 0:
        logger.info(
            "Forward-filled %d missing NAV value(s) (%d leading nulls remaining).",
            missing_before - missing_after,
            missing_after,
        )

    # Validate nav > 0
    invalid_nav = int((df["nav"].isna() | (df["nav"] <= 0)).sum())
    if invalid_nav > 0:
        logger.warning("Dropping %d row(s) with null or non-positive NAV.", invalid_nav)
        df = df[df["nav"] > 0]

    # Compute daily percentage return per scheme
    df["nav"] = df["nav"].round(4)
    df["daily_return_pct"] = (
        df.groupby("amfi_code")["nav"].pct_change().mul(100).round(4)
    )
    df = df[["amfi_code", "date", "nav", "daily_return_pct"]].reset_index(drop=True)
    return df


def clean_aum_by_fund_house(path: Path) -> pd.DataFrame:
    df = standardize_strings(pd.read_csv(path, encoding="utf-8"))
    df["date"] = format_iso_date(df["date"])
    df["aum_lakh_crore"] = pd.to_numeric(df["aum_lakh_crore"], errors="coerce").round(4)
    df["aum_crore"] = pd.to_numeric(df["aum_crore"], errors="coerce").astype("int64")
    df["num_schemes"] = pd.to_numeric(df["num_schemes"], errors="coerce").astype("int64")
    df = (
        df.drop_duplicates(subset=["date", "fund_house"], keep="last")
        .sort_values(["date", "fund_house"])
        .reset_index(drop=True)
    )
    return df


def clean_monthly_sip_inflows(path: Path) -> pd.DataFrame:
    df = standardize_strings(pd.read_csv(path, encoding="utf-8"))
    df["month"] = format_year_month(df["month"])
    df["sip_inflow_crore"] = pd.to_numeric(df["sip_inflow_crore"], errors="coerce").astype("int64")
    for col in ["active_sip_accounts_crore", "new_sip_accounts_lakh", "sip_aum_lakh_crore", "yoy_growth_pct"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").round(2)
    df = (
        df.drop_duplicates(subset=["month"], keep="last")
        .sort_values("month")
        .reset_index(drop=True)
    )
    return df


def clean_category_inflows(path: Path) -> pd.DataFrame:
    df = standardize_strings(pd.read_csv(path, encoding="utf-8"))
    df["month"] = format_year_month(df["month"])
    df["net_inflow_crore"] = pd.to_numeric(df["net_inflow_crore"], errors="coerce").round(2)
    df = (
        df.drop_duplicates(subset=["month", "category"], keep="last")
        .sort_values(["month", "category"])
        .reset_index(drop=True)
    )
    return df


def clean_industry_folio_count(path: Path) -> pd.DataFrame:
    df = standardize_strings(pd.read_csv(path, encoding="utf-8"))
    df["month"] = format_year_month(df["month"])
    for col in [
        "total_folios_crore",
        "equity_folios_crore",
        "debt_folios_crore",
        "hybrid_folios_crore",
        "others_folios_crore",
    ]:
        df[col] = pd.to_numeric(df[col], errors="coerce").round(2)
    df = (
        df.drop_duplicates(subset=["month"], keep="last")
        .sort_values("month")
        .reset_index(drop=True)
    )
    return df


def clean_scheme_performance(path: Path) -> pd.DataFrame:
    df = standardize_strings(pd.read_csv(path, encoding="utf-8"))
    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="raise").astype("int64")

    numeric_float_cols = [
        "return_1yr_pct",
        "return_3yr_pct",
        "return_5yr_pct",
        "benchmark_3yr_pct",
        "alpha",
        "beta",
        "sharpe_ratio",
        "sortino_ratio",
        "std_dev_ann_pct",
        "max_drawdown_pct",
        "expense_ratio_pct",
    ]
    for col in numeric_float_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce").round(4)

    df["aum_crore"] = pd.to_numeric(df["aum_crore"], errors="coerce").astype("int64")
    df["morningstar_rating"] = pd.to_numeric(df["morningstar_rating"], errors="coerce").astype("int64")

    # Flag negative Sharpe ratios and validate expense ratio range [0.1%, 2.5%]
    df["is_negative_sharpe"] = (df["sharpe_ratio"] < 0).astype("int64")
    df["expense_ratio_in_range"] = df["expense_ratio_pct"].between(0.1, 2.5).astype("int64")

    neg_count = int(df["is_negative_sharpe"].sum())
    out_range_count = int((df["expense_ratio_in_range"] == 0).sum())
    logger.info(
        "Performance checks: %d negative Sharpe ratio scheme(s), %d scheme(s) outside 0.1%%-2.5%% expense ratio.",
        neg_count,
        out_range_count,
    )

    df = df.drop_duplicates(subset=["amfi_code"], keep="last").sort_values("amfi_code").reset_index(drop=True)
    return df


def clean_investor_transactions(path: Path) -> pd.DataFrame:
    df = standardize_strings(pd.read_csv(path, encoding="utf-8"))
    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="raise").astype("int64")
    df["transaction_date"] = format_iso_date(df["transaction_date"])
    df["amount_inr"] = pd.to_numeric(df["amount_inr"], errors="coerce")
    df["annual_income_lakh"] = pd.to_numeric(df["annual_income_lakh"], errors="coerce").round(2)

    # Standardize transaction_type -> SIP / Lumpsum / Redemption
    tx_type_map = {
        "sip": "SIP",
        "systematic investment plan": "SIP",
        "lumpsum": "Lumpsum",
        "lump sum": "Lumpsum",
        "one-time": "Lumpsum",
        "redemption": "Redemption",
        "redeem": "Redemption",
    }
    df["transaction_type"] = (
        df["transaction_type"]
        .str.lower()
        .map(tx_type_map)
        .fillna(df["transaction_type"])
    )
    unexpected_types = set(df["transaction_type"].dropna().unique()) - {"SIP", "Lumpsum", "Redemption"}
    if unexpected_types:
        logger.warning("Unexpected transaction_type values found: %s", unexpected_types)

    # Validate & standardize kyc_status
    kyc_map = {
        "verified": "Verified",
        "kyc verified": "Verified",
        "complete": "Verified",
        "pending": "Pending",
        "in progress": "Pending",
    }
    df["kyc_status"] = df["kyc_status"].str.lower().map(kyc_map).fillna(df["kyc_status"])
    unexpected_kyc = set(df["kyc_status"].dropna().unique()) - {"Verified", "Pending"}
    if unexpected_kyc:
        logger.warning("Unexpected kyc_status values found: %s", unexpected_kyc)

    # Standardize city_tier
    df["city_tier"] = df["city_tier"].str.upper()

    # Validate amount_inr > 0 and valid dates
    invalid_mask = df["amount_inr"].isna() | (df["amount_inr"] <= 0) | df["transaction_date"].isna()
    invalid_count = int(invalid_mask.sum())
    if invalid_count > 0:
        logger.warning("Dropping %d transaction row(s) with invalid amount or date.", invalid_count)
        df = df[~invalid_mask]
    df["amount_inr"] = df["amount_inr"].astype("int64")

    # Sort deterministically and ensure a unique tx_id exists
    df = df.sort_values(
        ["transaction_date", "investor_id", "amfi_code", "transaction_type", "amount_inr"]
    ).reset_index(drop=True)

    if "tx_id" not in df.columns or df["tx_id"].isna().any() or df["tx_id"].duplicated().any():
        df.insert(0, "tx_id", [f"TX{i:06d}" for i in range(1, len(df) + 1)])
        logger.info("Generated %d unique tx_id keys (TX000001..TX%06d).", len(df), len(df))

    return df


def clean_portfolio_holdings(path: Path) -> pd.DataFrame:
    df = standardize_strings(pd.read_csv(path, encoding="utf-8"))
    df["amfi_code"] = pd.to_numeric(df["amfi_code"], errors="raise").astype("int64")
    df["stock_symbol"] = df["stock_symbol"].str.upper()
    df["portfolio_date"] = format_iso_date(df["portfolio_date"])
    for col in ["weight_pct", "market_value_cr", "current_price_inr"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").round(2)
    df = (
        df.drop_duplicates(subset=["amfi_code", "stock_symbol", "portfolio_date"], keep="last")
        .sort_values(["amfi_code", "weight_pct"], ascending=[True, False])
        .reset_index(drop=True)
    )
    return df


def clean_benchmark_indices(path: Path) -> pd.DataFrame:
    df = standardize_strings(pd.read_csv(path, encoding="utf-8"))
    df["date"] = format_iso_date(df["date"])
    df["index_name"] = df["index_name"].str.upper()
    df["close_value"] = pd.to_numeric(df["close_value"], errors="coerce").round(2)
    df = df[df["close_value"] > 0]
    df = (
        df.drop_duplicates(subset=["date", "index_name"], keep="last")
        .sort_values(["index_name", "date"])
        .reset_index(drop=True)
    )
    return df


def build_dim_date(
    nav_df: pd.DataFrame,
    other_date_series: List[pd.Series],
) -> pd.DataFrame:
    """Build a continuous calendar dim_date table covering NAV and all fact dates.

    Using a continuous calendar range guarantees valid foreign-key lookups even
    for weekend transactions and weekend quarter-end AUM reporting dates.
    """
    all_dates = pd.concat([nav_df["date"], *other_date_series], ignore_index=True)
    parsed = pd.to_datetime(all_dates, errors="coerce").dropna()
    date_range = pd.date_range(start=parsed.min(), end=parsed.max(), freq="D")

    dim_date = pd.DataFrame(
        {
            "date_id": date_range.strftime("%Y%m%d").astype("int64"),
            "date": date_range.strftime("%Y-%m-%d"),
            "year": date_range.year.astype("int64"),
            "month": date_range.month.astype("int64"),
            "quarter": date_range.quarter.astype("int64"),
            "is_weekday": (date_range.day_of_week < 5).astype("int64"),
        }
    )
    return dim_date


def load_into_sqlite(
    schema_path: Path,
    db_path: Path,
    table_dfs: List[Tuple[str, pd.DataFrame]],
) -> None:
    """Create schema from sql/schema.sql and load all tables via SQLAlchemy."""
    if not schema_path.exists():
        raise FileNotFoundError(f"Schema SQL file not found: {schema_path}")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    # Build SQLite URL relative to PROJECT_ROOT ('sqlite:///db/bluestock_mf.db')
    rel_db_posix = db_path.relative_to(PROJECT_ROOT).as_posix()
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", future=True)
    logger.info("Connecting via SQLAlchemy (project path: sqlite:///%s)", rel_db_posix)

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys = ON;")
        cursor.close()

    # Execute schema DDL script cleanly using the underlying DBAPI executescript
    schema_sql = schema_path.read_text(encoding="utf-8")
    raw_conn = engine.raw_connection()
    try:
        raw_conn.executescript(schema_sql)
        raw_conn.commit()
    finally:
        raw_conn.close()
    logger.info("Executed schema DDL from %s", schema_path.name)

    # Load tables in parent -> child order to satisfy foreign keys
    with engine.begin() as conn:
        for table_name, df in table_dfs:
            # Ensure NaN values are written cleanly as SQL NULL
            clean_df = df.replace({np.nan: None})
            clean_df.to_sql(
                name=table_name,
                con=conn,
                if_exists="append",
                index=False,
                chunksize=5000,
            )
            logger.info("Loaded %-24s -> %7,d rows", table_name, len(clean_df))

    # Final verification query across every loaded table
    print("\n" + "=" * 68)
    print("SQLITE DATABASE ROW-COUNT VERIFICATION")
    print("=" * 68)
    print(f"{'Table Name':<26} {'Expected':>12} {'SQLite Rows':>12} {'Status':>10}")
    print("-" * 68)

    all_match = True
    with engine.connect() as conn:
        for table_name, df in table_dfs:
            actual = conn.execute(text(f"SELECT COUNT(*) FROM {table_name}")).scalar_one()
            expected = len(df)
            status = "OK" if actual == expected else "MISMATCH"
            if actual != expected:
                all_match = False
            print(f"{table_name:<26} {expected:>12,} {actual:>12,} {status:>10}")

    print("=" * 68)
    if not all_match:
        raise RuntimeError("Row count mismatch detected between DataFrames and SQLite tables!")

    engine.dispose()


def main() -> int:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    logger.info("Starting Day 2 data cleaning pipeline...")
    fund_master_df = clean_fund_master(RAW_DIR / "01_fund_master.csv")
    nav_df = clean_nav_history(RAW_DIR / "02_nav_history.csv")
    aum_df = clean_aum_by_fund_house(RAW_DIR / "03_aum_by_fund_house.csv")
    sip_df = clean_monthly_sip_inflows(RAW_DIR / "04_monthly_sip_inflows.csv")
    category_inflows_df = clean_category_inflows(RAW_DIR / "05_category_inflows.csv")
    folios_df = clean_industry_folio_count(RAW_DIR / "06_industry_folio_count.csv")
    performance_df = clean_scheme_performance(RAW_DIR / "07_scheme_performance.csv")
    transactions_df = clean_investor_transactions(RAW_DIR / "08_investor_transactions.csv")
    portfolio_df = clean_portfolio_holdings(RAW_DIR / "09_portfolio_holdings.csv")
    benchmarks_df = clean_benchmark_indices(RAW_DIR / "10_benchmark_indices.csv")

    dim_date_df = build_dim_date(
        nav_df,
        [
            aum_df["date"],
            transactions_df["transaction_date"],
            portfolio_df["portfolio_date"],
            benchmarks_df["date"],
        ],
    )

    # Save all cleaned CSVs into data/processed/
    processed_outputs: Dict[str, pd.DataFrame] = {
        "clean_fund_master.csv": fund_master_df,
        "dim_date.csv": dim_date_df,
        "clean_nav.csv": nav_df,
        "clean_aum_by_fund_house.csv": aum_df,
        "clean_monthly_sip_inflows.csv": sip_df,
        "clean_category_inflows.csv": category_inflows_df,
        "clean_industry_folio_count.csv": folios_df,
        "clean_performance.csv": performance_df,
        "clean_transactions.csv": transactions_df,
        "clean_portfolio_holdings.csv": portfolio_df,
        "clean_benchmark_indices.csv": benchmarks_df,
    }
    for filename, df in processed_outputs.items():
        out_path = PROCESSED_DIR / filename
        df.to_csv(out_path, index=False, encoding="utf-8")
        logger.info("Saved %-34s (%7,d rows x %2d cols)", filename, df.shape[0], df.shape[1])

    # Load SQLite star schema in FK-safe order (dimensions first, then facts)
    table_load_order: List[Tuple[str, pd.DataFrame]] = [
        ("dim_fund", fund_master_df),
        ("dim_date", dim_date_df),
        ("fact_nav", nav_df),
        ("fact_transactions", transactions_df),
        ("fact_performance", performance_df),
        ("fact_portfolio", portfolio_df),
        ("fact_aum", aum_df),
        ("fact_sip_industry", sip_df),
        ("fact_category_inflows", category_inflows_df),
        ("fact_industry_folios", folios_df),
        ("fact_benchmarks", benchmarks_df),
    ]
    load_into_sqlite(SCHEMA_PATH, DB_PATH, table_load_order)

    logger.info("Day 2 pipeline complete! Database ready at %s", DB_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
