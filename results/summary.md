# AI Build-out Ledger

Sealed through 2026-12-18. Snapshot `20261220T181904Z`. The AI Build-out Index is equal-weight, rebalanced at the last session of each month, and set to 100 on 2022-11-30.

From 2022-11-30 to 2026-12-18 the AI Build-out Index returned 780.9%. SPY returned 88.5% over its own sealed prints from the same rebase.

## Index and benchmarks

| Series | Return from its rebase |
|---|---:|
| AI Build-out Index | 780.9% |
| SPY | 88.5% |
| QQQ | 136.6% |
| IWM | 50.2% |
| DIA | 53.3% |
| VTI | 86.2% |
| XLK | 154.6% |
| SMH | 323.7% |
| AGG | 13.4% |
| TLT | -7.4% |
| IEF | 7.9% |
| SHY | 15.5% |
| LQD | 15.1% |
| HYG | 28.7% |

The index drawdown from its running peak was -41.0% at the worst point. Annualized volatility of daily returns was 41.3%. The slope of daily index returns on SPY was 2.03 over 1016 sessions.

## Trailing windows

A window is N sealed prints of that series, ending on its last print, not N calendar days.

| Series | Since rebase | 1 session | 5 sessions | 21 sessions | 63 sessions | 252 sessions |
|---|---:|---:|---:|---:|---:|---:|
| AI Build-out Index | 780.9% | 3.0% | 15.1% | 4.2% | -23.2% | 26.5% |
| SPY | 88.5% | 1.5% | 3.5% | -0.1% | -5.7% | 9.9% |
| QQQ | 136.6% | 1.6% | 5.8% | 2.8% | -8.6% | 13.4% |
| IWM | 50.2% | 0.7% | 1.8% | -0.8% | -6.2% | 9.1% |
| DIA | 53.3% | 1.3% | 1.3% | -0.9% | -4.4% | 5.0% |
| VTI | 86.2% | 1.4% | 3.3% | 0.1% | -5.4% | 10.0% |
| XLK | 154.6% | 1.7% | 7.8% | 2.7% | -13.6% | 21.3% |
| SMH | 323.7% | 0.5% | 10.2% | 2.4% | -21.0% | 39.2% |
| AGG | 13.4% | 0.1% | -0.3% | 0.7% | 0.7% | -0.2% |
| TLT | -7.4% | 0.1% | -1.4% | 1.0% | -0.2% | -3.8% |
| IEF | 7.9% | 0.1% | -0.5% | 1.0% | 1.2% | -1.6% |
| SHY | 15.5% | 0.0% | -0.1% | 0.4% | 1.0% | 1.7% |
| LQD | 15.1% | 0.2% | -0.1% | 0.9% | -0.1% | -1.6% |
| HYG | 28.7% | 0.3% | 0.4% | 0.3% | -1.4% | 0.7% |

## Sleeves

| Sleeve | Return | Names at the last session |
|---|---:|---:|
| circle | 417.9% | 10 |
| capacity | 1889.6% | 6 |
| fabrication | 311.5% | 3 |
| named | -4.3% | 1 |

## Constituents

Return is the level on the last sealed session divided by the level on the first sealed session, minus one. The level is chained from each session's sealed return, so a dividend paid between two pulls stays in it. `Since anchor` uses the first sealed print on or after the index base date, so a listing that begins later is measured from its own first close. `In the index from` is the first session whose return used a non-zero weight. SpaceX (SPCX) and Anthropic (ANT) are in this table.

| Symbol | Sleeve | First close | In the index from | Sealed return | Since anchor |
|---|---|---|---|---:|---:|
| NVDA | circle | 2022-11-01 | 2022-12-01 | 948.2% | 738.6% |
| MSFT | circle | 2022-11-01 | 2022-12-01 | 105.2% | 83.0% |
| AMZN | circle | 2022-11-01 | 2022-12-01 | 173.1% | 173.9% |
| GOOGL | circle | 2022-11-01 | 2022-12-01 | 215.5% | 182.6% |
| META | circle | 2022-11-01 | 2022-12-01 | 656.1% | 509.5% |
| ORCL | circle | 2022-11-01 | 2022-12-01 | 64.3% | 52.6% |
| CRWV | circle | 2025-03-28 | 2025-04-01 | 38.8% | 38.8% |
| AMD | circle | 2022-11-01 | 2022-12-01 | 759.6% | 560.6% |
| AVGO | circle | 2022-11-01 | 2022-12-01 | 786.3% | 652.6% |
| ANT | circle | 2026-11-19 | 2026-12-01 | 59.6% | 59.6% |
| SMCI | capacity | 2022-11-01 | 2022-12-01 | 262.6% | 188.8% |
| NBIS | capacity | 2024-10-21 | 2024-11-01 | 430.8% | 430.8% |
| IREN | capacity | 2022-11-01 | 2022-12-01 | 318.3% | 851.7% |
| APLD | capacity | 2022-11-01 | 2022-12-01 | 435.8% | 529.2% |
| VRT | capacity | 2022-11-01 | 2022-12-01 | 1199.2% | 1291.0% |
| ANET | capacity | 2022-11-01 | 2022-12-01 | 608.5% | 549.5% |
| TSM | fabrication | 2022-11-01 | 2022-12-01 | 514.3% | 355.8% |
| ARM | fabrication | 2023-09-14 | 2023-10-02 | 207.0% | 207.0% |
| ASML | fabrication | 2022-11-01 | 2022-12-01 | 213.0% | 143.9% |
| SPCX | named | 2026-06-12 | 2026-07-01 | -4.3% | -4.3% |

## Treasury yields

Yields are the US Treasury par curve, in percent, from the daily curve published by the Treasury. They are not a CBOE yield index.

| Yield | First | Last | Change |
|---|---:|---:|---:|
| 3-month | 4.37 | 4.42 | +5 bp |
| 2-year | 4.38 | 4.81 | +43 bp |
| 10-year | 3.68 | 4.98 | +130 bp |
| 30-year | 3.80 | 5.37 | +157 bp |

Correlation of the daily index return with the same-day change in the 10-year yield was 0.03 over 1002 sessions.

## Fear and greed

The next column is the mean AI Build-out Index return over the 5 sessions after the day that rating was sealed. It describes the sealed history. It is not a trading rule.

| Rating | Sessions | Mean forward return |
|---|---:|---:|
| extreme fear | 109 | 1.6% |
| extreme greed | 75 | 1.0% |
| fear | 303 | 0.2% |
| greed | 365 | 2.2% |
| neutral | 159 | 0.8% |

## What is sealed

30987 equity and ETF bars, 16381 yield points, 1037 fear-and-greed days. Vendor revisions recorded and not applied: 27.

Rows dated before the first snapshot were not observed by this ledger on those days. They are what the vendor published at that snapshot, and a later pull does not replace them. Each later session is sealed from the first pull that holds it. A session that has not reached 16:00 America/New_York is not sealed.
