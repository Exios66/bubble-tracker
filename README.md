# bubble-tracker

**From the close on 30 Nov 2022 through the close on 18 Dec 2026, what did a hand-picked
list of public companies in the AI financing circle return, and how did that path compare
with the US stock market, Treasury yields, and the CNN Fear & Greed index?**

An equal-weight index of 20 names, including SpaceX (`SPCX`) and Anthropic (`ANT`).
Each completed session is sealed the first time this ledger sees it. A later pull that
disagrees is recorded as a revision and does not replace the sealed print. One command
rebuilds the tables and charts from that ledger.

**The site: <https://exios66.github.io/bubble-tracker/>.** It is served by GitHub Pages
from [`docs/`](docs/) on `main`, and reads one file, `docs/data/site.json`, which
`make analyze` rewrites from the ledger. Each nightly seal refreshes it.

The first snapshot was taken at 9:15 AM CT on Friday, 18 Dec 2026, while the cash session
was still open, so it sealed history through the 17 Dec close. The second was taken at
2:48 PM CT on Saturday, 19 Dec 2026, and sealed the 18 Dec close: the first session this
ledger observed as a completed print rather than as backfill.

## Findings

| | Sealed result |
|---|---|
| **AI Build-out Index** | **+780.9%** (level 880.9, from 100 on 30 Nov 2022) |
| S&P 500 (`SPY`) | +88.5% |
| Nasdaq-100 (`QQQ`) | +136.6% |
| Semiconductors (`SMH`) | +323.7% |
| US aggregate bonds (`AGG`) | +13.4% |
| Long Treasuries (`TLT`) | −7.4% |
| Drawdown, volatility, beta to SPY | −41.0% from the running peak; 41.3% annualized; slope 2.03 |
| 10-year par yield | 3.68% to 4.98% (**+130 bp**). Correlation with the daily index return: **0.03** (1,002 sessions) |
| Fear & Greed, last sealed day | **40.4, fear**, on 18 Dec 2026 |
| SpaceX (`SPCX`) | First close 12 Jun 2026. In the index from 1 Jul 2026. **−4.3%** from that first close to 18 Dec |
| Anthropic (`ANT`) | First close 19 Nov 2026. In the index from 1 Dec 2026. **+59.6%** from that first close to 18 Dec |
| Peak | Level 1,242.8 on 2 Jun 2026. On 18 Dec 2026 the index was **29.1%** below that peak |

![AI Build-out Index against SPY, QQQ, and IWM](results/figures/index_vs_market.png)

The index gives every name one seat, rebalanced at the last session of each month.
That is a choice, not a market-cap portfolio: the vendor chart does not include a
point-in-time share count, and this ledger does not paint a later share count backward.
The capacity sleeve (servers, power, cooling, neoclouds) returned +1,890%. The circle
sleeve returned +418%. SpaceX is its own sleeve so that one listing is visible without
being treated as a chip or model company.

Full tables, the other charts, and the constituent path for every name:
[`results/summary.md`](results/summary.md). The year-by-year path, the June 2026 peak,
and the correlation with SPY and SMH are in [`results/exploration.md`](results/exploration.md).

![Calendar-year returns of the AI Build-out Index, SPY, and SMH](results/figures/calendar_years.png)

## The last two months

[`results/recent.md`](results/recent.md) rolls forward with every seal. It covers the
index, all 13 benchmarks, and all 20 names from the close on 16 Oct 2026 to 18 Dec 2026:

| | Return | Worst drawdown | Volatility |
|---|---:|---:|---:|
| **AI Build-out Index** | **−9.3%** | −27.8% | 70.2% |
| SPY | −4.4% | −10.9% | 25.8% |
| QQQ | −4.5% | −16.1% | 38.8% |
| SMH | −12.8% | −29.5% | 77.1% |
| AGG | +1.3% | −1.6% | 4.9% |

Best name: Anthropic, +59.6% from its 19 Nov first close. Worst: IREN, −47.5%. The
index fell 17.6% in the week to 20 Nov and rose 15.1% in the week to 18 Dec.

![The last two months against SPY, QQQ, SMH, and AGG](results/figures/recent_index_vs_market.png)

The ledger also seals 15-minute bars, regular session only, for every name and
benchmark. The vendor keeps those for about 60 days, so the first intraday pull sealed
23 Oct through 18 Dec (33,424 bars), and each later pull adds the new sessions. The
record keeps them after the vendor drops them. `results/recent.md` uses them for
intraday realized volatility and session range.

## Bubble tests

[`results/explosive.md`](results/explosive.md) runs the Phillips–Shi–Yu test for
explosive growth on the index, each name, and SPY, QQQ and SMH. The index's highest
statistic is 2.47 against a 95% line of 2.35. It grew faster than a random walk could
carry it three times, all before mid-2024:

| Episode | Sessions | Return |
|---|---:|---:|
| 17 May 2023 to 19 Jul 2023 | 43 | +40.5% |
| 2 Feb 2024 to 18 Mar 2024 | 31 | +22.2% |
| 12 Jun 2024 to 21 Jun 2024 | 7 | +7.8% |

On 18 Dec 2026 it is in no episode, 10.7% below its 200-session average, with 33% of
its names above their own. NVDA's only flag since 2024 is a fall: −27.7% from 12 to
20 Nov 2026. With 23 series tested, some crossings are expected by chance.

![The index and its test statistic, with episodes shaded](results/figures/explosive_index.png)

## SQL

The CSVs stay the receipt. `make sql` loads them into a DuckDB database at
`data/ledger/bubble.duckdb`, with a primary key on each seal, and runs the queries
in `sql/examples/`. The same figures come back from SQL. The index is +780.9%, SPY
is +88.5%, and the correlation with the daily change in the 10-year yield is 0.03
over 1,002 sessions.

SpaceX and Anthropic, from `sql/examples/06_listings.sql`:

| ticker | name | first close | in the index from | return |
|---|---|---|---|---|
| ANT | Anthropic | 2026-11-19 | 2026-12-01 | +59.6% |
| SPCX | SpaceX | 2026-06-12 | 2026-07-01 | −4.3% |

The queries and their full results are in [`results/sql.md`](results/sql.md).
After `make sql`, `duckdb data/ledger/bubble.duckdb` opens the database.

## How a print is kept

| Risk | Guard |
|---|---|
| A vendor rewrites an old close | The first sealed print wins. A different later value is appended to `data/ledger/revisions.csv` and does not change the row. |
| A dividend or split rescales adjusted history | The return of each session is sealed from two adjusted closes in the same pull, in `data/ledger/returns.csv`, and the index chains those returns. A close from one pull is never divided by a close from another. |
| A vendor that keeps intraday bars for 60 days | 15-minute bars are sealed in `data/ledger/intraday.csv` as they come, and kept. |
| An open session | A bar is sealed only after 16:00 America/New_York. The 18 Dec bar was in the first download and was dropped. It was sealed from the 19 Dec pull. |
| A new listing taking over the index | Equal weight. `SPCX` and `ANT` join on the session after the first month-end they have a close. |
| A number that was refetched later | Charts and the report read the ledger only. `make verify` checks the file hashes. |
| The basket being mistaken for the market | `SPY`, `QQQ`, `IWM`, `DIA`, `VTI`, `XLK`, `SMH`, and the bond ETFs are sealed beside the index and are not members of it. |
| A yield quoted in tenths | Yields are the Treasury par curve, in percent. 4.98 is 4.98%, not a CBOE index. |

The rows dated before the first snapshot are the vendor's history as published at 9:15 AM CT
on 18 Dec 2026. They were not observed by this ledger on those earlier days. They will
not be replaced if the vendor changes them later.

## Reproduce

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync --locked
make check          # ruff and the tests; no network
make verify         # sha256 of the sealed ledger
make sql            # rebuild the DuckDB database and results/sql.md
make analyze        # rewrite results/ from the ledger, including the database
uv run bubble seal --all   # refold every snapshot into the ledger, oldest first
```

`make all` pulls a new snapshot and seals it. It adds sessions that are not yet sealed.
It does not rewrite a session that is already there. After the first pull it asks the
vendors only for the last two weeks of each series (and five days of intraday bars),
so each snapshot is small.

## Repository layout

```
configs/universe.toml   the 20 names, why each is in, and the benchmark ETFs
configs/study.toml      window, index rules, vendor URLs, horizons
docs/methodology.md     the measurement rules, at the level needed to audit a number
docs/index.html         the GitHub Pages site; docs/assets/ holds its CSS, script, fonts
docs/data/site.json     what the site reads, written by make analyze
data/snapshots/         raw vendor payloads and their sha256
data/ledger/            sealed bars, session returns, 15-minute bars, yields, fear-and-greed,
                        revisions, manifest
sql/                    DuckDB schema, views, and the example queries
results/                summary.md, recent.md, exploration.md, explosive.md, sql.md,
                        CSV tables, figures/, and the cached critical values
src/bubble/             parse, seal, index, SQL load, report, explosive-growth test
tests/                  synthetic payloads only
```

## Data and licence

Code: MIT ([`LICENSE`](LICENSE)). Price history is Yahoo chart data as sealed in this
snapshot. Yields are the US Treasury daily par yield curve. The Fear & Greed series is
CNN's public graph. Those series belong to their publishers. This repository stores a
sealed copy so the measurement can be rerun without asking the vendor again. It is a
research record, not a recommendation to buy or sell any name.
