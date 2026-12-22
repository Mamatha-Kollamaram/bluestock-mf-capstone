"""Fetch live NAV history from MFAPI (https://api.mfapi.in/mf/{scheme_code}).

Saves one raw CSV per target scheme into data/raw/ with scheme metadata
and historical NAV records. Designed to be run from any working directory.
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd
import requests

# Project-relative paths (cross-platform, works cleanly on Windows)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"

API_BASE_URL = "https://api.mfapi.in/mf/{scheme_code}"
REQUEST_TIMEOUT_SEC = 15
MAX_RETRIES = 3
RETRY_BACKOFF_SEC = 2.0

# Target AMFI schemes requested for live NAV ingestion
TARGET_SCHEMES: Dict[int, str] = {
    125497: "hdfc_top_100_direct",
    119551: "sbi_bluechip",
    120503: "icici_bluechip",
    118632: "nippon_large_cap",
    119092: "axis_bluechip",
    120841: "kotak_bluechip",
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def fetch_scheme_json(
    session: requests.Session,
    scheme_code: int,
    timeout: int = REQUEST_TIMEOUT_SEC,
    max_retries: int = MAX_RETRIES,
) -> dict:
    """Fetch JSON payload for a single AMFI scheme code with retries."""
    url = API_BASE_URL.format(scheme_code=scheme_code)
    last_error: Exception | None = None

    for attempt in range(1, max_retries + 1):
        try:
            response = session.get(url, timeout=timeout)
            response.raise_for_status()
            payload = response.json()

            if not isinstance(payload, dict):
                raise ValueError(f"Unexpected JSON root type: {type(payload).__name__}")
            if "meta" not in payload or "data" not in payload:
                raise KeyError("Response JSON missing required 'meta' or 'data' keys")
            if not payload["data"]:
                raise ValueError(f"API returned empty 'data' list for scheme {scheme_code}")

            return payload

        except (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
            requests.exceptions.HTTPError,
            requests.exceptions.RequestException,
            ValueError,
            KeyError,
        ) as exc:
            last_error = exc
            if attempt < max_retries:
                wait_sec = RETRY_BACKOFF_SEC * attempt
                logger.warning(
                    "Attempt %d/%d failed for %s (%s). Retrying in %.1fs...",
                    attempt,
                    max_retries,
                    scheme_code,
                    exc,
                    wait_sec,
                )
                time.sleep(wait_sec)
            else:
                logger.error(
                    "All %d attempts failed for scheme %s: %s",
                    max_retries,
                    scheme_code,
                    exc,
                )

    raise RuntimeError(f"Failed to fetch scheme {scheme_code}") from last_error


def parse_scheme_payload(scheme_code: int, payload: dict) -> pd.DataFrame:
    """Parse MFAPI JSON ('meta' + 'data') into a flat DataFrame."""
    meta = payload.get("meta", {}) or {}
    records = payload.get("data", []) or []

    df = pd.DataFrame(records)
    if df.empty or not {"date", "nav"}.issubset(df.columns):
        raise ValueError(f"Invalid 'data' structure for scheme {scheme_code}: {list(df.columns)}")

    # Parse DD-MM-YYYY dates from MFAPI into ISO YYYY-MM-DD strings
    df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y", errors="coerce").dt.strftime(
        "%Y-%m-%d"
    )
    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")

    # Attach scheme metadata
    df["amfi_code"] = int(meta.get("scheme_code", scheme_code))
    df["scheme_name"] = meta.get("scheme_name")
    df["fund_house"] = meta.get("fund_house")
    df["scheme_type"] = meta.get("scheme_type")
    df["scheme_category"] = meta.get("scheme_category")
    df["isin_growth"] = meta.get("isin_growth")
    df["isin_div_reinvestment"] = meta.get("isin_div_reinvestment")

    # Order columns cleanly and sort chronologically
    ordered_cols = [
        "amfi_code",
        "scheme_name",
        "fund_house",
        "scheme_type",
        "scheme_category",
        "isin_growth",
        "isin_div_reinvestment",
        "date",
        "nav",
    ]
    df = df[ordered_cols].sort_values("date").reset_index(drop=True)
    return df


def main() -> int:
    """Fetch all target schemes and persist each as a raw CSV in data/raw/."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    results: List[Tuple[int, str, str, int, str, str]] = []
    failures = 0

    with requests.Session() as session:
        session.headers.update(
            {
                "User-Agent": "Bluestock-MF-Capstone/1.0 (Data Engineering Pipeline)",
                "Accept": "application/json",
            }
        )

        for scheme_code, slug in TARGET_SCHEMES.items():
            output_path = RAW_DIR / f"live_nav_{scheme_code}_{slug}.csv"
            logger.info("Fetching scheme %s (%s)...", scheme_code, slug)
            try:
                payload = fetch_scheme_json(session, scheme_code)
                df = parse_scheme_payload(scheme_code, payload)
                df.to_csv(output_path, index=False, encoding="utf-8")

                min_date = df["date"].dropna().min()
                max_date = df["date"].dropna().max()
                latest_nav = df["nav"].dropna().iloc[-1] if df["nav"].notna().any() else None
                logger.info(
                    "Saved %d rows to %s (range: %s to %s, latest NAV: %s)",
                    len(df),
                    output_path.name,
                    min_date,
                    max_date,
                    latest_nav,
                )
                results.append(
                    (
                        scheme_code,
                        slug,
                        "OK",
                        len(df),
                        f"{min_date} to {max_date}",
                        f"{latest_nav:.4f}" if latest_nav is not None else "N/A",
                    )
                )
            except Exception as exc:  # noqa: BLE001
                failures += 1
                logger.error("Skipping scheme %s (%s): %s", scheme_code, slug, exc)
                results.append((scheme_code, slug, f"FAILED: {exc}", 0, "-", "-"))

    print("\n" + "=" * 95)
    print("LIVE NAV FETCH SUMMARY")
    print("=" * 95)
    print(f"{'AMFI Code':<12} {'Scheme':<22} {'Status':<10} {'Rows':>7}  {'Date Range':<25} {'Latest NAV':>10}")
    print("-" * 95)
    for code, slug, status, rows, date_range, latest in results:
        short_status = status if status == "OK" else "FAILED"
        print(f"{code:<12} {slug:<22} {short_status:<10} {rows:>7}  {date_range:<25} {latest:>10}")
    print("=" * 95)
    print(f"Completed: {len(TARGET_SCHEMES) - failures}/{len(TARGET_SCHEMES)} schemes fetched successfully.")

    return 1 if failures == len(TARGET_SCHEMES) else 0


if __name__ == "__main__":
    sys.exit(main())
