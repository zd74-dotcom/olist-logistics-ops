"""Download and validate the real Olist Brazilian E-Commerce Public Dataset.

Primary source: Kaggle public API download endpoint.
Fallback sources: Public GitHub raw CSV mirrors.
Never synthesizes fake data.
"""

from __future__ import annotations

import argparse
import io
import os
import sys
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import requests

REQUIRED_FILES: Dict[str, List[str]] = {
    "olist_orders_dataset.csv": [
        "order_id",
        "customer_id",
        "order_status",
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ],
    "olist_order_items_dataset.csv": [
        "order_id",
        "order_item_id",
        "product_id",
        "seller_id",
        "shipping_limit_date",
        "price",
        "freight_value",
    ],
    "olist_order_payments_dataset.csv": [
        "order_id",
        "payment_sequential",
        "payment_type",
        "payment_installments",
        "payment_value",
    ],
    "olist_order_reviews_dataset.csv": [
        "review_id",
        "order_id",
        "review_score",
        "review_creation_date",
    ],
    "olist_customers_dataset.csv": [
        "customer_id",
        "customer_unique_id",
        "customer_city",
        "customer_state",
    ],
    "olist_sellers_dataset.csv": [
        "seller_id",
        "seller_city",
        "seller_state",
    ],
    "olist_products_dataset.csv": [
        "product_id",
        "product_category_name",
    ],
    "product_category_name_translation.csv": [
        "product_category_name",
        "product_category_name_english",
    ],
}

KAGGLE_URL = "https://www.kaggle.com/api/v1/datasets/download/olistbr/brazilian-ecommerce"

GITHUB_MIRRORS = [
    "https://raw.githubusercontent.com/olist/work-at-olist-data/master/datasets/{filename}",
    "https://raw.githubusercontent.com/Ganesh7699/Brazilian-E-Commerce-OList/main/{filename}",
    "https://raw.githubusercontent.com/Bini-fish/Olist-E-Commerce-Analytics-End-to-End-Pipeline/main/data/raw/{filename}",
    "https://raw.githubusercontent.com/Bini-fish/Olist-E-Commerce-Analytics-End-to-End-Pipeline/main/data/{filename}",
    "https://raw.githubusercontent.com/Bini-fish/Olist-E-Commerce-Analytics-End-to-End-Pipeline/main/{filename}",
    "https://raw.githubusercontent.com/AhmedAbdelbaky16/-Customer-Intelligence-Pipeline-Olist-Brazilian-E-Commerce/main/data/{filename}",
    "https://raw.githubusercontent.com/AhmedAbdelbaky16/-Customer-Intelligence-Pipeline-Olist-Brazilian-E-Commerce/main/{filename}",
    "https://raw.githubusercontent.com/anshulsc/Brazilian-Ecommerce-Dataset/master/{filename}",
    "https://raw.githubusercontent.com/kshitijk1/Olist-E-Commerce/main/{filename}",
]


def _validate_csv(path: Path, required_cols: List[str]) -> Tuple[bool, str]:
    if not path.exists() or path.stat().st_size == 0:
        return False, "missing or empty"
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
            header_line = fh.readline().strip()
        header_cols = [c.strip().strip('"') for c in header_line.split(",")]
        missing = [c for c in required_cols if c not in header_cols]
        if missing:
            return False, f"missing columns: {missing} (got {header_cols[:6]}...)"
        return True, "ok"
    except Exception as exc:
        return False, f"read error: {exc}"


def _count_rows_fast(path: Path) -> int:
    # Count CSV records accurately using csv module (handles multiline quoted review messages)
    import csv

    with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as fh:
        reader = csv.reader(fh)
        next(reader, None)  # skip header
        return sum(1 for _ in reader)


def _try_kaggle_download(raw_dir: Path, timeout: int = 120) -> bool:
    print(f"[download] Trying primary Kaggle endpoint: {KAGGLE_URL}")
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        resp = requests.get(KAGGLE_URL, headers=headers, stream=True, timeout=timeout, allow_redirects=True)
        content_type = resp.headers.get("Content-Type", "")
        print(f"[download] Kaggle response: HTTP {resp.status_code}, Content-Type={content_type}")
        if resp.status_code != 200:
            return False
        buf = io.BytesIO()
        for chunk in resp.iter_content(chunk_size=1024 * 256):
            if chunk:
                buf.write(chunk)
        buf.seek(0)
        if not zipfile.is_zipfile(buf):
            print("[download] Kaggle response was not a valid zip archive; falling back to mirrors.")
            return False
        with zipfile.ZipFile(buf) as zf:
            names = zf.namelist()
            extracted = 0
            for member in names:
                base = os.path.basename(member)
                if base in REQUIRED_FILES:
                    target = raw_dir / base
                    with zf.open(member) as src, open(target, "wb") as dst:
                        dst.write(src.read())
                    extracted += 1
                    print(f"[download] Extracted {base} from Kaggle zip")
        return extracted == len(REQUIRED_FILES)
    except Exception as exc:
        print(f"[download] Kaggle download failed: {exc}")
        return False


def _try_github_mirror(filename: str, required_cols: List[str], target: Path, timeout: int = 60) -> Optional[str]:
    headers = {"User-Agent": "Mozilla/5.0"}
    for template in GITHUB_MIRRORS:
        url = template.format(filename=filename)
        try:
            resp = requests.get(url, headers=headers, stream=True, timeout=timeout, allow_redirects=True)
            if resp.status_code != 200:
                continue
            tmp_path = target.with_suffix(".tmp")
            with open(tmp_path, "wb") as fh:
                for chunk in resp.iter_content(chunk_size=1024 * 256):
                    if chunk:
                        fh.write(chunk)
            ok, reason = _validate_csv(tmp_path, required_cols)
            if ok:
                tmp_path.replace(target)
                return url
            else:
                tmp_path.unlink(missing_ok=True)
                print(f"[download] Rejected {url}: {reason}")
        except Exception:
            tmp_path = target.with_suffix(".tmp")
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            continue
    return None


def download_all(raw_dir: Path, force: bool = False) -> Dict[str, int]:
    raw_dir.mkdir(parents=True, exist_ok=True)

    missing_files: List[str] = []
    for fname, cols in REQUIRED_FILES.items():
        fpath = raw_dir / fname
        if force or not _validate_csv(fpath, cols)[0]:
            missing_files.append(fname)

    if missing_files:
        print(f"[download] Need {len(missing_files)} files: {missing_files}")
        _try_kaggle_download(raw_dir)

        # Re-check and fetch any remaining from GitHub mirrors
        for fname, cols in REQUIRED_FILES.items():
            fpath = raw_dir / fname
            ok, _ = _validate_csv(fpath, cols)
            if not ok or force:
                if ok and force:
                    # Only re-fetch if force and kaggle didn't just update it; keep simple
                    continue
                print(f"[download] Searching GitHub mirrors for {fname}...")
                used_url = _try_github_mirror(fname, cols, fpath)
                if used_url:
                    print(f"[download] OK {fname} <- {used_url}")
                else:
                    print(f"[download] FAILED to locate valid mirror for {fname}")

    # Final integrity validation
    row_counts: Dict[str, int] = {}
    errors: List[str] = []
    for fname, cols in REQUIRED_FILES.items():
        fpath = raw_dir / fname
        ok, reason = _validate_csv(fpath, cols)
        if not ok:
            errors.append(f"{fname}: {reason}")
            continue
        rows = _count_rows_fast(fpath)
        row_counts[fname] = rows
        size_mb = fpath.stat().st_size / (1024 * 1024)
        print(f"[validate] {fname}: {rows:,} rows ({size_mb:.2f} MB)")

    if errors:
        raise RuntimeError("Missing or invalid Olist CSV files:\n  - " + "\n  - ".join(errors))

    orders_rows = row_counts.get("olist_orders_dataset.csv", 0)
    if orders_rows < 95000:
        raise RuntimeError(
            f"Integrity check failed: olist_orders_dataset.csv has {orders_rows:,} rows (expected >= 95,000)."
        )

    print(f"[validate] SUCCESS: All {len(REQUIRED_FILES)} real Olist CSV files verified.")
    return row_counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Download real Olist E-Commerce CSV datasets.")
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "raw",
        help="Destination directory for raw CSV files.",
    )
    parser.add_argument("--force", action="store_true", help="Re-download existing files.")
    args = parser.parse_args()
    try:
        download_all(args.raw_dir, force=args.force)
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
