# What should the São Paulo → Rio pickup pilot pay?

**Hold off on the illustrative R$5 fee. Test the benefit before contracting.** For 7,955 historical single-seller shipments, the modeled break-even fee is R$4.35 per shipment at a flat R$40 benefit or R$6.66 with an IPCA adjustment. The proposed R$5 fee is an example. No carrier has quoted it.

## The case for a small test

An additional on-time delivery is worth an assumed R$40 in one scenario. In the other, treat that amount as August 2018 purchasing power and carry it forward to 2026-11, yielding R$61.18. With no setup charge, the R$5 example needs an on-time improvement of **12.50 percentage points** at the flat value or **8.17 points** at the indexed value. Compare those hurdles with 10.89 modeled points in the central case.

The base case cuts 60% of each shipment’s excess over 5.5 carrier days, holds promises fixed and counts arrival on the promised calendar day as on time. Every eligible order incurs the fee, including orders already on time. The sample comprises clean, delivered, single-seller orders on this corridor.

| Purchase cohort | Orders | Additional on time | Gain (pp) | Flat limit | Indexed limit |
|---|---:|---:|---:|---:|---:|
| all | 7,955 | 866 | 10.89 | R$4.35 | R$6.66 |
| 2016 | 17 | 0 | 0.00 | R$0.00 | R$0.00 |
| 2017 | 3,951 | 372 | 9.42 | R$3.76 | R$5.76 |
| 2018 | 3,987 | 494 | 12.39 | R$4.95 | R$7.58 |
| 2017 Jan–Jul | 1,567 | 39 | 2.49 | R$0.99 | R$1.52 |
| 2018 Jan–Jul | 3,570 | 483 | 13.53 | R$5.41 | R$8.27 |

The last two rows use matching calendar months. August 2018 is incomplete. The rows overlap the annual totals and must stay separate. The small 2016 group is included only to reconcile the pooled sample. Differences in order mix, promised windows and disruptions can explain changes between years.

## Would a fixed fee work throughout the year?

Only **5 of 19 months** cleared the illustrative R$5 fee on the indexed basis. The qualifying purchase months were 2017-11, 2017-12, 2018-01, 2018-02, 2018-03. They accounted for 688 of 855 modeled gains on 2,892 of 7,521 eligible orders in the January 2017–July 2018 window. This check excludes the small 2016 cohort and incomplete August 2018. The pooled table above retains them.

I omitted every possible consecutive three-month block and recalculated the indexed ceiling on the remaining orders. It ranged from **R$4.72** (omitting 2018-01 through 2018-03) to **R$7.96**. 1 of the 17 estimates fell below R$5. The blocks overlap and provide a sensitivity check only.

Run the pickup trial across both peak and ordinary weeks. Evaluate each period with fixed eligibility rules before considering a year-round rate. This short series cannot distinguish recurring seasonality from a temporary disruption.

## What moves the ceiling?

| Excess removed | Target days | Promise rule | Additional on time | Flat limit | Indexed limit |
|---|---:|---|---:|---:|---:|
| 30% | 4.5 | calendar | 415 | R$2.08 | R$3.19 |
| 30% | 4.5 | timestamp | 432 | R$2.17 | R$3.32 |
| 30% | 5.5 | calendar | 382 | R$1.92 | R$2.93 |
| 30% | 5.5 | timestamp | 408 | R$2.05 | R$3.13 |
| 30% | 6.5 | calendar | 359 | R$1.80 | R$2.76 |
| 30% | 6.5 | timestamp | 378 | R$1.90 | R$2.90 |
| 60% | 4.5 | calendar | 892 | R$4.48 | R$6.86 |
| 60% | 4.5 | timestamp | 956 | R$4.80 | R$7.35 |
| 60% | 5.5 | calendar | 866 | R$4.35 | R$6.66 |
| 60% | 5.5 | timestamp | 917 | R$4.61 | R$7.05 |
| 60% | 6.5 | calendar | 830 | R$4.17 | R$6.38 |
| 60% | 6.5 | timestamp | 874 | R$4.39 | R$6.72 |

The timestamp check compares delivery with the exact promised instant. The calculator floors the maximum fee to a whole cent so rounding never authorizes an uneconomic price. At zero improvement, no positive fee can break even.

**Formula.** Maximum incremental fee per eligible shipment = (additional on-time deliveries × value per gain − fixed charges) ÷ eligible shipments. For a smaller trial, allocate setup cost over trial volume. As an example, R$500 over 500 shipments reduces the available fee by R$1 each. Negative headroom means setup costs alone exceed the modeled benefit.

## Pricing evidence

[IBGE IPCA](https://www.ibge.gov.br/explica/inflacao.php) [table 1737, variable 2266](https://sidra.ibge.gov.br/tabela/1737) moves from 5056.56 in August 2018 to 7734.33 in 2026-11, a cumulative 52.96% over 99 months. Multiplying monthly factors from September 2018 in [Banco Central do Brasil series 433](https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados?formato=json&dataInicial=01/01/2018) differs by -0.019 basis points. Both publications describe the same index. The comparison checks units, month alignment and extraction.

IPCA represents national consumer prices. Applying it to an assumed benefit is a sensitivity test. It cannot establish a carrier rate, customer retention, incremental margin or present-day route performance.

## What would change the decision?

**Procurement** should obtain a current all-in price and a finance-approved value per recovered delivery. The planning screen requires a quote to fit the pooled flat case, both matched-month indexed cases and every three-month omission on the indexed basis. **Operations** should then use the [paired pickup trial](../reports/pickup_trial.md) with unchanged checkout promises and auditable scans. Estimate the lower bound of incremental on-time improvement, multiply by the agreed value and compare with all-in cost per assigned shipment. If that margin is nonpositive or the guardrails fail, hold expansion. Historical simulations cannot establish a causal benefit.

## Evidence and version history

This snapshot is the baseline for the next review.

[Source snapshot](snapshots/00001-2027-01-01-8dc5a8cd496a.json) · [Calculated results](results.json) · [Interactive analysis](https://zd74-dotcom.github.io/olist-logistics-ops/dashboard/research.html) · [Refresh protocol](README.md)

Retrieved 2027-01-01 UTC. Snapshot 1 has 100 new keys, 0 revisions and 0 keys outside the current window. Each run analyzes the latest validated window once.
