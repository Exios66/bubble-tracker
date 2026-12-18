# Methodology

This repository is a measurement record, not a trading study. It keeps a hand-picked
list of public companies in the AI financing circle, the US equity and bond benchmarks
next to that list, the Treasury par curve, and CNN's Fear & Greed index. The question
it can answer is what those series did. It does not test a forecast.

The settings live in [`configs/study.toml`](../configs/study.toml). The names live in
[`configs/universe.toml`](../configs/universe.toml).

## 1. What is sealed

A snapshot is one pull: the raw vendor bytes, the URL, and a sha256 of each file, under
`data/snapshots/<id>/`. The ledger in `data/ledger/` is built only from snapshots.

The seal rule is first print wins. The key for a bar is `(symbol, session)`. The key
for a yield is `(series, session)`. The key for the fear score is the session. The key
for a fear component is `(component, session)`. If the key is already sealed, the row
is left as it was. If the new payload differs, the difference is appended to
`revisions.csv` and the sealed value is not changed. Sealing the same bytes again
appends nothing.

`bubble verify` recomputes the sha256 of each ledger file and compares it with
`manifest.json`.

Rows dated before the first snapshot were not seen by this ledger on those days. They
are what the vendor published at the time of the pull. That is the backfill, and it is
labeled by the snapshot id on the row. From then on, a completed session is sealed the
first time a pull contains it.

## 2. The session clock

A daily bar is sealed only after 16:00 America/New_York on that session. Yahoo's daily
timestamp is the session open. A pull made while the cash session is open still
contains today's bar; that bar is parsed and then dropped. The clock used for that
check is the snapshot's `pulled_at`, so sealing the same snapshot again after the
close does not admit the bar that was still open when it was pulled. The same rule is
applied to CNN when the timestamp is an instant rather than a date stamp.

CNN's completed days are stamped at 00:00:00 UTC. That instant is the UTC date, not the
previous evening in New York. Any other CNN timestamp uses the New York date and the
16:00 rule.

Treasury par yields are published as completed business days. The file does not contain
an intraday print. A blank cell is a missing day. It is not stored as zero, and it is
not filled forward.

## 3. Prices and yields

Equity and ETF prices come from Yahoo's chart endpoint, including the adjusted close.
Index returns use the adjusted close. The unadjusted open, high, low, close, and volume
are sealed beside it so a split is visible.

A null open, high, low, close, or adjusted close drops that bar. The pull fails if a
requested symbol comes back with no completed bar, so a bad ticker is not skipped.

Yields come from the Treasury's daily par yield curve, in percent. `DGS10` of 4.99 is
4.99 percent, not the CBOE index that is quoted as ten times the yield. The columns
this code accepts are listed in `parse.YIELD_COLUMNS`. A column that is not on that
list stops the seal. The curve's "1.5 Month" tenor is mapped, so the current file
passes.

Fear & Greed comes from CNN's public graph endpoint. The score and the vendor's rating
are sealed. The component series (including the VIX level CNN publishes) are sealed in
`fear_components.csv`. They are not averaged into a second score.

## 4. The index

The AI Circle Index is equal-weight. Each constituent is one seat. Market-cap weights
are not used: the chart payload does not include a point-in-time share count, and
painting today's shares backward would invent a history the ledger did not observe.
SpaceX and Anthropic each have one seat, the same as every other name. Their own
adjusted-close path is in the constituent table, so the listing is visible without
being treated as the index.

Rules, in order:

- The base date is the first sealed session on or after `index_start` (2022-11-30)
  on which at least one constituent has an adjusted close. The level is 100. There
  is no return that day.
- A session's return uses the weights from the previous close. The return of a name
  is its adjusted close divided by its adjusted close on the previous index session,
  minus one.
- A name with no price on one of those two sessions is left out of that session, and
  the remaining weights are scaled to sum to 1. It is not given a zero return.
- Between month ends, weights drift with performance.
- At the last index session of a calendar month, the next session's weights are reset
  to equal across names that have a sealed close on that month-end session. The
  month-end session's own return still uses the old weights. A listing joins on the
  session after the first month end it has a close, not on its first print.
- The level is multiplied by one plus the session return. There is no extra jump when
  the set of names changes.

Sleeves (circle, capacity, fabrication, named) are the same rule on their own names.
Benchmarks are not in any sleeve. A benchmark level is 100 times its adjusted close
divided by its adjusted close on its first sealed session on or after the index base.

## 5. The measurements

All of these are computed from the ledger.

| Measurement | Definition |
|---|---|
| Daily return | Session level divided by the previous session level, minus one. |
| Week, month, quarter | Last level of the period divided by the last level of the previous period, minus one. Weeks are ISO weeks. |
| Trailing N sessions | Last level divided by the level N prints earlier, minus one. N is 1, 5, 21, 63, and 252. This is prints of that series, not calendar days. |
| Since rebase | Last level divided by the base level, minus one. |
| Drawdown | Level divided by the running peak, minus one. |
| Volatility | Sample standard deviation of daily returns, times the square root of 252. |
| Beta to SPY | Slope of the daily index return on SPY's daily adjusted return, on sessions where both exist. |
| Yield change | Last highlighted yield in the window minus the first, in basis points (a percent point is 100 bp). |
| Yield correlation | Correlation of the daily index return with the change in the 10-year yield from the previous index session to this one, when both sessions have a sealed yield. |
| Fear buckets | For each sealed rating, the mean index return over the next 5 index sessions. A day without 5 later sessions is left out. |

Constituent "sealed return" is the last adjusted close divided by the first adjusted
close, minus one. "Since anchor" uses the first adjusted close on or after the index
base, so a name that lists later is measured from its own first close. Neither number
includes an IPO offer price. The offer is not in the vendor bar, and it is not invented
here. The first sealed print is a close.

## 6. What this does not do

- It does not replace a sealed print when a vendor revises history.
- It does not fill missing yields or missing prices.
- It does not put SPY, the bond ETFs, or the fear score inside the index.
- It does not claim that a fear rating predicts the next week. The bucket table is a
  description of the sealed sample.
- It does not publish a cap-weighted history.

## 7. SQL

`make sql` loads the sealed CSVs into `data/ledger/bubble.duckdb` and writes
[`results/sql.md`](../results/sql.md) from the queries in `sql/examples/`. The
database is rebuilt from the CSVs every time. It is not a second receipt, and it
is not committed. The primary key of each table is the seal key, so a duplicate
`(ticker, session)` or `(series, session)` is rejected instead of stored twice.

The views in `sql/views.sql` are the ones a query is expected to use:

| View | What it holds |
|---|---|
| `daily_return` | Adjusted-close return of one ticker, from `lag` over its own sessions. |
| `name_return` | First print, last print, and the total adjusted return of each name. |
| `curve` | 3-month, 2-year, 10-year, and 30-year par yields on one row per session. |
| `index_vs_market` | Index level and return, SPY, QQQ, the fear score, and the change in the 10-year yield. |
| `fear_forward` | The index return over the five sessions after a sealed fear rating. |

`index_daily`, `index_weight`, and `sleeve_daily` are filled by the same equal-weight
function the report uses, so a SQL total matches the report. The weight rule is not
reimplemented in SQL.

Open the database with `duckdb data/ledger/bubble.duckdb` after `make sql`.

## 8. The exploratory cuts

[`results/exploration.md`](../results/exploration.md) is written from the same database.
The queries are `sql/examples/08` through `sql/examples/14`.

A calendar year runs from the previous year's last index session to this year's last
index session. The first year starts on the index base, so 2022 is 30 Nov through the
last session of December. A sleeve that starts later is measured from its own first
level in that first year.

The peak is the highest sealed index level. The drawdown on a session is that level
divided by the highest level on or before it, minus one. The last-session figure is
the last level divided by the peak level, minus one.

The five-month share is the sum of the five largest monthly log returns, divided by
the sum of every monthly log return. Correlation uses the daily index return and the
benchmark's own daily adjusted-close return, on sessions where both exist. The rolling
window is 63 of those paired sessions.

These cuts describe the sealed sample. They do not test a forecast.

## 9. Tests

`make check` runs ruff and the tests. The tests use synthetic payloads. They check the
open-session drop, the CNN midnight date, the first-print rule, the hash check, the
month-end entry rule, adjusted-close returns, the Treasury blank cell, and that a SQL
query of the database matches those returns. A duplicate seal key is rejected by the
table. `make all` is the only target that uses the network.
