<div align="center">

# AI Build-out Ledger

**A tamper-evident record of the AI boom in the stock market: 20 companies, one index,
every daily close sealed the first time it is seen.**

[**Open the live site →**](https://exios66.github.io/bubble-tracker/)

![Python 3.12](https://img.shields.io/badge/Python-3.12-23439A?style=flat-square&logo=python&logoColor=white)
![DuckDB](https://img.shields.io/badge/SQL-DuckDB-23439A?style=flat-square&logo=duckdb&logoColor=white)
![Vanilla JS](https://img.shields.io/badge/Site-vanilla%20JS%20%2B%20SVG-1C2433?style=flat-square&logo=javascript&logoColor=white)
![Ledger](https://img.shields.io/badge/ledger-SHA--256%20verified-B42318?style=flat-square)
![Licence](https://img.shields.io/badge/licence-MIT-5B6470?style=flat-square)

[![The AI Build-out Ledger site: what $100 put into the index on 30 Nov 2022 is worth now, beside a ring of its 20 companies](.github/readme/hero.png)](https://exios66.github.io/bubble-tracker/)

<sub>The site after the 28 Dec 2026 close. The live page moves on with each session.</sub>

</div>

---

## In one minute

ChatGPT launched on 30 November 2022. Since then a small group of companies has spent,
lent and bought hundreds of billions of dollars of AI capacity from one another: chip
designers, cloud providers, data-centre builders, power and cooling suppliers, and the
model labs themselves. This project asks a plain question about that group:

> **If you had put $100 into these companies on the day ChatGPT launched, spread evenly,
> what would it be worth now, and how does that compare with the rest of the market?**

**The answer on 28 Dec 2026: $876.96.** The same $100 in the S&P 500 was worth $191.43.

One caution comes with it: the 20 companies were picked in December 2026, when it was
already clear who had done well. The figure records how this group did. It is not a return
someone choosing in 2022 could have expected.

That figure is only useful if it can be trusted, so the project is built like an
accountant's ledger:

- every closing price is written down once, the first time it is seen, and never
  overwritten;
- if a data vendor later reports a different number, the disagreement is logged beside
  it, not hidden;
- the files carry SHA-256 fingerprints, and one command rebuilds every table, chart and
  web page from them.

On top of that record sit a statistical test for bubbles, a SQL database, written
reports, and a website that updates after each US market close.

| If you are here for the engineering | If you are here for the findings |
|---|---|
| A complete data product, built end to end: data collection, an append-only store, statistics, SQL, a written report, and a responsive website with no front-end framework. [What it shows ↓](#what-this-project-demonstrates) | A clear, sourced view of how far the AI trade has run, how it compares with the market, and whether a standard test calls it a bubble. [What it found ↓](#what-it-found) |

---

## What it found

*Figures as of the close on 28 Dec 2026. The [live site](https://exios66.github.io/bubble-tracker/)
carries the latest sealed session.*

| | Result |
|---|---|
| **AI Build-out Index** | **+777.0%** (level 877.0, from 100 on 30 Nov 2022) |
| S&P 500 (`SPY`) | +91.4% |
| Nasdaq-100 (`QQQ`) | +137.3% |
| Semiconductors (`SMH`) | +307.9% |
| US aggregate bonds (`AGG`) | +13.1% |
| Long Treasuries (`TLT`) | −8.1% |
| Worst fall from a peak | −41.0%. Annualized volatility 41.3%. It moved about **2×** as much as the S&P 500 (beta 2.03) |
| Peak | 1,242.8 on 2 Jun 2026. On 28 Dec 2026 the index was **29.4% below** it |
| 10-year Treasury yield | 3.68% → 5.04% (**+136 bp**). Daily correlation with the index: **0.03** on average, from −0.42 to +0.54 by quarter |
| CNN Fear & Greed | **52.4, "neutral"** on 24 Dec 2026, the latest settled reading |
| SpaceX (`SPCX`) | Listed 12 Jun 2026. **−4.0%** from its first close |
| Anthropic (`ANT`) | Listed 19 Nov 2026. **+58.6%** from its first close |

[![The index against semiconductors, the Nasdaq-100, the S&P 500 and small caps since 30 Nov 2022, on a log scale](results/figures/index_vs_market.png)](https://exios66.github.io/bubble-tracker/#path)

**Three readings of the numbers**

1. **The run was large and uneven.** The capacity builders (servers, networking, power,
   cooling, neoclouds) returned +1,853%. The financing circle (the chip and cloud giants
   and the model labs) returned +423%.
2. **Day to day, it did not move with interest rates.** Long yields rose 136 basis points
   over the period, and the average link between the daily moves was close to none. The
   link changed sign from quarter to quarter, and this does not measure the slower effect
   of rates on what companies are worth.
3. **A bubble is not proven.** The best-known test gives a borderline answer. See below.

### Was it a bubble?

The site and [`results/explosive.md`](results/explosive.md) run the Phillips–Shi–Yu
test, a standard method in financial economics for dating bubbles. On each day it asks
whether prices have been rising faster than a random walk could plausibly carry them.

[![The index with the test's rising episodes shaded, above the test statistic and its 95% line](results/figures/explosive_index.png)](https://exios66.github.io/bubble-tracker/#explosive)

**Over the whole history, the index does not clearly pass.** Its highest reading is 2.47,
just above the 2.36 that 95% of plain random walks stay under. But the index is far
stormier at some times than others, and that alone can lift the reading: of 2,000 random
walks given the index's own calm and stormy spells, 20% reach 2.47.

Day by day, it crossed the 95% line and stayed above it for at least seven sessions three
times, all before mid-2024:

| Episode | Sessions | Return |
|---|---:|---:|
| 17 May 2023 to 19 Jul 2023 | 43 | +40.5% |
| 2 Feb 2024 to 1 Apr 2024 | 40 | +27.2% |
| 12 Jun 2024 to 21 Jun 2024 | 7 | +7.8% |

Those episodes are weak evidence, because the line is tested again every day. Of 10,000
random walks as long as the index, 73% show at least one such episode and 27% show three
or more. Only 6 of the 23 series tested beat 95% of plain random walks over their whole
history, and NVIDIA does so only through its fall in November 2026.

On 28 Dec 2026 the index is in no episode. It sits 11.3% below its 200-day average, and only
33% of its companies are above their own. The test also flags accelerating crashes, so
each episode is labelled by direction. The test describes the path; it does not forecast
the next move.

---

## The companies

Twenty companies, each given an equal seat and rebalanced at every month-end. An equal
weight keeps the giants from drowning out the smaller builders. It is a deliberate
choice, not a market-cap portfolio. The reasons for each name are written into
[`configs/universe.toml`](configs/universe.toml).

| Group | Companies |
|---|---|
| **Financing circle**: spend on, invest in and sell to each other | NVIDIA, Microsoft, Amazon, Alphabet, Meta, Oracle, CoreWeave, AMD, Broadcom, Anthropic |
| **Capacity**: servers, networking, power, cooling, data centres | Super Micro, Nebius, IREN, Applied Digital, Vertiv, Arista |
| **Fabrication**: the chip supply chain | TSMC, Arm, ASML |
| **Named**: one listing tracked on its own | SpaceX |

Thirteen market benchmarks are recorded beside the index but are never part of it:
`SPY`, `QQQ`, `IWM`, `DIA`, `VTI`, `XLK`, `SMH`, `AGG`, `TLT`, `IEF`, `SHY`, `LQD` and
`HYG`. Treasury yields and the CNN Fear & Greed index are recorded too. A company that
lists later (SpaceX, Anthropic) joins at the first month-end after its first close.

---

## How it works

```mermaid
%%{init: {"theme": "base", "themeVariables": {"fontFamily": "Georgia, serif", "primaryColor": "#F6F8F3", "primaryBorderColor": "#1C2433", "primaryTextColor": "#1C2433", "lineColor": "#5B6470", "clusterBkg": "#EEF2EA", "clusterBorder": "#C5D3C0", "edgeLabelBackground": "#EEF2EA"}}}%%
flowchart LR
    subgraph Sources
        Y[Yahoo chart data<br/>daily and 15-minute bars]
        T[US Treasury<br/>par yield curve]
        C[CNN<br/>Fear and Greed]
    end
    Y & T & C --> S[Snapshot<br/>raw payloads + SHA-256]
    S --> L[(Sealed ledger<br/>append-only CSVs)]
    L -. disagreement .-> R[revisions.csv]
    L --> A[analyze]
    A --> M[Reports<br/>results/*.md]
    A --> D[(DuckDB<br/>tables, views, 17 queries)]
    A --> B[Bubble tests<br/>PSY BSADF]
    A --> J[site.json]
    J --> W[GitHub Pages site]
    classDef ledger fill:#23439A,stroke:#23439A,color:#FFFFFF
    classDef revision fill:#F6F8F3,stroke:#B42318,color:#B42318
    class L ledger
    class R revision
```

1. **Pull.** Each run saves the vendors' raw responses untouched, with a SHA-256 hash of
   each, before anything is parsed.
2. **Seal.** A session's close is written to the ledger the first time a run sees it
   completed (after 4 PM New York time), and that row never changes. A later run that
   disagrees adds a line to `revisions.csv` instead. So far 1,426 values have been restated:
   1,217 trading volumes, 175 opening, high or low prices, 29 Fear & Greed values that CNN
   adjusted (22 Dec moved from "fear" to "neutral"; the ledger keeps "fear"), and 5 daily
   returns. Those five moved because the vendor posted a dividend late: 21 Dec for `AVGO`,
   `QQQ`, `XLK` and `SMH`, and 22 Dec for `VTI`. The first sealed return stays as it
   was; the dividend is sealed in its own file and added when the index is chained. No
   closing price or yield has been restated.
3. **Chain.** Each day's return is taken from two adjusted closes in the same response,
   so a dividend or split applied later cannot mix two price bases. The index is chained
   from those sealed returns and any dividend the vendor posted late.
4. **Analyze.** One command rebuilds the reports, the charts, the DuckDB database, the
   bubble tests and the data file the website reads, all from the ledger.
5. **Publish.** A scheduled job runs after each weekday close: it seals the session, runs
   the checks, rebuilds the site in `docs/`, and pushes to `main`, where GitHub Pages
   serves it.

<details>
<summary><b>Every risk to the record, and its guard</b></summary>

| Risk | Guard |
|---|---|
| A vendor rewrites an old close | The first sealed print wins. A different later value is appended to `data/ledger/revisions.csv` and does not change the row. |
| A dividend or split rescales adjusted history | The return of each session is sealed from two adjusted closes in the same pull, in `data/ledger/returns.csv`, and the index chains those returns. A close from one pull is never divided by a close from another. |
| A dividend posted after the return was sealed | It is sealed in `data/ledger/dividends.csv` when it appears and added to the level on its ex-date. The sealed return does not change. |
| A session the vendor leaves empty, or a symbol that lags | A pull in which any symbol lacks the newest session is refused. An older gap is reported, and daily returns come from consecutive index levels, so a two-day return is never read as one day. |
| A Fear & Greed reading that is not final | A day is sealed only once CNN has a later one (from 24 Dec 2026). The four days sealed before that rule keep their first reading. |
| The ledger and its hashes edited together | `make replay` rebuilds the ledger from the raw vendor files and compares every byte. The public commit history shows any change to those files. |
| Choosing winners after the fact | Not guarded: the list was drawn up in December 2026 and carried back to 2022. Only sessions from 18 Dec 2026 on came after it. |
| A vendor that keeps intraday bars for 60 days | 15-minute bars are sealed in `data/ledger/intraday.csv` as they come, and kept. |
| An open session | A bar is sealed only after 16:00 America/New_York. The 18 Dec bar was in the first download and was dropped. It was sealed from the 19 Dec pull. |
| A new listing taking over the index | Equal weight. `SPCX` and `ANT` join on the session after the first month-end they have a close. |
| A number that was refetched later | Charts and the report read the ledger only. `make verify` checks the file hashes, and so does every seal before it writes. |
| A split the vendor applies late | A pull with a listed split not yet applied, or a close under 0.55 or over 1.8 times the last, is refused until the vendor catches up or the move is confirmed by hand. |
| A company delisted, added or renamed | Each change is dated in `configs/universe.toml`, so past index levels stay as published. A change that would rewrite them is refused. |
| The basket being mistaken for the market | `SPY`, `QQQ`, `IWM`, `DIA`, `VTI`, `XLK`, `SMH`, and the bond ETFs are sealed beside the index and are not members of it. |
| A yield quoted in tenths | Yields are the Treasury par curve, in percent. 4.98 is 4.98%, not a CBOE index. |

The rows dated before the first snapshot are the vendor's history as published at
9:15 AM CT on 18 Dec 2026. The ledger did not observe them on those earlier days, and
they will not be replaced if the vendor changes them later. The first completed session
the ledger observed live was the 18 Dec 2026 close, sealed on 19 Dec.

</details>

---

## The site

**<https://exios66.github.io/bubble-tracker/>**: a single page, designed as a sheet of
ledger paper.

| Section | What it shows |
|---|---|
| **The ring** | All 20 companies around the index's return. Switch the period from one day to the full record; choose a company to follow its path. |
| **Path** | The index against the S&P 500, Nasdaq-100, semiconductors, small caps and bonds, on a log scale. |
| **Bubble tests** | The test statistic against its 95% line, every company's episodes on one timeline, breadth, and how far the index sits from its own average. |
| **Two months** | A rolling table of returns, drawdowns, volatility and intraday range, including the 15-minute bars. |
| **Rates and fear** | The 10-year yield, the Treasury curve, and Fear & Greed with what the index did next. |
| **The ledger** | Every pull, the row counts, and the SHA-256 hash of each sealed file. |

<img src=".github/readme/phone.png" alt="The compact ring on a phone, with Microsoft selected" width="300" align="right">

**Design.** Ledger-paper palette: blue ink for gains, red for losses, graphite for
notes. Literata for prose and Barlow Semi Condensed for figures, both self-hosted under
the Open Font License. Text sits on a 28-pixel ruled grid with a red margin line. Every
chart is drawn as SVG by the page's own script, with labels at the line ends instead of a
legend.

**Engineering.** No framework and no chart library: about 1,600 lines of plain
JavaScript read one JSON file. It works with the keyboard, respects reduced-motion
settings, and on a phone switches to a compact ring that shows a company's return when
tapped. The page title and index name come from `configs/study.toml`, so renaming the
index takes one line.

<br clear="right">

---

## What this project demonstrates

| Area | In this repository |
|---|---|
| **Data engineering** | An append-only ledger with first-print-wins sealing, an idempotent replay of every snapshot (`seal --all`), raw payloads kept with hashes, an integrity check before every seal, and `make replay`, which rebuilds the ledger from the raw payloads and compares. Incremental pulls ask the vendor only for the last two weeks. |
| **Financial measurement** | Returns from same-response adjusted closes, so a split or dividend between two pulls does not distort them; a dividend posted late is added back, and a pull with a split not yet applied is refused; equal-weight month-end rebalancing; point-in-time entry for new listings; beta, drawdown, realized volatility from 15-minute bars. |
| **Statistics** | The Phillips–Shi–Yu BSADF/GSADF bubble test, implemented from the paper. The regression runs in closed form from running sums, so the full statistic is exact in O(T²). Critical values come from 10,000 Monte Carlo random walks. The report also gives the share of random walks that show as many episodes, and a wild-bootstrap test that keeps the index's own changing volatility. |
| **SQL** | A DuckDB schema with primary keys on each seal, seven views, and 17 example queries whose totals match the Python report. |
| **Front end and data visualization** | A responsive, accessible single page with hand-built SVG charts and a typographic system, and no dependencies. |
| **Testing and reproducibility** | Tests on synthetic payloads: hand-worked figures, brute-force checks of the statistics, and a full run from pull to web page. `make check` runs them with the linter, and the nightly job publishes nothing that fails them or the replay of the ledger. The environment is locked (`uv.lock`), and one command rebuilds every output. |
| **Writing** | A [methodology](docs/methodology.md) that states each rule at the level needed to audit a number, and reports in plain language. |

**Stack:** Python 3.12 · uv · NumPy · DuckDB · matplotlib · pytest · ruff · HTML/CSS/JavaScript (SVG) · GitHub Pages

---

## Explore the outputs

| File | What is in it |
|---|---|
| [`results/summary.md`](results/summary.md) | Full results: every company, every benchmark, every chart. |
| [`results/explosive.md`](results/explosive.md) | Bubble-test results for all 24 series, with every episode. |
| [`results/recent.md`](results/recent.md) | The last two months, rolled forward with each seal. |
| [`results/exploration.md`](results/exploration.md) | Year by year, the June 2026 peak, correlation with SPY and SMH. |
| [`results/sql.md`](results/sql.md) | The 17 SQL queries and their results. |
| [`docs/methodology.md`](docs/methodology.md) | Every measurement rule and the reason for it. |

The ledger is also a SQL database. After `make sql`:

```sql
-- The five largest rising episodes of any single series
SELECT series, first_session, last_session, sessions, round(100 * ret, 1) AS pct
FROM explosive_episodes
WHERE direction = 'rising' AND series <> 'INDEX'
ORDER BY ret DESC
LIMIT 5;
```

```
series  first_session  last_session  sessions    pct
APLD    2023-05-16     2023-06-08          17  171.4
IREN    2025-08-28     2025-11-12          54  149.2
SMCI    2024-01-29     2024-03-18          35  111.0
SMCI    2023-06-27     2023-08-08          30   60.5
IREN    2025-06-26     2025-07-25          21   49.3
```

As of 28 Dec 2026. Of the three companies here, only Super Micro (`SMCI`) beats 95% of plain
random walks over its whole history, and that is not proof of a bubble either.

---

## Run it yourself

Requires [uv](https://docs.astral.sh/uv/). Once `uv sync` has fetched the packages, everything
but `make all` and `make snapshot` works offline from the committed ledger.

```bash
git clone https://github.com/Exios66/bubble-tracker.git && cd bubble-tracker
uv sync --locked
make check          # ruff and the tests; no network
make verify         # check the sealed ledger against its SHA-256 hashes
make replay         # also rebuild the ledger from the raw vendor files and compare
make analyze        # rebuild results/, the DuckDB database and the site's data (about a minute)
make sql            # rebuild the database, results/sql.md and results/exploration.md only
make all            # pull a new snapshot, seal it and rebuild everything (uses the network)
uv run bubble --help       # the same steps as a command
```

To preview the site, run `python3 -m http.server -d docs` and open <http://localhost:8000>.

## Repository layout

```
configs/universe.toml   the 20 companies, why each is in, any join or leave dates, and the benchmark ETFs
configs/study.toml      index name, window, rules, vendor URLs, test settings
data/snapshots/         raw vendor payloads and their SHA-256
data/ledger/            sealed daily bars, returns, dividends, 15-minute bars, yields,
                        Fear & Greed, revisions, manifest
src/bubble/             parse, seal, index, reports, SQL load, bubble test, site data
sql/                    DuckDB schema, views, and the example queries
results/                reports, CSV tables, figures, cached critical values
docs/                   the GitHub Pages site and the methodology
tests/                  synthetic payloads only
```

<details>
<summary><b>Terms used here</b></summary>

- **Equal weight**: each company holds the same share of the index, reset at every
  month-end.
- **Sealed**: written to the ledger once, after the session closed, and never edited.
- **Drawdown**: how far a value sits below its highest point so far.
- **Volatility**: how much daily returns swing, scaled to a year.
- **Beta**: how much the index tends to move when the S&P 500 moves 1%.
- **Basis point (bp)**: one hundredth of a percentage point. 3.68% to 4.98% is +130 bp.
- **Par yield**: the Treasury's standard measure of a bond's yield at a given maturity.
- **Fear & Greed**: CNN's 0–100 gauge of market mood, built from seven market signals.
- **BSADF / GSADF**: the Phillips–Shi–Yu bubble statistics. BSADF is the reading on one
  day; GSADF is the highest reading so far.
- **Random walk**: a price path with no momentum, where tomorrow's move does not depend
  on today's. The test asks whether prices beat what such a path could do.

</details>

## Limits

- **Chosen with hindsight.** The list was drawn up in December 2026, so the return before
  then says how this group did, not what a list chosen in 2022 would have earned.
- **Most of the history was downloaded, not witnessed.** The ledger began on 18 Dec 2026.
  Earlier rows are what the vendor published that day.
- **No trading costs or taxes.** Resetting to equal weights every month would have cost
  money, most of all in the smaller companies.
- **Free data, one source for each series.** The ledger keeps what the vendor said. It
  cannot show that the vendor was right.
- **Prices only.** Nothing here compares a price with a company's sales or profits, so it
  cannot say whether a price is fair.
- **The test describes, it does not predict.** A stretch above the line is not proof of a
  bubble, and says nothing about what comes next.

## Data and licence

Code: MIT ([`LICENSE`](LICENSE)). Price history is Yahoo chart data as sealed in these
snapshots. Yields are the US Treasury daily par yield curve. The Fear & Greed series is
CNN's public graph. Those series belong to their publishers. This repository stores a
sealed copy so the measurement can be rerun without asking the vendor again. The MIT licence
covers the code, not the data. The site's fonts are under the SIL Open Font License.

This is a research record, not investment advice or a recommendation to buy or sell any
security.

Part of [Jack J. Burleson's portfolio](https://exios66.github.io/resume/projects/ai-build-out-ledger.html).
