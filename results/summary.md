# AI Build-out Ledger

Sealed through 2026-12-28. Snapshot `20261229T043103Z`. The AI Build-out Index is equal-weight, rebalanced at the last session of each month, and set to 100 on 2022-11-30.

From 2022-11-30 to 2026-12-28 the AI Build-out Index returned 777.0%. SPY returned 91.4% over its own sealed prints from the same rebase.

## Index and benchmarks

| Series | Return from its rebase |
|---|---:|
| AI Build-out Index | 777.0% |
| SPY | 91.4% |
| QQQ | 137.3% |
| IWM | 50.4% |
| DIA | 56.0% |
| VTI | 89.0% |
| XLK | 153.6% |
| SMH | 307.9% |
| AGG | 13.1% |
| TLT | -8.1% |
| IEF | 7.7% |
| SHY | 15.5% |
| LQD | 14.8% |
| HYG | 29.1% |

The index drawdown from its running peak was -41.0% at the worst point. Annualized volatility of daily returns was 41.3%. The slope of daily index returns on SPY was 2.03 over 1021 sessions.

## Trailing windows

A window is N sealed prints of that series, ending on its last print, not N calendar days.

| Series | Since rebase | 1 session | 5 sessions | 21 sessions | 63 sessions | 252 sessions |
|---|---:|---:|---:|---:|---:|---:|
| AI Build-out Index | 777.0% | 0.0% | -0.5% | 15.4% | -20.8% | 15.6% |
| SPY | 91.4% | -0.2% | 1.5% | 3.4% | -3.2% | 8.2% |
| QQQ | 137.3% | -0.3% | 0.3% | 7.2% | -7.7% | 9.3% |
| IWM | 50.4% | -0.3% | 0.1% | -0.2% | -4.2% | 6.9% |
| DIA | 56.0% | -0.1% | 1.8% | 0.8% | -1.6% | 5.0% |
| VTI | 89.0% | -0.2% | 1.5% | 3.4% | -2.9% | 8.3% |
| XLK | 153.6% | -0.1% | -0.4% | 7.6% | -13.8% | 15.0% |
| SMH | 307.9% | 0.7% | -3.7% | 7.2% | -24.5% | 24.4% |
| AGG | 13.1% | -0.1% | -0.2% | -0.5% | 2.2% | -0.7% |
| TLT | -8.1% | 0.0% | -0.8% | -2.3% | 3.0% | -5.2% |
| IEF | 7.7% | -0.0% | -0.3% | -0.8% | 2.7% | -2.0% |
| SHY | 15.5% | -0.0% | 0.0% | -0.0% | 1.3% | 1.6% |
| LQD | 14.8% | -0.1% | -0.3% | -0.5% | 2.1% | -2.4% |
| HYG | 29.1% | -0.1% | 0.3% | 0.8% | 0.4% | 0.5% |

## Sleeves

| Sleeve | Return | Names at the last session |
|---|---:|---:|
| circle | 423.0% | 10 |
| capacity | 1852.7% | 6 |
| fabrication | 299.8% | 3 |
| named | -4.0% | 1 |

## Constituents

Return is the level on the last sealed session divided by the level on the first sealed session, minus one. The level is chained from each session's sealed return, so a dividend paid between two pulls stays in it, and one the vendor posts late is added on its ex-date. `Since anchor` uses the first sealed print on or after the index base date, so a listing that begins later is measured from its own first close. `In the index from` is the first session whose return used a non-zero weight. SpaceX (SPCX) and Anthropic (ANT) are in this table.

| Symbol | Sleeve | First close | In the index from | Sealed return | Since anchor |
|---|---|---|---|---:|---:|
| NVDA | circle | 2022-11-01 | 2022-12-01 | 952.9% | 742.4% |
| MSFT | circle | 2022-11-01 | 2022-12-01 | 110.4% | 87.6% |
| AMZN | circle | 2022-11-01 | 2022-12-01 | 183.1% | 183.9% |
| GOOGL | circle | 2022-11-01 | 2022-12-01 | 224.0% | 190.3% |
| META | circle | 2022-11-01 | 2022-12-01 | 673.8% | 523.8% |
| ORCL | circle | 2022-11-01 | 2022-12-01 | 60.5% | 49.1% |
| CRWV | circle | 2025-03-28 | 2025-04-01 | 44.5% | 44.5% |
| AMD | circle | 2022-11-01 | 2022-12-01 | 711.5% | 523.6% |
| AVGO | circle | 2022-11-01 | 2022-12-01 | 817.6% | 679.2% |
| ANT | circle | 2026-11-19 | 2026-12-01 | 58.6% | 58.6% |
| SMCI | capacity | 2022-11-01 | 2022-12-01 | 272.0% | 196.2% |
| NBIS | capacity | 2024-10-21 | 2024-11-01 | 369.3% | 369.3% |
| IREN | capacity | 2022-11-01 | 2022-12-01 | 312.1% | 837.6% |
| APLD | capacity | 2022-11-01 | 2022-12-01 | 420.1% | 510.8% |
| VRT | capacity | 2022-11-01 | 2022-12-01 | 1170.6% | 1260.3% |
| ANET | capacity | 2022-11-01 | 2022-12-01 | 635.1% | 573.9% |
| TSM | fabrication | 2022-11-01 | 2022-12-01 | 502.1% | 346.8% |
| ARM | fabrication | 2023-09-14 | 2023-10-02 | 194.3% | 194.3% |
| ASML | fabrication | 2022-11-01 | 2022-12-01 | 205.9% | 138.4% |
| SPCX | named | 2026-06-12 | 2026-07-01 | -4.0% | -4.0% |

## Treasury yields

Yields are the US Treasury par curve, in percent, from the daily curve published by the Treasury. They are not a CBOE yield index.

| Yield | First | Last | Change |
|---|---:|---:|---:|
| 3-month | 4.37 | 4.50 | +13 bp |
| 2-year | 4.38 | 4.85 | +47 bp |
| 10-year | 3.68 | 5.04 | +136 bp |
| 30-year | 3.80 | 5.44 | +164 bp |

Correlation of the daily index return with the same-day change in the 10-year yield was 0.03 over 1007 sessions.

## Fear and greed

The next column is the mean AI Build-out Index return over the 5 sessions after a day with that rating. The last row is every rated day, the figure to compare the others with. The windows overlap, so t allows for that. Five ratings are compared, so one stands out from the other days only with a t beyond 2.58 either way. None does.

| Rating | Sessions | Mean forward return | t against the other days |
|---|---:|---:|---:|
| extreme fear | 110 | 1.7% | 0.50 |
| extreme greed | 75 | 1.0% | -0.42 |
| fear | 307 | 0.2% | -2.22 |
| greed | 365 | 2.2% | 2.14 |
| neutral | 159 | 0.8% | -0.62 |
| any day | 1016 | 1.2% | — |

## What is sealed

31152 equity and ETF bars, 16451 yield points, 1041 fear-and-greed days. Vendor revisions recorded and not applied: 1426.

Rows dated before the first snapshot were not observed by this ledger on those days. They are what the vendor published at that snapshot, and a later pull does not replace them. Each later session is sealed from the first pull that holds it. A session that has not reached 16:00 America/New_York is not sealed.
