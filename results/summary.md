# AI Build-out Ledger

Sealed through 2026-12-21. Snapshot `20261222T000554Z`. The AI Build-out Index is equal-weight, rebalanced at the last session of each month, and set to 100 on 2022-11-30.

From 2022-11-30 to 2026-12-21 the AI Build-out Index returned 775.9%. SPY returned 89.6% over its own sealed prints from the same rebase.

## Index and benchmarks

| Series | Return from its rebase |
|---|---:|
| AI Build-out Index | 775.9% |
| SPY | 89.6% |
| QQQ | 136.6% |
| IWM | 50.6% |
| DIA | 53.9% |
| VTI | 87.3% |
| XLK | 155.1% |
| SMH | 319.5% |
| AGG | 13.1% |
| TLT | -7.8% |
| IEF | 7.7% |
| SHY | 15.4% |
| LQD | 14.9% |
| HYG | 28.9% |

The index drawdown from its running peak was -41.0% at the worst point. Annualized volatility of daily returns was 41.3%. The slope of daily index returns on SPY was 2.03 over 1017 sessions.

## Trailing windows

A window is N sealed prints of that series, ending on its last print, not N calendar days.

| Series | Since rebase | 1 session | 5 sessions | 21 sessions | 63 sessions | 252 sessions |
|---|---:|---:|---:|---:|---:|---:|
| AI Build-out Index | 775.9% | -0.6% | 16.2% | 7.7% | -24.4% | 22.9% |
| SPY | 89.6% | 0.6% | 5.2% | 2.5% | -5.1% | 9.7% |
| QQQ | 136.6% | 0.0% | 7.3% | 5.1% | -9.3% | 11.8% |
| IWM | 50.6% | 0.3% | 3.0% | 1.7% | -6.5% | 8.8% |
| DIA | 53.9% | 0.4% | 2.7% | 1.7% | -3.6% | 5.3% |
| VTI | 87.3% | 0.6% | 5.0% | 2.7% | -4.8% | 9.8% |
| XLK | 155.1% | 0.2% | 10.1% | 4.9% | -14.1% | 19.7% |
| SMH | 319.5% | -1.0% | 12.3% | 4.1% | -23.3% | 34.6% |
| AGG | 13.1% | -0.2% | -0.8% | 0.5% | 0.5% | -0.6% |
| TLT | -7.8% | -0.4% | -2.5% | 0.3% | -0.6% | -4.7% |
| IEF | 7.7% | -0.3% | -1.1% | 0.6% | 0.9% | -2.1% |
| SHY | 15.4% | -0.1% | -0.2% | 0.2% | 0.9% | 1.5% |
| LQD | 14.9% | -0.2% | -0.5% | 0.8% | -0.4% | -2.2% |
| HYG | 28.9% | 0.2% | 0.6% | 0.6% | -1.2% | 0.6% |

## Sleeves

| Sleeve | Return | Names at the last session |
|---|---:|---:|
| circle | 418.7% | 10 |
| capacity | 1850.9% | 6 |
| fabrication | 311.5% | 3 |
| named | -5.7% | 1 |

## Constituents

Return is the level on the last sealed session divided by the level on the first sealed session, minus one. The level is chained from each session's sealed return, so a dividend paid between two pulls stays in it. `Since anchor` uses the first sealed print on or after the index base date, so a listing that begins later is measured from its own first close. `In the index from` is the first session whose return used a non-zero weight. SpaceX (SPCX) and Anthropic (ANT) are in this table.

| Symbol | Sleeve | First close | In the index from | Sealed return | Since anchor |
|---|---|---|---|---:|---:|
| NVDA | circle | 2022-11-01 | 2022-12-01 | 949.8% | 739.9% |
| MSFT | circle | 2022-11-01 | 2022-12-01 | 108.2% | 85.6% |
| AMZN | circle | 2022-11-01 | 2022-12-01 | 178.6% | 179.3% |
| GOOGL | circle | 2022-11-01 | 2022-12-01 | 224.0% | 190.3% |
| META | circle | 2022-11-01 | 2022-12-01 | 666.8% | 518.1% |
| ORCL | circle | 2022-11-01 | 2022-12-01 | 65.0% | 53.2% |
| CRWV | circle | 2025-03-28 | 2025-04-01 | 37.2% | 37.2% |
| AMD | circle | 2022-11-01 | 2022-12-01 | 746.4% | 550.4% |
| AVGO | circle | 2022-11-01 | 2022-12-01 | 806.1% | 669.4% |
| ANT | circle | 2026-11-19 | 2026-12-01 | 52.8% | 52.8% |
| SMCI | capacity | 2022-11-01 | 2022-12-01 | 268.1% | 193.1% |
| NBIS | capacity | 2024-10-21 | 2024-11-01 | 396.9% | 396.9% |
| IREN | capacity | 2022-11-01 | 2022-12-01 | 298.2% | 806.0% |
| APLD | capacity | 2022-11-01 | 2022-12-01 | 396.9% | 483.6% |
| VRT | capacity | 2022-11-01 | 2022-12-01 | 1221.4% | 1314.7% |
| ANET | capacity | 2022-11-01 | 2022-12-01 | 622.5% | 562.4% |
| TSM | fabrication | 2022-11-01 | 2022-12-01 | 519.4% | 359.7% |
| ARM | fabrication | 2023-09-14 | 2023-10-02 | 210.1% | 210.1% |
| ASML | fabrication | 2022-11-01 | 2022-12-01 | 207.3% | 139.5% |
| SPCX | named | 2026-06-12 | 2026-07-01 | -5.7% | -5.7% |

## Treasury yields

Yields are the US Treasury par curve, in percent, from the daily curve published by the Treasury. They are not a CBOE yield index.

| Yield | First | Last | Change |
|---|---:|---:|---:|
| 3-month | 4.37 | 4.45 | +8 bp |
| 2-year | 4.38 | 4.86 | +48 bp |
| 10-year | 3.68 | 5.02 | +134 bp |
| 30-year | 3.80 | 5.41 | +161 bp |

Correlation of the daily index return with the same-day change in the 10-year yield was 0.03 over 1003 sessions.

## Fear and greed

The next column is the mean AI Build-out Index return over the 5 sessions after the day that rating was sealed. It describes the sealed history. It is not a trading rule.

| Rating | Sessions | Mean forward return |
|---|---:|---:|
| extreme fear | 109 | 1.6% |
| extreme greed | 75 | 1.0% |
| fear | 304 | 0.2% |
| greed | 365 | 2.2% |
| neutral | 159 | 0.8% |

## What is sealed

31020 equity and ETF bars, 16395 yield points, 1038 fear-and-greed days. Vendor revisions recorded and not applied: 50.

Rows dated before the first snapshot were not observed by this ledger on those days. They are what the vendor published at that snapshot, and a later pull does not replace them. Each later session is sealed from the first pull that holds it. A session that has not reached 16:00 America/New_York is not sealed.
