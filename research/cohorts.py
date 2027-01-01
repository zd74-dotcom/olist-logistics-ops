"""Rebuild the compact order-level sensitivity grid from the original Olist pipeline."""
import argparse
import json

from .archive import HERE, encode

DATA = HERE.parent / "data" / "processed"
OUTPUT = HERE / "cohorts.json"
PERIODS = ("all", "2016", "2017", "2018", "2017 Jan–Jul", "2018 Jan–Jul")


def build():
    import pandas as pd
    from src.route_analysis import PLANNING_TARGETS, RULES, _transit_case

    times = ["order_purchase_timestamp", "order_delivered_customer_date", "order_estimated_delivery_date"]
    fields = ["order_id", "corridor", "seller_nunique", "is_clean_cycle", "h3_carrier_days"]
    orders = pd.read_csv(DATA / "orders_enriched.csv", usecols=fields + times, parse_dates=times)
    lane = orders.loc[orders["corridor"].eq("SP -> RJ") & orders.seller_nunique.eq(1)
                      & orders.is_clean_cycle.eq(1)]
    if not lane.order_id.is_unique or lane.isna().any().any():
        raise ValueError("Expected distinct complete shipments")
    dates = lane.order_purchase_timestamp.dt
    samples = [lane, *(lane[dates.year.eq(year)] for year in (2016, 2017, 2018)),
               *(lane[dates.year.eq(year) & dates.month.le(7)] for year in (2017, 2018))]
    if sum(map(len, samples[1:4])) != len(lane):
        raise ValueError("Unexpected purchase years")
    out = {}
    for period, sample in zip(PERIODS, samples):
        if sample.empty:
            raise ValueError(f"Missing cohort {period}")
        cases = []
        for share in (30, 60):
            for days in PLANNING_TARGETS:
                row = _transit_case(sample, days, share / 100)
                cases.append({"share": share, "days": days,
                              **{rule: row[rule]["incremental_on_time"] for rule in RULES}})
        out[period] = {"orders": len(sample), "cases": cases}
    return out


def read():
    data = json.loads(OUTPUT.read_bytes())
    pilot = json.loads((DATA / "dashboard_data.json").read_bytes())["redesign"]["route"]["pilot"]
    original = [r for r in data["all"]["cases"] if r["share"] == 100 * pilot["time_fraction"]]
    if (data["all"]["orders"] != pilot["eligible"] or len(original) != len(pilot["cases"])
            or any(row["days"] != ref["target_days"]
                   or any(row[k] != ref[k]["incremental_on_time"] for k in ("calendar", "timestamp"))
                   for row, ref in zip(original, pilot["cases"]))):
        raise ValueError("Historical scenario differs from the dashboard. Rebuild the cohorts.")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    content = encode(build())
    if args.check:
        if content != OUTPUT.read_text(encoding="utf-8"):
            raise SystemExit("Order cohorts changed. Review the pipeline and rebuild.")
        read()
        print("Order cohorts and original pickup results match")
    else:
        OUTPUT.write_text(content, encoding="utf-8")
