# AI Build-out Ledger

Sealed through 2026-12-24. Snapshot `20261225T000554Z`. The AI Build-out Index is equal-weight, rebalanced at the last session of each month, and set to 100 on 2022-11-30.

From 2022-11-30 to 2026-12-24 the AI Build-out Index returned 776.9%. SPY returned 91.9% over its own sealed prints from the same rebase.

## Index and benchmarks

| Series | Return from its rebase |
|---|---:|
| AI Build-out Index | 776.9% |
| SPY | 91.9% |
| QQQ | 138.1% |
| IWM | 50.9% |
| DIA | 56.2% |
| VTI | 89.3% |
| XLK | 153.9% |
| SMH | 305.0% |
| AGG | 13.2% |
| TLT | -8.1% |
| IEF | 7.7% |
| SHY | 15.5% |
| LQD | 15.0% |
| HYG | 29.2% |

The index drawdown from its running peak was -41.0% at the worst point. Annualized volatility of daily returns was 41.3%. The slope of daily index returns on SPY was 2.03 over 1020 sessions.

## Trailing windows

A window is N sealed prints of that series, ending on its last print, not N calendar days.

| Series | Since rebase | 1 session | 5 sessions | 21 sessions | 63 sessions | 252 sessions |
|---|---:|---:|---:|---:|---:|---:|
| AI Build-out Index | 776.9% | 0.8% | 2.6% | 14.2% | -22.9% | 15.5% |
| SPY | 91.9% | 0.8% | 3.3% | 3.3% | -3.7% | 8.8% |
| QQQ | 138.1% | 0.5% | 2.2% | 6.9% | -8.4% | 10.0% |
| IWM | 50.9% | 0.5% | 1.2% | 0.8% | -4.5% | 7.5% |
| DIA | 56.2% | 0.9% | 3.2% | 1.2% | -2.1% | 5.7% |
| VTI | 89.3% | 0.7% | 3.1% | 3.4% | -3.4% | 8.9% |
| XLK | 153.9% | 0.4% | 1.4% | 6.8% | -14.5% | 15.4% |
| SMH | 305.0% | -0.7% | -3.9% | 5.4% | -25.8% | 23.9% |
| AGG | 13.2% | 0.0% | -0.1% | -0.1% | 1.7% | -0.4% |
| TLT | -8.1% | -0.3% | -0.7% | -1.4% | 2.1% | -4.6% |
| IEF | 7.7% | -0.0% | -0.1% | -0.3% | 2.2% | -1.7% |
| SHY | 15.5% | 0.1% | 0.0% | 0.1% | 1.2% | 1.7% |
| LQD | 15.0% | 0.0% | 0.0% | 0.1% | 1.5% | -1.9% |
| HYG | 29.2% | 0.2% | 0.7% | 1.0% | 0.1% | 0.8% |

## Sleeves

| Sleeve | Return | Names at the last session |
|---|---:|---:|
| circle | 424.7% | 10 |
| capacity | 1857.7% | 6 |
| fabrication | 292.4% | 3 |
| named | -3.6% | 1 |

## Constituents

Return is the level on the last sealed session divided by the level on the first sealed session, minus one. The level is chained from each session's sealed return, so a dividend paid between two pulls stays in it, and one the vendor posts late is added on its ex-date. `Since anchor` uses the first sealed print on or after the index base date, so a listing that begins later is measured from its own first close. `In the index from` is the first session whose return used a non-zero weight. SpaceX (SPCX) and Anthropic (ANT) are in this table.

| Symbol | Sleeve | First close | In the index from | Sealed return | Since anchor |
|---|---|---|---|---:|---:|
| NVDA | circle | 2022-11-01 | 2022-12-01 | 952.7% | 742.2% |
| MSFT | circle | 2022-11-01 | 2022-12-01 | 111.7% | 88.8% |
| AMZN | circle | 2022-11-01 | 2022-12-01 | 183.3% | 184.0% |
| GOOGL | circle | 2022-11-01 | 2022-12-01 | 227.1% | 193.0% |
| META | circle | 2022-11-01 | 2022-12-01 | 682.1% | 530.4% |
| ORCL | circle | 2022-11-01 | 2022-12-01 | 63.7% | 52.1% |
| CRWV | circle | 2025-03-28 | 2025-04-01 | 42.6% | 42.6% |
| AMD | circle | 2022-11-01 | 2022-12-01 | 706.4% | 519.7% |
| AVGO | circle | 2022-11-01 | 2022-12-01 | 804.5% | 668.1% |
| ANT | circle | 2026-11-19 | 2026-12-01 | 61.6% | 61.6% |
| SMCI | capacity | 2022-11-01 | 2022-12-01 | 285.2% | 206.8% |
| NBIS | capacity | 2024-10-21 | 2024-11-01 | 375.8% | 375.8% |
| IREN | capacity | 2022-11-01 | 2022-12-01 | 305.3% | 822.1% |
| APLD | capacity | 2022-11-01 | 2022-12-01 | 413.5% | 503.1% |
| VRT | capacity | 2022-11-01 | 2022-12-01 | 1156.8% | 1245.6% |
| ANET | capacity | 2022-11-01 | 2022-12-01 | 634.6% | 573.5% |
| TSM | fabrication | 2022-11-01 | 2022-12-01 | 502.2% | 346.9% |
| ARM | fabrication | 2023-09-14 | 2023-10-02 | 190.6% | 190.6% |
| ASML | fabrication | 2022-11-01 | 2022-12-01 | 193.3% | 128.6% |
| SPCX | named | 2026-06-12 | 2026-07-01 | -3.6% | -3.6% |

## Treasury yields

Yields are the US Treasury par curve, in percent, from the daily curve published by the Treasury. They are not a CBOE yield index.

| Yield | First | Last | Change |
|---|---:|---:|---:|
| 3-month | 4.37 | 4.46 | +9 bp |
| 2-year | 4.38 | 4.85 | +47 bp |
| 10-year | 3.68 | 5.04 | +136 bp |
| 30-year | 3.80 | 5.43 | +163 bp |

Correlation of the daily index return with the same-day change in the 10-year yield was 0.03 over 1006 sessions.

## Fear and greed

The next column is the mean AI Build-out Index return over the 5 sessions after a day with that rating. The last row is every rated day, the figure to compare the others with. The windows overlap, so t allows for that. Five ratings are compared, so one stands out from the other days only with a t beyond 2.58 either way. None does.

| Rating | Sessions | Mean forward return | t against the other days |
|---|---:|---:|---:|
| extreme fear | 110 | 1.7% | 0.50 |
| extreme greed | 75 | 1.0% | -0.42 |
| fear | 306 | 0.2% | -2.21 |
| greed | 365 | 2.2% | 2.14 |
| neutral | 159 | 0.8% | -0.63 |
| any day | 1015 | 1.2% | — |

## What is sealed

31119 equity and ETF bars, 16437 yield points, 1040 fear-and-greed days. Vendor revisions recorded and not applied: 1209.

Rows dated before the first snapshot were not observed by this ledger on those days. They are what the vendor published at that snapshot, and a later pull does not replace them. Each later session is sealed from the first pull that holds it. A session that has not reached 16:00 America/New_York is not sealed.
