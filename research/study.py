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
    main = focus["all"]
    compared = [focus[k] for k in PERIODS[-2:]]
    meets = [r["indexed_cents"] >= QUOTE * 100 for r in compared]
    robust = all(meets) and main["flat_cents"] >= QUOTE * 100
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
        "grid": grid, "focus": focus, "robust": robust, "decision": decision,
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
