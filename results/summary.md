# AI Build-out Ledger

Sealed through 2026-12-22. Snapshot `20261223T000608Z`. The AI Build-out Index is equal-weight, rebalanced at the last session of each month, and set to 100 on 2022-11-30.

From 2022-11-30 to 2026-12-22 the AI Build-out Index returned 745.4%. SPY returned 88.9% over its own sealed prints from the same rebase.

## Index and benchmarks

| Series | Return from its rebase |
|---|---:|
| AI Build-out Index | 745.4% |
| SPY | 88.9% |
| QQQ | 133.6% |
| IWM | 49.5% |
| DIA | 53.9% |
| VTI | 85.9% |
| XLK | 149.3% |
| SMH | 299.6% |
| AGG | 13.1% |
| TLT | -7.9% |
| IEF | 7.7% |
| SHY | 15.4% |
| LQD | 14.8% |
| HYG | 28.8% |

The index drawdown from its running peak was -41.0% at the worst point. Annualized volatility of daily returns was 41.3%. The slope of daily index returns on SPY was 2.03 over 1018 sessions.

## Trailing windows

A window is N sealed prints of that series, ending on its last print, not N calendar days.

| Series | Since rebase | 1 session | 5 sessions | 21 sessions | 63 sessions | 252 sessions |
|---|---:|---:|---:|---:|---:|---:|
| AI Build-out Index | 745.4% | -3.5% | 11.0% | 15.3% | -25.7% | 12.3% |
| SPY | 88.9% | -0.4% | 6.2% | 6.0% | -4.8% | 8.3% |
| QQQ | 133.6% | -1.3% | 6.8% | 10.0% | -9.7% | 9.0% |
| IWM | 49.5% | -0.8% | 3.5% | 3.9% | -5.4% | 7.0% |
| DIA | 53.9% | -0.1% | 4.3% | 3.6% | -3.0% | 4.8% |
| VTI | 85.9% | -0.8% | 5.5% | 5.6% | -4.8% | 8.0% |
| XLK | 149.3% | -2.3% | 8.4% | 10.6% | -15.7% | 14.5% |
| SMH | 299.6% | -4.7% | 8.4% | 10.9% | -26.2% | 25.0% |
| AGG | 13.1% | 0.0% | -0.8% | -0.1% | 1.4% | -0.5% |
| TLT | -7.9% | -0.1% | -2.6% | -1.1% | 0.9% | -4.4% |
| IEF | 7.7% | 0.0% | -1.2% | -0.3% | 2.0% | -1.8% |
| SHY | 15.4% | 0.0% | -0.2% | -0.0% | 1.2% | 1.6% |
| LQD | 14.8% | -0.0% | -0.7% | 0.1% | 0.7% | -2.0% |
| HYG | 28.8% | -0.1% | 0.6% | 0.8% | -0.5% | 0.6% |

## Sleeves

| Sleeve | Return | Names at the last session |
|---|---:|---:|
| circle | 404.7% | 10 |
| capacity | 1753.2% | 6 |
| fabrication | 294.4% | 3 |
| named | -6.6% | 1 |

## Constituents

Return is the level on the last sealed session divided by the level on the first sealed session, minus one. The level is chained from each session's sealed return, so a dividend paid between two pulls stays in it. `Since anchor` uses the first sealed print on or after the index base date, so a listing that begins later is measured from its own first close. `In the index from` is the first session whose return used a non-zero weight. SpaceX (SPCX) and Anthropic (ANT) are in this table.

| Symbol | Sleeve | First close | In the index from | Sealed return | Since anchor |
|---|---|---|---|---:|---:|
| NVDA | circle | 2022-11-01 | 2022-12-01 | 901.5% | 701.3% |
| MSFT | circle | 2022-11-01 | 2022-12-01 | 108.2% | 85.7% |
| AMZN | circle | 2022-11-01 | 2022-12-01 | 181.9% | 182.6% |
| GOOGL | circle | 2022-11-01 | 2022-12-01 | 223.8% | 190.0% |
| META | circle | 2022-11-01 | 2022-12-01 | 676.9% | 526.3% |
| ORCL | circle | 2022-11-01 | 2022-12-01 | 61.0% | 49.5% |
| CRWV | circle | 2025-03-28 | 2025-04-01 | 30.7% | 30.7% |
| AMD | circle | 2022-11-01 | 2022-12-01 | 697.3% | 512.7% |
| AVGO | circle | 2022-11-01 | 2022-12-01 | 781.5% | 648.5% |
| ANT | circle | 2026-11-19 | 2026-12-01 | 41.9% | 41.9% |
| SMCI | capacity | 2022-11-01 | 2022-12-01 | 261.5% | 187.9% |
| NBIS | capacity | 2024-10-21 | 2024-11-01 | 365.1% | 365.1% |
| IREN | capacity | 2022-11-01 | 2022-12-01 | 264.0% | 728.2% |
| APLD | capacity | 2022-11-01 | 2022-12-01 | 366.4% | 447.7% |
| VRT | capacity | 2022-11-01 | 2022-12-01 | 1130.8% | 1217.8% |
| ANET | capacity | 2022-11-01 | 2022-12-01 | 608.8% | 549.8% |
| TSM | fabrication | 2022-11-01 | 2022-12-01 | 500.5% | 345.6% |
| ARM | fabrication | 2023-09-14 | 2023-10-02 | 194.3% | 194.3% |
| ASML | fabrication | 2022-11-01 | 2022-12-01 | 194.5% | 129.6% |
| SPCX | named | 2026-06-12 | 2026-07-01 | -6.6% | -6.6% |

## Treasury yields

Yields are the US Treasury par curve, in percent, from the daily curve published by the Treasury. They are not a CBOE yield index.

| Yield | First | Last | Change |
|---|---:|---:|---:|
| 3-month | 4.37 | 4.45 | +8 bp |
| 2-year | 4.38 | 4.85 | +47 bp |
| 10-year | 3.68 | 5.02 | +134 bp |
| 30-year | 3.80 | 5.41 | +161 bp |

Correlation of the daily index return with the same-day change in the 10-year yield was 0.03 over 1004 sessions.

## Fear and greed

The next column is the mean AI Build-out Index return over the 5 sessions after the day that rating was sealed. It describes the sealed history. It is not a trading rule.

| Rating | Sessions | Mean forward return |
|---|---:|---:|
| extreme fear | 110 | 1.7% |
| extreme greed | 75 | 1.0% |
| fear | 304 | 0.2% |
| greed | 365 | 2.2% |
| neutral | 159 | 0.8% |

## What is sealed

31053 equity and ETF bars, 16409 yield points, 1039 fear-and-greed days. Vendor revisions recorded and not applied: 473.

Rows dated before the first snapshot were not observed by this ledger on those days. They are what the vendor published at that snapshot, and a later pull does not replace them. Each later session is sealed from the first pull that holds it. A session that has not reached 16:00 America/New_York is not sealed.
