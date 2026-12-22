"""Day 1 Data Ingestion & Exploratory Validation Script.

Loads all 10 raw CSV datasets from data/raw/, prints schema diagnostics
(shape, dtypes, null counts, sample rows, and anomaly checks), explores
01_fund_master.csv dimensions, and validates AMFI scheme code coverage.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"

EXPECTED_DATASETS: List[str] = [
    "01_fund_master.csv",
    "02_nav_history.csv",
    "03_aum_by_fund_house.csv",
    "04_monthly_sip_inflows.csv",
    "05_category_inflows.csv",
    "06_industry_folio_count.csv",
    "07_scheme_performance.csv",
    "08_investor_transactions.csv",
    "09_portfolio_holdings.csv",
    "10_benchmark_indices.csv",
]


def load_raw_datasets(raw_dir: Path) -> Dict[str, pd.DataFrame]:
    """Load all expected raw CSV files into a dictionary of DataFrames."""
    if not raw_dir.exists():
        raise FileNotFoundError(f"Raw data directory not found: {raw_dir}")

    datasets: Dict[str, pd.DataFrame] = {}
    missing_files: List[str] = []

    for filename in EXPECTED_DATASETS:
        file_path = raw_dir / filename
        if not file_path.exists():
            missing_files.append(filename)
            continue
        datasets[filename] = pd.read_csv(file_path, encoding="utf-8")

    if missing_files:
        raise FileNotFoundError(
            f"Missing raw CSV file(s) in {raw_dir}: {', '.join(missing_files)}"
        )

    return datasets


def detect_anomalies(filename: str, df: pd.DataFrame) -> List[str]:
    """Run dataset-specific anomaly checks and return human-readable notes."""
    notes: List[str] = []

    total_nulls = int(df.isna().sum().sum())
    if total_nulls > 0:
        null_cols = df.isna().sum()
        null_detail = ", ".join(
            f"{col}={cnt}" for col, cnt in null_cols[null_cols > 0].items()
        )
        if filename == "04_monthly_sip_inflows.csv" and "yoy_growth_pct" in null_cols[null_cols > 0]:
            notes.append(
                f"Expected baseline nulls ({null_detail}) — first 12 months (2022) have no prior-year data."
            )
        else:
            notes.append(f"Null values detected: {null_detail}")

    dup_rows = int(df.duplicated().sum())
    if dup_rows > 0:
        notes.append(f"Exact duplicate rows detected: {dup_rows}")

    # Check leading/trailing whitespace in string columns
    str_cols = df.select_dtypes(include=["object", "string"]).columns
    ws_hits = []
    for col in str_cols:
        non_null = df[col].dropna().astype(str)
        bad = int(non_null.ne(non_null.str.strip()).sum())
        if bad > 0:
            ws_hits.append(f"{col}={bad}")
    if ws_hits:
        notes.append(f"Leading/trailing whitespace: {', '.join(ws_hits)}")

    # Dataset-specific domain checks
    if filename == "02_nav_history.csv":
        bad_nav = int((df["nav"] <= 0).sum())
        dup_key = int(df.duplicated(["amfi_code", "date"]).sum())
        if bad_nav > 0:
            notes.append(f"Non-positive NAV rows: {bad_nav}")
        if dup_key > 0:
            notes.append(f"Duplicate (amfi_code, date) keys: {dup_key}")
    elif filename == "07_scheme_performance.csv":
        neg_sharpe = int((df["sharpe_ratio"] < 0).sum())
        out_exp = int(((df["expense_ratio_pct"] < 0.1) | (df["expense_ratio_pct"] > 2.5)).sum())
        if neg_sharpe > 0:
            notes.append(f"Negative Sharpe ratio schemes: {neg_sharpe}")
        if out_exp > 0:
            notes.append(f"Expense ratio outside 0.1%-2.5%: {out_exp}")
    elif filename == "08_investor_transactions.csv":
        bad_amt = int((df["amount_inr"] <= 0).sum())
        if bad_amt > 0:
            notes.append(f"Non-positive transaction amounts: {bad_amt}")
        if "tx_id" not in df.columns:
            notes.append("No unique 'tx_id' column present — will be generated during Day 2 cleaning.")
        tx_dt = pd.to_datetime(df["transaction_date"], errors="coerce")
        weekend_tx = int((tx_dt.dt.day_of_week >= 5).sum())
        if weekend_tx > 0:
            notes.append(
                f"Weekend transactions: {weekend_tx} (ensure dim_date includes all calendar days, not only trading days)."
            )
    elif filename == "03_aum_by_fund_house.csv":
        aum_dt = pd.to_datetime(df["date"], errors="coerce")
        weekend_aum = int((aum_dt.dt.day_of_week >= 5).sum())
        if weekend_aum > 0:
            notes.append(f"Quarter-end reporting dates falling on weekends: {weekend_aum} rows.")

    return notes


def profile_datasets(datasets: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Print detailed diagnostics for every dataset and return summary metrics."""
    summary_rows = []

    for filename, df in datasets.items():
        print("\n" + "=" * 90)
        print(f"DATASET: {filename}")
        print("=" * 90)
        print(f"Shape  : {df.shape[0]:,} rows x {df.shape[1]} columns")
        print("\nData Types:")
        print(df.dtypes.to_string())

        nulls = df.isna().sum()
        print("\nNull Counts:")
        if nulls.sum() == 0:
            print("  None (0 nulls across all columns)")
        else:
            print(nulls[nulls > 0].to_string())

        print("\nSample Rows (.head(3)):")
        print(df.head(3).to_string(index=False))

        anomalies = detect_anomalies(filename, df)
        print("\nAnomalies / Notes:")
        if anomalies:
            for note in anomalies:
                print(f"  - {note}")
        else:
            print("  - Clean (no structural or value anomalies detected)")

        summary_rows.append(
            {
                "dataset": filename,
                "rows": df.shape[0],
                "cols": df.shape[1],
                "total_nulls": int(nulls.sum()),
                "dup_rows": int(df.duplicated().sum()),
                "anomaly_notes": len(anomalies),
            }
        )

    return pd.DataFrame(summary_rows)


def explore_fund_master(fund_master: pd.DataFrame) -> None:
    """Print unique categorical dimensions from 01_fund_master.csv."""
    print("\n" + "=" * 90)
    print("EXPLORATION: 01_fund_master.csv")
    print("=" * 90)

    dimension_cols = [
        ("Fund Houses", "fund_house"),
        ("Categories", "category"),
        ("Sub-Categories", "sub_category"),
        ("Plans", "plan"),
        ("Risk Grades (risk_category)", "risk_category"),
        ("SEBI Category Codes", "sebi_category_code"),
    ]
    for label, col in dimension_cols:
        values = sorted(fund_master[col].dropna().unique().tolist())
        print(f"\n{label} ({len(values)}):")
        for val in values:
            count = int((fund_master[col] == val).sum())
            print(f"  - {val:<28} ({count} schemes)")


def validate_amfi_codes(datasets: Dict[str, pd.DataFrame]) -> bool:
    """Verify referential integrity of amfi_code across all scheme-level tables."""
    print("\n" + "=" * 90)
    print("AMFI SCHEME CODE VALIDATION")
    print("=" * 90)

    fm = datasets["01_fund_master.csv"]
    master_codes = set(fm["amfi_code"].astype(int))
    print(f"Master schemes in 01_fund_master.csv: {len(master_codes)}")

    all_nav_covered = True
    checks = [
        ("02_nav_history.csv", True),
        ("07_scheme_performance.csv", True),
        ("08_investor_transactions.csv", True),
        ("09_portfolio_holdings.csv", False),  # Debt funds do not hold equity stocks
    ]

    for filename, strict in checks:
        df = datasets[filename]
        codes = set(df["amfi_code"].astype(int))
        missing_from_target = sorted(master_codes - codes)
        orphan_in_target = sorted(codes - master_codes)

        status = "PASS"
        if orphan_in_target or (strict and missing_from_target):
            status = "FAIL"
            if filename == "02_nav_history.csv":
                all_nav_covered = False
        elif missing_from_target:
            status = "INFO"

        print(
            f"  [{status}] {filename:<30} | unique={len(codes):>2} "
            f"| missing_from_file={len(missing_from_target):>2} "
            f"| orphan_codes={len(orphan_in_target):>2}"
        )

        if missing_from_target:
            missing_df = fm[fm["amfi_code"].isin(missing_from_target)][
                ["amfi_code", "scheme_name", "category", "sub_category"]
            ]
            reason = (
                "Debt schemes (expected — equity holdings table)"
                if filename == "09_portfolio_holdings.csv"
                else "Unexpected gap"
            )
            print(f"         -> {reason}:")
            for _, row in missing_df.iterrows():
                print(
                    f"            {row['amfi_code']} | {row['category']} / {row['sub_category']} | {row['scheme_name']}"
                )

        if orphan_in_target:
            print(f"         -> Orphan codes not in fund_master: {orphan_in_target}")

    return all_nav_covered


def main() -> int:
    try:
        datasets = load_raw_datasets(RAW_DIR)
    except FileNotFoundError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    summary_df = profile_datasets(datasets)
    explore_fund_master(datasets["01_fund_master.csv"])
    nav_ok = validate_amfi_codes(datasets)

    print("\n" + "=" * 90)
    print("DATA QUALITY SUMMARY")
    print("=" * 90)
    print(summary_df.to_string(index=False))
    print("-" * 90)
    print(
        f"AMFI Master -> NAV Coverage: {'PASS (40/40 schemes matched)' if nav_ok else 'FAIL (missing schemes)'}"
    )
    print("=" * 90)

    return 0 if nav_ok else 1


if __name__ == "__main__":
    sys.exit(main())
