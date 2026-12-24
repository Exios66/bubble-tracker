# AI Build-out Ledger

Sealed through 2026-12-23. Snapshot `20261224T000558Z`. The AI Build-out Index is equal-weight, rebalanced at the last session of each month, and set to 100 on 2022-11-30.

From 2022-11-30 to 2026-12-23 the AI Build-out Index returned 769.6%. SPY returned 90.4% over its own sealed prints from the same rebase.

## Index and benchmarks

| Series | Return from its rebase |
|---|---:|
| AI Build-out Index | 769.6% |
| SPY | 90.4% |
| QQQ | 136.8% |
| IWM | 50.1% |
| DIA | 54.8% |
| VTI | 87.4% |
| XLK | 152.8% |
| SMH | 307.7% |
| AGG | 13.2% |
| TLT | -7.9% |
| IEF | 7.7% |
| SHY | 15.4% |
| LQD | 15.0% |
| HYG | 29.0% |

The index drawdown from its running peak was -41.0% at the worst point. Annualized volatility of daily returns was 41.3%. The slope of daily index returns on SPY was 2.03 over 1019 sessions.

## Trailing windows

A window is N sealed prints of that series, ending on its last print, not N calendar days.

| Series | Since rebase | 1 session | 5 sessions | 21 sessions | 63 sessions | 252 sessions |
|---|---:|---:|---:|---:|---:|---:|
| AI Build-out Index | 769.6% | 2.8% | 8.9% | 6.9% | -23.7% | 14.0% |
| SPY | 90.4% | 0.8% | 5.8% | 2.0% | -4.0% | 8.4% |
| QQQ | 136.8% | 1.2% | 6.2% | 4.2% | -8.5% | 9.9% |
| IWM | 50.1% | 0.4% | 3.2% | 0.8% | -4.9% | 6.3% |
| DIA | 54.8% | 0.6% | 4.6% | 1.1% | -2.1% | 5.0% |
| VTI | 87.4% | 0.8% | 5.3% | 1.9% | -4.0% | 8.2% |
| XLK | 152.8% | 1.3% | 6.7% | 2.9% | -14.2% | 15.5% |
| SMH | 307.7% | 1.8% | 4.8% | -1.6% | -24.6% | 25.9% |
| AGG | 13.2% | 0.1% | -0.5% | -0.2% | 1.9% | -0.4% |
| TLT | -7.9% | 0.0% | -1.7% | -1.4% | 2.2% | -4.2% |
| IEF | 7.7% | -0.0% | -0.8% | -0.3% | 2.6% | -1.7% |
| SHY | 15.4% | 0.0% | -0.2% | 0.0% | 1.2% | 1.6% |
| LQD | 15.0% | 0.1% | -0.2% | 0.0% | 1.6% | -1.8% |
| HYG | 29.0% | 0.1% | 0.7% | 0.7% | -0.2% | 0.6% |

## Sleeves

| Sleeve | Return | Names at the last session |
|---|---:|---:|
| circle | 419.4% | 10 |
| capacity | 1825.0% | 6 |
| fabrication | 297.2% | 3 |
| named | -3.8% | 1 |

## Constituents

Return is the level on the last sealed session divided by the level on the first sealed session, minus one. The level is chained from each session's sealed return, so a dividend paid between two pulls stays in it, and one the vendor posts late is added on its ex-date. `Since anchor` uses the first sealed print on or after the index base date, so a listing that begins later is measured from its own first close. `In the index from` is the first session whose return used a non-zero weight. SpaceX (SPCX) and Anthropic (ANT) are in this table.

| Symbol | Sleeve | First close | In the index from | Sealed return | Since anchor |
|---|---|---|---|---:|---:|
| NVDA | circle | 2022-11-01 | 2022-12-01 | 945.1% | 736.2% |
| MSFT | circle | 2022-11-01 | 2022-12-01 | 108.8% | 86.2% |
| AMZN | circle | 2022-11-01 | 2022-12-01 | 182.3% | 183.0% |
| GOOGL | circle | 2022-11-01 | 2022-12-01 | 223.2% | 189.5% |
| META | circle | 2022-11-01 | 2022-12-01 | 675.0% | 524.7% |
| ORCL | circle | 2022-11-01 | 2022-12-01 | 60.7% | 49.2% |
| CRWV | circle | 2025-03-28 | 2025-04-01 | 39.4% | 39.4% |
| AMD | circle | 2022-11-01 | 2022-12-01 | 717.3% | 528.1% |
| AVGO | circle | 2022-11-01 | 2022-12-01 | 807.4% | 670.5% |
| ANT | circle | 2026-11-19 | 2026-12-01 | 57.4% | 57.4% |
| SMCI | capacity | 2022-11-01 | 2022-12-01 | 281.3% | 203.7% |
| NBIS | capacity | 2024-10-21 | 2024-11-01 | 376.5% | 376.5% |
| IREN | capacity | 2022-11-01 | 2022-12-01 | 273.2% | 749.0% |
| APLD | capacity | 2022-11-01 | 2022-12-01 | 405.7% | 493.8% |
| VRT | capacity | 2022-11-01 | 2022-12-01 | 1166.4% | 1255.9% |
| ANET | capacity | 2022-11-01 | 2022-12-01 | 626.1% | 565.7% |
| TSM | fabrication | 2022-11-01 | 2022-12-01 | 505.2% | 349.2% |
| ARM | fabrication | 2023-09-14 | 2023-10-02 | 195.0% | 195.0% |
| ASML | fabrication | 2022-11-01 | 2022-12-01 | 197.8% | 132.1% |
| SPCX | named | 2026-06-12 | 2026-07-01 | -3.8% | -3.8% |

## Treasury yields

Yields are the US Treasury par curve, in percent, from the daily curve published by the Treasury. They are not a CBOE yield index.

| Yield | First | Last | Change |
|---|---:|---:|---:|
| 3-month | 4.37 | 4.46 | +9 bp |
| 2-year | 4.38 | 4.86 | +48 bp |
| 10-year | 3.68 | 5.03 | +135 bp |
| 30-year | 3.80 | 5.42 | +162 bp |

Correlation of the daily index return with the same-day change in the 10-year yield was 0.03 over 1005 sessions.

## Fear and greed

The next column is the mean AI Build-out Index return over the 5 sessions after a day with that rating. The last row is every rated day, the figure to compare the others with. The windows overlap, so t allows for that. Five ratings are compared, so one stands out from the other days only with a t beyond 2.58 either way. None does.

| Rating | Sessions | Mean forward return | t against the other days |
|---|---:|---:|---:|
| extreme fear | 110 | 1.7% | 0.50 |
| extreme greed | 75 | 1.0% | -0.42 |
| fear | 305 | 0.2% | -2.22 |
| greed | 365 | 2.2% | 2.14 |
| neutral | 159 | 0.8% | -0.62 |
| any day | 1014 | 1.2% | — |

## What is sealed

31086 equity and ETF bars, 16423 yield points, 1040 fear-and-greed days. Vendor revisions recorded and not applied: 766.

Rows dated before the first snapshot were not observed by this ledger on those days. They are what the vendor published at that snapshot, and a later pull does not replace them. Each later session is sealed from the first pull that holds it. A session that has not reached 16:00 America/New_York is not sealed.
