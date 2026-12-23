# The sealed path

These cuts read the DuckDB database built from the sealed ledger.
They describe that sample. They are not a forecast, and they are not a
claim that a bubble has been confirmed or ruled out.

The queries are in `sql/examples/08` through `sql/examples/14`.
The same results are printed in [`sql.md`](sql.md).

## Peak and drawdown

The index peaked at 1242.8 on 2026-06-02. The worst drawdown from a running peak was -41.0%, with the trough on 2026-11-20. On the last sealed session the index was -32.0% from that peak.

## Calendar years

The first year starts on the index base. A later year runs from the
previous year's last session to this year's last session.

| Year | Last session | AI Build-out Index | SPY | SMH |
|---|---|---:|---:|---:|
| 2022 | 2022-12-30 | -8.3% | -5.8% | -9.9% |
| 2023 | 2023-12-29 | +163.8% | +26.2% | +73.4% |
| 2024 | 2024-12-31 | +75.3% | +24.9% | +39.1% |
| 2025 | 2025-12-31 | +74.4% | +17.7% | +49.2% |
| 2026 | 2026-12-22 | +14.3% | +8.0% | +23.2% |

## Sleeves by calendar year

Each sleeve is equal-weight on its own names. A sleeve that lists later
is measured from its own first level in that first year.

| Sleeve | Year | Return |
|---|---|---:|
| capacity | 2022 | -9.0% |
| capacity | 2023 | +355.1% |
| capacity | 2024 | +108.9% |
| capacity | 2025 | +126.2% |
| capacity | 2026 | -5.3% |
| circle | 2022 | -7.4% |
| circle | 2023 | +107.1% |
| circle | 2024 | +56.3% |
| circle | 2025 | +52.6% |
| circle | 2026 | +10.4% |
| fabrication | 2022 | -9.9% |
| fabrication | 2023 | +47.5% |
| fabrication | 2024 | +53.2% |
| fabrication | 2025 | +33.8% |
| fabrication | 2026 | +44.8% |
| named | 2026 | -6.6% |

## Months

31 of 49 monthly returns were positive. The five strongest months account for 57.4% of the summed log return.

## Correlation with SPY and SMH

Daily index returns against each benchmark's own daily adjusted-close return.

| Year | Sessions | SPY | SMH |
|---|---:|---:|---:|
| 2022 | 21 | 0.91 | 0.90 |
| 2023 | 250 | 0.72 | 0.80 |
| 2024 | 252 | 0.79 | 0.84 |
| 2025 | 250 | 0.75 | 0.86 |
| 2026 | 245 | 0.81 | 0.89 |

Over 956 windows of 63 sessions, the median correlation was 0.77 with SPY and 0.84 with SMH. The latest window was 0.85 with SPY and 0.95 with SMH.

## Weights between rebalances

The largest weight was APLD at 15.6% on 2023-05-25, with 15 names. Equal weight that day was 6.7%. The Herfindahl index that day was 0.0763.
