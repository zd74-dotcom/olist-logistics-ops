"""Turn historical service improvements into conditional per-shipment quote limits."""
from decimal import Decimal, ROUND_FLOOR
from .cohorts import PERIODS, read
from .source import compound

VALUE = Decimal("40")  # Planning assumption for one extra delivery on time.
QUOTE = Decimal("5")   # Illustrative incremental freight fee, in BRL.


def ceiling_cents(gains, orders, value, fixed=0):
    """Round down so the largest usable whole-cent fee never exceeds modeled value."""
    if orders <= 0 or gains < 0 or gains > orders or value < 0 or fixed < 0:
        raise ValueError("Invalid order counts, value or fixed cost")
    net = Decimal(gains) * Decimal(value) - Decimal(fixed)
    return int((100 * net / orders).to_integral_value(rounding=ROUND_FLOOR))


def monthly_screen(inputs, case, rule, indexed):
    """Evaluate a fixed operating scenario in each month of a contiguous sample."""
    expected = [f"{y}-{m:02d}" for y in (2017, 2018) for m in range(1, 13 if y == 2017 else 8)]
    rows = []
    for month in expected:
        if month not in inputs:
            raise ValueError(f"Missing purchase month {month}")
        sample = inputs[month]
        [match] = [c for c in sample["cases"] if c["days"] == case["days"] and c["share"] == case["share"]]
        n, gains = sample["orders"], match[rule]
        rows.append(dict(month=month, orders=n, gains=gains,
                         flat_cents=ceiling_cents(gains, n, VALUE),
                         indexed_cents=ceiling_cents(gains, n, indexed)))
    return rows


def time_risk(months, indexed):
    """Remove every contiguous three-month block, using the same price basis."""
    passing = [r for r in months if r["indexed_cents"] >= QUOTE * 100]
    omitted = []
    for i in range(len(months) - 2):
        kept = months[:i] + months[i+3:]
        price = ceiling_cents(sum(r["gains"] for r in kept), sum(r["orders"] for r in kept), indexed)
        omitted.append(dict(start=months[i]["month"], end=months[i+2]["month"], cents=price))
    return dict(
        months=len(months), passing=len(passing),
        periods=[r["month"] for r in passing],
        passing_gains=sum(r["gains"] for r in passing),
        total_gains=sum(r["gains"] for r in months),
        total_orders=sum(r["orders"] for r in months),
        passing_orders=sum(r["orders"] for r in passing),
        low=min(omitted, key=lambda r: r["cents"]), high=max(omitted, key=lambda r: r["cents"]),
        below=sum(row["cents"] < QUOTE * 100 for row in omitted), blocks=len(omitted),
    )


def analyze(rows):
    inputs = read()
    ratio = Decimal(rows[-1]["index_hundredths"]) / rows[0]["index_hundredths"]
    indexed = VALUE * ratio
    basis = {"flat": VALUE, "indexed": indexed}
    grid = []
    for period in PERIODS:
        n = inputs[period]["orders"]
        for case in inputs[period]["cases"]:
            for rule in ("calendar", "timestamp"):
                gains = case[rule]
                grid.append(dict(
                    period=period, orders=n, days=case["days"], share=case["share"], rule=rule,
                    gains=gains, lift_pp=100 * gains / n,
                    **{f"{k}_cents": ceiling_cents(gains, n, value) for k, value in basis.items()},
                ))
    focus = {r["period"]: r for r in grid if r["days"] == 5.5 and r["rule"] == "calendar"
             and r["share"] == 60}
    for case in grid:
        if case["period"] == "all":
            case["monthly"] = monthly_screen(inputs["months"], case, case["rule"], indexed)
    main = focus["all"]
    risk = time_risk(main["monthly"], indexed)
    compared = [focus[k] for k in PERIODS[-2:]]
    meets = [r["indexed_cents"] >= QUOTE * 100 for r in compared]
    robust = all(meets) and main["flat_cents"] >= QUOTE * 100 and risk["below"] == 0
    decision = ("Request a controlled trial at this price." if robust
                else "Hold off on the illustrative R$5 fee. Test the benefit before contracting.")
    return {
        "base": rows[0]["key"], "month": rows[-1]["key"], "periods": len(rows) - 1,
        "base_index": rows[0]["index_hundredths"] / 100,
        "latest_index": rows[-1]["index_hundredths"] / 100,
        "factor": float(ratio), "cumulative_pct": float(100 * (ratio - 1)),
        "bcb_error_bp": float(10000 * (compound(rows) - ratio)),
        "flat": float(VALUE), "indexed": float(indexed), "quote": float(QUOTE),
        "required_pp": {k: float(QUOTE / v * 100) for k, v in basis.items()},
        "grid": grid, "focus": focus, "time_risk": risk, "robust": robust, "decision": decision,
        "headline": (f"For {main['orders']:,} historical single-seller shipments, the modeled "
                     f"break-even fee is R${main['flat_cents'] / 100:.2f} per shipment at a flat "
                     f"R$40 benefit or R${main['indexed_cents'] / 100:.2f} with an IPCA adjustment."),
    }


def change(before, after):
    """Hold historical recovery counts fixed to isolate the change in price levels."""
    old, new = analyze(before), analyze(after)
    prior, current = old["focus"]["all"], new["focus"]["all"]
    delta = current["indexed_cents"] - prior["indexed_cents"]
    return (f"At unchanged historical gains, the maximum indexed fee moved from "
            f"R${prior['indexed_cents']/100:.2f} to R${current['indexed_cents']/100:.2f} "
            f"({delta:+d} centavos per shipment). The flat limit remains "
            f"R${current['flat_cents']/100:.2f}. Prior recommendation — {old['decision']}")
