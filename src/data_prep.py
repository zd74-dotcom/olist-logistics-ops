"""Order-grain data preparation, handoff timing, SLA flags, and anomaly audit."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Tuple

import numpy as np
import pandas as pd

IBGE_REGION_MAP: Dict[str, str] = {
    # Southeast
    "SP": "Southeast",
    "RJ": "Southeast",
    "MG": "Southeast",
    "ES": "Southeast",
    # South
    "PR": "South",
    "SC": "South",
    "RS": "South",
    # Northeast
    "BA": "Northeast",
    "PE": "Northeast",
    "CE": "Northeast",
    "MA": "Northeast",
    "PB": "Northeast",
    "RN": "Northeast",
    "AL": "Northeast",
    "PI": "Northeast",
    "SE": "Northeast",
    # Central-West
    "DF": "Central-West",
    "GO": "Central-West",
    "MT": "Central-West",
    "MS": "Central-West",
    # North
    "PA": "North",
    "AM": "North",
    "RO": "North",
    "TO": "North",
    "AC": "North",
    "AP": "North",
    "RR": "North",
}

STATE_NAME_MAP: Dict[str, str] = {
    "SP": "Sao Paulo",
    "RJ": "Rio de Janeiro",
    "MG": "Minas Gerais",
    "ES": "Espirito Santo",
    "PR": "Parana",
    "SC": "Santa Catarina",
    "RS": "Rio Grande do Sul",
    "BA": "Bahia",
    "PE": "Pernambuco",
    "CE": "Ceara",
    "MA": "Maranhao",
    "PB": "Paraiba",
    "RN": "Rio Grande do Norte",
    "AL": "Alagoas",
    "PI": "Piaui",
    "SE": "Sergipe",
    "DF": "Distrito Federal",
    "GO": "Goias",
    "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul",
    "PA": "Para",
    "AM": "Amazonas",
    "RO": "Rondonia",
    "TO": "Tocantins",
    "AC": "Acre",
    "AP": "Amapa",
    "RR": "Roraima",
}

MANUAL_CATEGORY_FIXES: Dict[str, str] = {
    "pc_gamer": "PC Gamer",
    "portateis_cozinha_e_preparadores_de_alimentos": "Portable Kitchen Appliances",
}


def _clean_category_name(raw_name: object) -> str:
    if pd.isna(raw_name) or str(raw_name).strip() == "":
        return "Uncategorized"
    s = str(raw_name).strip()
    if s in MANUAL_CATEGORY_FIXES:
        return MANUAL_CATEGORY_FIXES[s]
    return s.replace("_", " ").title()


def build_orders_dataset(raw_dir: Path, output_csv: Path | None = None) -> Tuple[pd.DataFrame, Dict]:
    """Load raw Olist CSVs, join strictly at order_id grain, compute timings & audit."""
    orders = pd.read_csv(raw_dir / "olist_orders_dataset.csv")
    items = pd.read_csv(raw_dir / "olist_order_items_dataset.csv")
    payments = pd.read_csv(raw_dir / "olist_order_payments_dataset.csv")
    reviews = pd.read_csv(raw_dir / "olist_order_reviews_dataset.csv")
    customers = pd.read_csv(raw_dir / "olist_customers_dataset.csv")
    sellers = pd.read_csv(raw_dir / "olist_sellers_dataset.csv")
    products = pd.read_csv(raw_dir / "olist_products_dataset.csv")
    translations = pd.read_csv(raw_dir / "product_category_name_translation.csv")

    raw_order_count = len(orders)

    # Parse timestamps (pandas 1.4.4 compatible)
    order_ts_cols = [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ]
    for col in order_ts_cols:
        orders[col] = pd.to_datetime(orders[col], errors="coerce")

    items["shipping_limit_date"] = pd.to_datetime(items["shipping_limit_date"], errors="coerce")
    reviews["review_creation_date"] = pd.to_datetime(reviews["review_creation_date"], errors="coerce")

    # ------------------------------------------------------------------
    # Aggregate Items to strict order_id grain
    # ------------------------------------------------------------------
    item_agg = (
        items.groupby("order_id", as_index=False)
        .agg(
            item_count=("order_item_id", "count"),
            total_price=("price", "sum"),
            total_freight=("freight_value", "sum"),
            shipping_limit_date=("shipping_limit_date", "max"),
            min_shipping_limit_date=("shipping_limit_date", "min"),
            seller_nunique=("seller_id", "nunique"),
        )
    )
    item_agg["multi_seller"] = item_agg["seller_nunique"] > 1

    # Primary item: highest price, tie-break lowest order_item_id
    items_sorted = items.sort_values(
        by=["order_id", "price", "order_item_id"],
        ascending=[True, False, True],
    )
    primary_item = items_sorted.drop_duplicates(subset=["order_id"], keep="first")[
        ["order_id", "seller_id", "product_id"]
    ].rename(columns={"seller_id": "primary_seller_id", "product_id": "primary_product_id"})

    item_agg = item_agg.merge(primary_item, on="order_id", how="left")

    # Product category translation
    products_cat = products[["product_id", "product_category_name", "product_weight_g"]].merge(
        translations, on="product_category_name", how="left"
    )
    products_cat["product_category_raw"] = products_cat["product_category_name_english"].fillna(
        products_cat["product_category_name"]
    )
    products_cat["product_category"] = products_cat["product_category_raw"].apply(_clean_category_name)
    products_cat = products_cat[["product_id", "product_category", "product_weight_g"]].drop_duplicates(
        subset=["product_id"]
    )

    item_agg = item_agg.merge(
        products_cat,
        left_on="primary_product_id",
        right_on="product_id",
        how="left",
    ).drop(columns=["product_id"])
    item_agg["product_category"] = item_agg["product_category"].fillna("Uncategorized")

    # Seller geography
    sellers_clean = sellers[["seller_id", "seller_city", "seller_state"]].drop_duplicates(subset=["seller_id"])
    item_agg = item_agg.merge(
        sellers_clean,
        left_on="primary_seller_id",
        right_on="seller_id",
        how="left",
    ).drop(columns=["seller_id"])

    # ------------------------------------------------------------------
    # Aggregate Payments to strict order_id grain
    # ------------------------------------------------------------------
    pay_agg = (
        payments.groupby("order_id", as_index=False)
        .agg(
            total_payment_value=("payment_value", "sum"),
            max_installments=("payment_installments", "max"),
            payment_count=("payment_sequential", "count"),
        )
    )
    pay_sorted = payments.sort_values(
        by=["order_id", "payment_value", "payment_sequential"],
        ascending=[True, False, True],
    )
    primary_pay = pay_sorted.drop_duplicates(subset=["order_id"], keep="first")[
        ["order_id", "payment_type"]
    ].rename(columns={"payment_type": "primary_payment_type"})
    pay_agg = pay_agg.merge(primary_pay, on="order_id", how="left")

    # ------------------------------------------------------------------
    # Deduplicate Reviews to strict order_id grain (latest creation date)
    # ------------------------------------------------------------------
    rev_sorted = reviews.sort_values(
        by=["order_id", "review_creation_date", "review_id"],
        ascending=[True, False, True],
    )
    rev_agg = rev_sorted.drop_duplicates(subset=["order_id"], keep="first")[
        ["order_id", "review_score", "review_creation_date"]
    ].copy()
    rev_agg["is_one_star"] = rev_agg["review_score"] == 1

    # ------------------------------------------------------------------
    # Customer geography
    # ------------------------------------------------------------------
    cust_clean = customers[["customer_id", "customer_unique_id", "customer_city", "customer_state"]].drop_duplicates(
        subset=["customer_id"]
    )

    # ------------------------------------------------------------------
    # Merge all to strict order_id grain
    # ------------------------------------------------------------------
    df = (
        orders.merge(cust_clean, on="customer_id", how="left")
        .merge(item_agg, on="order_id", how="left")
        .merge(pay_agg, on="order_id", how="left")
        .merge(rev_agg, on="order_id", how="left")
    )

    assert len(df) == raw_order_count, f"Join fan-out detected: {len(df)} != {raw_order_count}"
    assert df["order_id"].nunique() == raw_order_count, "Duplicate order_ids detected after merge."

    # Fill categorical defaults
    df["primary_payment_type"] = df["primary_payment_type"].fillna("unknown")
    df["product_category"] = df["product_category"].fillna("Uncategorized")
    df["customer_region"] = df["customer_state"].map(IBGE_REGION_MAP).fillna("Unknown")
    df["seller_region"] = df["seller_state"].map(IBGE_REGION_MAP).fillna("Unknown")
    df["customer_state_name"] = df["customer_state"].map(STATE_NAME_MAP).fillna("Unknown")
    df["seller_state_name"] = df["seller_state"].map(STATE_NAME_MAP).fillna("Unknown")

    has_both_states = df["seller_state"].notna() & df["customer_state"].notna()
    df["corridor"] = np.where(
        has_both_states,
        df["seller_state"].astype(str) + " -> " + df["customer_state"].astype(str),
        "Unknown",
    )
    df["region_corridor"] = np.where(
        has_both_states,
        df["seller_region"].astype(str) + " -> " + df["customer_region"].astype(str),
        "Unknown",
    )
    df["is_interstate"] = np.where(has_both_states, df["seller_state"] != df["customer_state"], np.nan)

    # ------------------------------------------------------------------
    # Exact 3-handoff durations (days and hours) and SLA variances
    # ------------------------------------------------------------------
    sec_per_day = 86400.0
    df["h1_payment_days"] = (df["order_approved_at"] - df["order_purchase_timestamp"]).dt.total_seconds() / sec_per_day
    df["h2_seller_days"] = (df["order_delivered_carrier_date"] - df["order_approved_at"]).dt.total_seconds() / sec_per_day
    df["h3_carrier_days"] = (
        df["order_delivered_customer_date"] - df["order_delivered_carrier_date"]
    ).dt.total_seconds() / sec_per_day
    df["total_cycle_days"] = (
        df["order_delivered_customer_date"] - df["order_purchase_timestamp"]
    ).dt.total_seconds() / sec_per_day
    df["promised_lead_days"] = (
        df["order_estimated_delivery_date"] - df["order_purchase_timestamp"]
    ).dt.total_seconds() / sec_per_day

    df["h1_payment_hours"] = df["h1_payment_days"] * 24.0
    df["h2_seller_hours"] = df["h2_seller_days"] * 24.0
    df["h3_carrier_hours"] = df["h3_carrier_days"] * 24.0

    # SLA variances
    df["seller_delay_vs_limit_days"] = (
        df["order_delivered_carrier_date"] - df["shipping_limit_date"]
    ).dt.total_seconds() / sec_per_day
    df["is_seller_late"] = np.where(
        df["seller_delay_vs_limit_days"].notna(),
        df["seller_delay_vs_limit_days"] > 0,
        np.nan,
    )

    df["delivery_delay_vs_est_days"] = (
        df["order_delivered_customer_date"] - df["order_estimated_delivery_date"]
    ).dt.total_seconds() / sec_per_day
    df["is_delivery_late"] = np.where(
        df["delivery_delay_vs_est_days"].notna(),
        df["delivery_delay_vs_est_days"] > 0,
        np.nan,
    )

    # For a date-only promise, next midnight is the first late instant.
    promised = df["order_estimated_delivery_date"]
    actual = df["order_delivered_customer_date"]
    df["is_calendar_late"] = np.where(
        promised.notna() & actual.notna(), actual.dt.normalize() > promised.dt.normalize(), np.nan
    )

    # Order status helpers
    df["is_delivered"] = df["order_status"] == "delivered"
    df["is_canceled_or_unavailable"] = df["order_status"].isin(["canceled", "unavailable"])

    # Clean cycle cohort flag
    has_all_4_ts = (
        df["order_purchase_timestamp"].notna()
        & df["order_approved_at"].notna()
        & df["order_delivered_carrier_date"].notna()
        & df["order_delivered_customer_date"].notna()
    )
    non_negative_handoffs = (
        (df["h1_payment_days"] >= 0)
        & (df["h2_seller_days"] >= 0)
        & (df["h3_carrier_days"] >= 0)
    )
    df["is_clean_cycle"] = df["is_delivered"] & has_all_4_ts & non_negative_handoffs

    # Monday-anchored week start for purchase/ship/deliver
    df["purchase_week"] = (
        df["order_purchase_timestamp"].dt.normalize()
        - pd.to_timedelta(df["order_purchase_timestamp"].dt.weekday, unit="D")
    )

    # ------------------------------------------------------------------
    # Data Quality & Timestamp Anomaly Audit
    # ------------------------------------------------------------------
    delivered_df = df[df["is_delivered"]]
    status_counts = {str(k): int(v) for k, v in df["order_status"].value_counts().items()}

    missing_approved_deliv = int(delivered_df["order_approved_at"].isna().sum())
    missing_carrier_deliv = int(delivered_df["order_delivered_carrier_date"].isna().sum())
    missing_customer_deliv = int(delivered_df["order_delivered_customer_date"].isna().sum())
    missing_shipping_limit_deliv = int(delivered_df["shipping_limit_date"].isna().sum())

    deliv_with_all = delivered_df[
        delivered_df["order_approved_at"].notna()
        & delivered_df["order_delivered_carrier_date"].notna()
        & delivered_df["order_delivered_customer_date"].notna()
    ]
    neg_h1 = int((deliv_with_all["h1_payment_days"] < 0).sum())
    neg_h2 = int((deliv_with_all["h2_seller_days"] < 0).sum())
    neg_h3 = int((deliv_with_all["h3_carrier_days"] < 0).sum())
    excluded_total_deliv = int(len(delivered_df) - int(df["is_clean_cycle"].sum()))

    audit_meta: Dict = {
        "raw_tables": {
            "orders": int(len(orders)),
            "order_items": int(len(items)),
            "order_payments": int(len(payments)),
            "order_reviews": int(len(reviews)),
            "customers": int(len(customers)),
            "sellers": int(len(sellers)),
            "products": int(len(products)),
            "category_translations": int(len(translations)),
        },
        "total_orders": int(raw_order_count),
        "delivered_orders": int(len(delivered_df)),
        "clean_cycle_orders": int(df["is_clean_cycle"].sum()),
        "excluded_delivered_orders": excluded_total_deliv,
        "excluded_delivered_pct": round(excluded_total_deliv / max(len(delivered_df), 1), 6),
        "unique_customers": int(df["customer_unique_id"].nunique()),
        "unique_sellers": int(items["seller_id"].nunique()),
        "unique_products": int(items["product_id"].nunique()),
        "unique_categories": int(df["product_category"].nunique()),
        "multi_seller_orders": int(df["multi_seller"].eq(True).sum()),
        "duplicate_review_rows_removed": int(len(reviews) - rev_agg["order_id"].nunique()),
        "orders_with_review": int(df["review_score"].notna().sum()),
        "clean_orders_with_review": int(df[df["is_clean_cycle"]]["review_score"].notna().sum()),
        "date_range": {
            "min_purchase": df["order_purchase_timestamp"].min().strftime("%Y-%m-%d"),
            "max_purchase": df["order_purchase_timestamp"].max().strftime("%Y-%m-%d"),
            "min_delivered": delivered_df["order_delivered_customer_date"].min().strftime("%Y-%m-%d"),
            "max_delivered": delivered_df["order_delivered_customer_date"].max().strftime("%Y-%m-%d"),
        },
        "order_status_counts": status_counts,
        "delivered_anomalies": {
            "missing_approved_at": missing_approved_deliv,
            "missing_carrier_date": missing_carrier_deliv,
            "missing_customer_date": missing_customer_deliv,
            "missing_shipping_limit_date": missing_shipping_limit_deliv,
            "negative_h1_payment": neg_h1,
            "negative_h2_preapproval_ship": neg_h2,
            "negative_h3_carrier_before_handoff": neg_h3,
        },
    }

    if output_csv is not None:
        output_csv.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(output_csv, index=False)

    return df, audit_meta
