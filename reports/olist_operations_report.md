# Test a dedicated pickup on São Paulo → Rio de Janeiro

I traced **95,082 delivered orders** through payment, seller handoff and carrier transit. On São Paulo → Rio de Janeiro, **910 of 1,149** orders delivered after the promised day met the seller deadline (79.20%). The share was 79.29% under the stricter timestamp rule. I recommend a dedicated pickup trial with checkout promises held fixed.

![Route evidence and pilot economics](figures/dashboard.png)

## Is the signal robust to the customer promise?

The stored promise is midnight in 95,082 of 95,082 usable orders. Deliveries later on that day account for all 1,283 classification changes. The source does not specify whether customers were promised an exact time. Use the calendar rule for the pilot and show both definitions in the historical analysis.

| Late definition | Late nationwide | Late on route | Seller on time among late route orders |
|---|---:|---:|---:|
| After the promised day | 6,509 / 95,082 (6.85%) | 1,149 / 8,060 (14.26%) | 910 (79.20%) |
| After the stored timestamp | 7,792 / 95,082 (8.20%) | 1,260 / 8,060 (15.63%) | 999 (79.29%) |

Restricting the route to 7,955 single-seller orders gives 906 of 1,144 calendar-late deliveries with an on-time handoff (79.20%). Using the highest-priced item as primary seller and the latest item deadline can otherwise hide an earlier deadline on a multi-seller order.

### Season and order mix

| Purchase year | Route orders | Calendar-late | Of those, seller on time |
|---|---:|---:|---:|
| 2016 | 17 | 0 | 0 (No late orders) |
| 2017 | 3,997 | 498 | 355 (71.3%) |
| 2018 | 4,046 | 651 | 555 (85.3%) |

A changing mix of sellers, holidays and partial years could explain variation. Match within seller and ship week. A timely handoff points to the next stage to investigate. It cannot distinguish slow transit from an ambitious promise or a delayed scan.

## What would the pickup test need to deliver?

Consider all 7,955 single-seller route orders. Recorded mean freight was R$23.19 and P90 carrier transit was 26.81 days. For planning, reduce 60% of transit above each target, with all other stages fixed. Charge an illustrative R$2.00 extra for every eligible shipment. Divide total incremental freight by additional on-time deliveries. This replay uses historical outcomes for estimation only.

| Transit target | Modeled P90 | Extra on time by date | R$ per extra on time | Extra on time by timestamp |
|---:|---:|---:|---:|---:|
| 4.5 d | 13.42 d | 892 | 17.84 | 956 |
| 5.5 d | 14.02 d | 866 | 18.37 | 917 |
| 6.5 d | 14.62 d | 830 | 19.17 | 874 |

Use R$40.00 per incremental on-time order as a decision example. Validate the ceiling with finance. The [trial protocol](pickup_trial.md) specifies pairing, randomization and stopping criteria. The [evaluator](../src/pilot.py) requires measured results. No live experiment is represented here.

## What can each regional hub afford?

Start with the maximum fixed cost the modeled improvement could support. The following comparison covers all geographically eligible orders, including multi-seller shipments. Percentages show the fraction of transit time above the regional target removed on every eligible order. Payment, seller time and checkout promises stay unchanged. Each hub is considered separately.

Charge R$2.00 on every eligible order and allow R$40.00 for each additional delivery that meets the promised calendar day. Multiplying additional on-time deliveries by that ceiling and subtracting added freight gives the remaining budget for setup and operating costs across this historical sample. A negative budget means the fee alone exceeds the ceiling.

| Region or lane | Eligible | Target | Extra on time at 60% | Freight (R$) | R$ per extra on time | Remaining fixed budget (R$) |
|---|---:|---:|---:|---:|---:|---:|
| Northeast Regional Hub (Recife / Salvador) | 7,491 | 8.41 d | 833 | 14,982 | 17.99 | 18,338 |
| North Regional Hub (Belém / Manaus Gateway) | 1,491 | 10.48 d | 121 | 2,982 | 24.64 | 1,858 |
| SP → RJ Cross-Dock Express Corridor | 8,060 | 2.23 d | 957 | 16,120 | 16.84 | 22,160 |
| South Regional Hub (Curitiba / Porto Alegre) | 10,321 | 6.23 d | 593 | 20,642 | 34.81 | 3,078 |

| Region or lane | Budget at 40% (R$) | Budget at 60% (R$) | Budget at 80% (R$) | Transit benchmark |
|---|---:|---:|---:|---|
| Northeast Regional Hub (Recife / Salvador) | 9,338 | 18,338 | 22,338 | Intra-Northeast median (n=423) |
| North Regional Hub (Belém / Manaus Gateway) | 618 | 1,858 | 2,138 | SE->Central-West median fallback (n=4,579) |
| SP → RJ Cross-Dock Express Corridor | 10,360 | 22,160 | 28,120 | Intra-RJ median (n=940) |
| South Regional Hub (Curitiba / Porto Alegre) | -2,562 | 3,078 | 4,838 | Intra-South median (n=3,012) |

Options with a positive fixed budget at 40% include Northeast Regional Hub, North Regional Hub, SP → RJ Cross-Dock Express Corridor. These are illustrative spending limits for this volume. They do not establish realized profit or justify opening a facility. Secure handling and site quotes, validate achievable transit, and start with a reversible pickup trial. The SP → RJ benchmark is especially optimistic. The trial above uses a slower range and only single-seller orders.

## How much do the national model assumptions matter?

All named presets use individual orders and the same original delivery promises. The payment setting removes a fraction of boleto approval time above the observed card median. The seller setting removes a fraction of overrun capped at the seller stage. The transit setting removes a fraction of the excess above its regional benchmark on each eligible order. Geography determines eligibility before shipment. An order below benchmark receives no reduction.

| Scenario | Mean cycle | Change | Late by timestamp | Late by day | Fewer timestamp-late orders |
|---|---:|---:|---:|---:|---:|
| Current Baseline (As-Is) | 12.62 d | 0.0% shorter | 8.20% | 6.85% | 0 |
| Boleto excess reduced by 80% | 12.41 d | 1.7% shorter | 7.94% | 6.68% | 242 |
| Seller overrun reduced by 75% | 12.41 d | 1.7% shorter | 7.44% | 6.16% | 720 |
| Excess transit reduced by 60% | 11.20 d | 11.3% shorter | 5.29% | 4.21% | 2,763 |
| Combined assumptions | 10.78 d | 14.6% shorter | 4.32% | 3.41% | 3,686 |

The combined preset uses 27,363 geographically eligible shipments. Removing 60% of excess time on each gives **4.32%** late by timestamp. Randomly giving 60% of eligible orders the full modeled reduction yields **5.23%** in expectation. The latter averages the no-transit-change and full-transit-change indicators for each order. Payment and seller assumptions stay fixed.

### Cross-dock sensitivity

The intra-Rio median is an optimistic reference for an interstate journey. These are national combined scenarios. Only the São Paulo → Rio target changes. The pickup test above covers a single lane with no other intervention.

| SP → RJ benchmark | National mean cycle | Modeled reduction | Timestamp-late rate |
|---:|---:|---:|---:|
| 2.23 d | 10.78 d | 14.6% | 4.32% |
| 4.50 d | 10.89 d | 13.7% | 4.37% |
| 5.50 d | 10.93 d | 13.4% | 4.40% |
| 6.50 d | 10.97 d | 13.1% | 4.44% |

Custom sliders use 835 groups. For the combined scenario their difference from the exact result is 0.0002 days on mean cycle time and 0.087 percentage points on lateness. This is one validation point. Other settings can have different errors.

## National operations baseline

Payment averages 9.7 hours, seller processing 2.85 days and transit 9.36 days. Mean order cycle is 12.62 days and P90 is 23.16 days. Seller handoffs run late at a rate of 9.14%. Among all placed orders 1.24% were cancelled or unavailable.

Across 86 active weeks from 2017-01-02 to 2018-08-26, weekly delivered volume averages 787.1 in 2017 and 1,576.9 in 2018. Little’s Law uses an average 157.05 deliveries per day. Multiplying that rate by a cycle change is a steady-state illustration. Throughput relative to a historical peak compares load with the busiest observed week. Physical capacity is unknown.

The share of one-star ratings among reviewed orders was 6.6% for on-time and 46.3% for timestamp-late deliveries, using 94,443 linked reviews. Product quality, selection into review and other factors can affect both groups. The fitted curve describes association. It does not measure how many reviews a logistics program would prevent.

### Payment and delivery mix

| Payment | Clean orders | Mean approval | P90 approval | Late by timestamp |
|---|---:|---:|---:|---:|
| Credit Card | 71,814 | 3.88 h | 17.66 h | 8.03% |
| Boleto | 18,888 | 32.17 h | 65.36 h | 9.00% |
| Voucher | 2,940 | 7.17 h | 24.13 h | 7.11% |
| Debit Card | 1,439 | 6.87 h | 23.23 h | 7.92% |

| Destination | Orders | Late | Rate | Cumulative share of late volume |
|---|---:|---:|---:|---:|
| Sao Paulo | 39,902 | 2,376 | 5.95% | 30.5% |
| Rio de Janeiro | 12,210 | 1,660 | 13.60% | 51.8% |
| Minas Gerais | 11,186 | 634 | 5.67% | 59.9% |
| Bahia | 3,210 | 452 | 14.08% | 65.7% |
| Rio Grande do Sul | 5,260 | 382 | 7.26% | 70.6% |

| Category | Orders | Late | Rate | Cumulative share of late volume |
|---|---:|---:|---:|---:|
| Bed Bath Table | 9,043 | 806 | 8.91% | 10.3% |
| Health Beauty | 8,462 | 771 | 9.11% | 20.2% |
| Sports Leisure | 7,410 | 582 | 7.85% | 27.7% |
| Furniture Decor | 6,112 | 529 | 8.66% | 34.5% |
| Computers Accessories | 6,425 | 502 | 7.81% | 40.9% |

## Control plan

| Owner | Check | Review and action |
|---|---|---|
| Logistics lead | Calendar-late share and P90 transit | Weekly against usual pickup, by seller and ship week. Investigate worsening tails before expanding. |
| Marketplace finance | Freight per additional on-time order | Review actual bills when follow-up closes. Hold on a nonpositive gain or a ceiling breach. |
| Data engineering | Timestamp order and missing scans | Daily. Check carrier confirmations before attributing any seller delay. Pause on a systematic feed error. |
| Checkout owner | Original versus revised promises | Each release. Pause if the promise changes and retain all cancellations in the original arm. |
| Customer operations | One-star share among reviewed orders | Weekly. Track response coverage and product mix alongside ratings. |

## Input reconciliation

The eight raw tables resolve to 99,441 unique orders. Of 96,478 delivered orders, 1,396 lack complete, ordered timestamps. The exclusions include 1,350 handoff scans recorded before approval. Investigate event semantics, clock alignment and delayed ingestion. The timestamps cannot establish intent.

Item and payment rows are aggregated before joining. Order ID uniqueness and the sum of three nonnegative stage durations are tested. Weekly delivery metrics follow completion week. Cancellation rates follow purchase week. Raw order text is excluded from public dashboard assets.

[Source data](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) · [Stage durations](figures/01_cycle_time_decomposition.png) · [Regional heatmap](figures/04_regional_corridors_heatmap.png) · [Weekly trends](figures/05_kpi_control_tower_trends.png) · [Model comparison](figures/06_redesign_before_after.png)
