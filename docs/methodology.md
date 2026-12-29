# Methodology

This repository is a measurement record, not a trading study. It keeps a hand-picked
list of public companies in the AI financing circle, the US equity and bond benchmarks
next to that list, the Treasury par curve, and CNN's Fear & Greed index. The question
it can answer is what those series did. It does not test a forecast.

The list was drawn up in December 2026, when the run was already known, and carried back
to November 2022. Companies that did well are more likely to be on such a list, so the
index's return before December 2026 overstates what a list chosen in 2022 would have
earned. It is the record of this group, not the result of a strategy. Only sessions
sealed from 18 Dec 2026 on were observed after the list was fixed.

The settings live in [`configs/study.toml`](../configs/study.toml). The names live in
[`configs/universe.toml`](../configs/universe.toml).

## 1. What is sealed

A snapshot is one pull: the raw vendor bytes, the URL, and a sha256 of each file, under
`data/snapshots/<id>/`. The ledger in `data/ledger/` is built only from snapshots.

The first pull of a series asks for its whole history from `history_start`. A later
pull asks only from `refresh_overlap_days` (14) before the last sealed session of that
series: daily bars per ticker, the fear score, and the Treasury years that window
touches. The overlap re-observes two weeks of recent prints, so a restatement there is
still logged, and a snapshot holds weeks of data instead of the whole history again.
A ticker added to the universe later has nothing sealed, so its first pull is a full
one. The manifest records `mode` (`full` or `incremental`), and each file's URL
records the exact window asked for.

The seal rule is first print wins. The key for a bar is `(symbol, session)`, and so
is the key for a session return and for a dividend (section 3). The key for a yield is `(series, session)`. The key for the fear score is the session. The key
for a fear component is `(component, session)`. The key for an intraday bar is
`(symbol, stamp)` (section 3a). If the key is already sealed, the row is left as it
was. If the new payload differs, the difference is appended to `revisions.csv` and
the sealed value is not changed. A revision records a vendor value once, at the first
pull that shows it: a later pull that shows the same value again (the overlap window
re-observes it every night) adds nothing, and a different value adds a new row.
Sealing the same bytes again appends nothing.

`bubble seal --all` folds every snapshot into the ledger, oldest first. The first print
of each key is then the one from the oldest snapshot that holds it, which is what
sealing each snapshot as it was pulled would have kept. Running it again appends nothing.

`bubble verify` recomputes the sha256 of each ledger file and compares it with
`manifest.json`. That shows the files agree with each other, but both could be edited
together. `bubble verify --replay` (`make replay`) also seals every snapshot into an
empty ledger and compares the result, so each row and each revision is shown to follow
from the raw payloads. Someone who rewrote a raw payload and its hash as well would pass
both checks. What shows that is outside the ledger: each night's files are pushed to a
public repository, so the commit history holds the earlier versions.

`bubble seal` checks the hashes before it writes, so a row edited since the last seal stops
it. It seals every snapshot newer than the last sealed one, oldest first, so an interrupted
run is finished by the next. The new files are written beside the ledger and then moved
into place, the manifest last.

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

CNN keeps moving a day's reading until the next session has data. The readings taken on
the evenings of 18, 21 and 22 Dec 2026 were 4.1, 3.1 and 4.8 points below the ones CNN
showed a session later, and once a later session exists a reading has moved by 0.15 at
most. So from the pull of 24 Dec 2026 on, the
newest CNN day in a payload is not sealed; it is sealed from the next pull that has a
later day. The four rows sealed earlier (18, 21, 22 and 23 Dec) keep their first
reading, and CNN's later value is in `revisions.csv`.

Treasury par yields are published as completed business days. The file does not contain
an intraday print. A blank cell is a missing day. It is not stored as zero, and it is
not filled forward.

## 3. Prices and yields

Equity and ETF prices come from Yahoo's chart endpoint, including the adjusted close.
Index returns use the adjusted close. The open, high, low, close, and volume are
sealed beside it. Yahoo does not adjust those for dividends, but it does restate them for
splits: NVDA's close for 7 Jun 2024, the day before its 10-for-1 split took effect, is
sealed as 120.89, not the 1,208.88 it traded at.

Yahoo's adjusted close is a level on the basis of the day it was pulled. At every
dividend or split the vendor rescales every earlier adjusted close. On 18 Dec 2026,
for example, SPY and the bond ETFs went ex-dividend, and a pull on 19 Dec scaled all
of their earlier adjusted closes by 0.994 to 0.997. A ledger that keeps the first
print of each level would then divide a new-basis close by an old-basis close. That
drops the dividend (SPY's 18 Dec return would read 33 bp low, and AGG and TLT would
show losses on a day they rose), and a split between two pulls would read as a crash.

So the return is sealed, not only the level. For each bar after the first in a
payload, the ledger seals `(symbol, session, prev_session, ret)` in `returns.csv`,
where `ret` is the ratio of the two adjusted closes in that same payload, minus one.
Both closes share one adjustment basis. The first print of a return wins, like a bar.

Measurement uses a level chained from the sealed returns: a ticker's first sealed
adjusted close, then each later level is the level on `prev_session` times one plus
the return. On a ledger sealed from one snapshot this is the vendor's adjusted close,
to about 1e-8. The raw `adj_close` print stays in `bars.csv` as the receipt.

The vendor can post a dividend after the evening of its ex-date. On 21 Dec 2026 it did so
for AVGO, QQQ, XLK and SMH, and the returns sealed that evening lack 15 to 26 bp each. A
sealed return is not changed. The dividend is sealed in `dividends.csv` when a pull
first lists it, and when that pull is later than the one that sealed the return, the
level is also multiplied by `C / (C - D)`, where `C` is the raw close before the ex-date
and `D` the dividend. That is the vendor's own adjustment, so the level agrees with the
restated return in `revisions.csv`. A dividend the sealed return already holds adds
nothing.

The vendor can also list a past session with no prices. In the pull of 23 Dec 2026 it did
so for 22 Dec and every symbol, so the returns sealed for 23 Dec run from 21 Dec, as their
`prev_session` says. The level is right either way, because it is chained from
`prev_session`. A daily return is always taken from two consecutive levels, never read
from `returns.csv`. When a later pull has the session again, its one-session return is
compounded onto the sealed span before the two are compared.

The adjusted close is not compared for revisions, because a different level is
expected after every dividend. The sealed return is compared instead. Two pulls of
the same session return differ by about 1e-6 (the vendor recomputes its adjusted
closes to a few significant digits), so a return revision is logged when the
difference is more than 1e-5, a tenth of a basis point, and logged again only when the
vendor's value has moved by more than that from every one already logged. The raw open, high, low,
close, and volume are compared as before.

A split needs the vendor to restate earlier closes in the same payload. If it lists the
new price first, the return would read as a crash and be sealed for good. So a pull is
refused, and nothing is kept, when a session that would be sealed now has a listed split
its price move has not been adjusted for, or a close under 0.55 or over 1.8 times the one
before it. If such a move was real, it is named in `confirmed_moves` in
`configs/study.toml` and the pull is run again. A late dividend whose amount comes in new
shares is put back on the share count of the sealed closes.

A null open, high, low, close, or adjusted close drops that bar. The pull fails if a
requested symbol comes back with no completed bar, so a bad ticker is not skipped. It also
fails, and leaves no snapshot, if any symbol lacks the newest session that the others
have. An older session left empty is printed and does not stop the pull.

Yields come from the Treasury's daily par yield curve, in percent. `DGS10` of 4.99 is
4.99 percent, not the CBOE index that is quoted as ten times the yield. The columns
this code accepts are listed in `parse.YIELD_COLUMNS`. A column that is not on that
list stops the pull before a snapshot is kept, as does any payload the seal could not read. The curve's "1.5 Month" tenor is mapped, so the current file
passes. In the first days of January the new year's file can be missing or empty. It is
skipped as long as the previous year's file was read.

Fear & Greed comes from CNN's public graph endpoint. The score and the vendor's rating
are sealed. The component series (including the VIX level CNN publishes) are sealed in
`fear_components.csv`. They are not averaged into a second score.

## 3a. Intraday bars

The vendor serves 15-minute bars for about the last 60 days and refuses an older start.
The ledger seals them so the record outlives that window. The first pull takes 58 days,
from a New York midnight so the first session is whole. A later pull starts
`overlap_days` (5) before the last sealed intraday session of that ticker.

A bar is kept when it starts at or after 09:30 and before 16:00 New York time, and its
session has reached 16:00 at the pull (section 2), so a bar that was still forming is
never sealed. The vendor stamps a zero-volume bar at the close (16:00, or 13:00 on an
early close) and, on a delayed open such as a listing day, a zero-volume reference bar
before the first trade. Zero-volume bars at either end of a session are dropped. A
closing auction that did trade on an early close keeps its 13:00 bar.

Intraday prices are the vendor's raw prints. They are not dividend-adjusted, so they
are compared only inside one session. Returns across sessions come from the daily
ledger. The last 15-minute close is a trade before the closing auction, so it can
differ from the daily close (by 2 bp at the median in the first seal).

`intraday.csv` keeps `stamp` (bar start, UTC), `bar_time` (the same instant in New
York, HH:MM), and `session` (the New York date). OHLC and volume are compared for
revisions like a daily bar. An intraday revision's key is the symbol and the bar's
stamp (`AAA 2026-12-17T14:45:00Z`), so each restated bar is its own row.

## 4. The index

The AI Build-out Index is equal-weight. Each constituent is one seat. Market-cap weights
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
  is its chained level (section 3) divided by its chained level on the previous index
  session, minus one. Across one session that is the sealed return.
- A name with no bar on a session, such as during a trading halt, is held at its last
  level and keeps its weight. Its whole move counts on the session its next bar arrives,
  as it would for a holder. No session has needed this so far.
- Between month ends, weights drift with performance.
- At the last index session of a calendar month, the next session's weights are reset
  to equal across names that have had a sealed close by then. The
  month-end session's own return still uses the old weights. A listing joins on the
  session after the first month end it has a close, not on its first print.
- The level is multiplied by one plus the session return. There is no extra jump when
  the set of names changes.

### Joining, leaving and changing ticker

The list is applied to the whole history at every rebuild, so an undated change to it would
rewrite every level already published. Taking one company out would have moved the 23
December 2026 level from 870 to as low as 780 or as high as 954. Each change is dated
in [`configs/universe.toml`](../configs/universe.toml) instead:

| Setting | Use | Effect |
|---|---|---|
| `until = "2027-03-05"` | A company is delisted, bought or dropped. Give the last day it traded. | It counts in full through that close. From the next session its weight is spread over the others in proportion to theirs. It is no longer requested from the vendor, and its sealed prices stay. |
| `from = "2027-03-08"` | A company is added. | It enters at the first month-end close on or after that date, the rule every later listing follows. |
| `formerly = ["OLD"]` | A company changes ticker. Put the new one in `ticker`. | The sealed record under the old ticker stands to its last session, and the level goes on from there with the new ticker's returns. |

`bubble snapshot` and `bubble analyze` refuse a list that reaches back into published
days: a company in the ledger that is missing from the list, a last day before its last
sealed close or moved after the index went on without it, a company added without a
`from`, or a `from` in a month before its first pull. `bubble analyze` also refuses any
list that changes how many companies the index held on a published day. No company has joined, left or changed ticker since the ledger began.

Sleeves (circle, capacity, fabrication, named) are the same rule on their own names.
Benchmarks are not in any sleeve. A benchmark level is 100 times its chained level
divided by its chained level on its first sealed session on or after the index base.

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
| Fear buckets | For each sealed rating, and for every rated day, the mean index return over the next 5 index sessions. A day without 5 later sessions is left out. The t compares a rating's mean with that of the other rated days, with Newey-West errors over 10 lags because the windows overlap. With five ratings compared, one stands out at 5% only beyond 2.58. |

Constituent "sealed return" is the last adjusted close divided by the first adjusted
close, minus one. "Since anchor" uses the first adjusted close on or after the index
base, so a name that lists later is measured from its own first close. Neither number
includes an IPO offer price. The offer is not in the vendor bar, and it is not invented
here. The first sealed print is a close.

## 5a. The last two months

[`results/recent.md`](../results/recent.md) covers `recent_months` (2) calendar months
back from the last index session. The base is the last index session on or before the
same day that many months earlier, with the day clamped to the end of a shorter month.
Each series (the index, every benchmark, every name) is measured from that base close,
or from its own first close if it lists inside the window. Levels are chained from
sealed returns. For each series the report gives the return, the worst drawdown from a
running peak inside the window, the annualized volatility of daily returns, and the
best and worst day. Weeks are ISO weeks.

The intraday table uses the sealed 15-minute bars of sessions after the base. Realized
volatility is the square root of the mean over sessions of the sum of squared
15-minute log returns, times the square root of 252. The first bar of a session counts
from its own open, so the opening move is in it and the overnight gap is not. Mean session range is the daily
bar's high minus its low, over its open, on the same sessions. It is not taken from the
15-minute highs and lows, which can hold a stray print the vendor leaves out of the day's
own (HYG's last bar of 4 Nov 2026 has a low of 72.50 against a daily low of 77.17). `results/recent_daily.csv` holds every
series rebased to 100 at its first close in the window.

The window moves with each seal. It describes the sealed sample, not a forecast.

## 5b. The site

The GitHub Pages site in `docs/` reads `docs/data/site.json`, which `analyze` writes
([`src/bubble/site.py`](../src/bubble/site.py)). It measures nothing new. Every daily
series in the file (the index, the sleeves, each name, each benchmark) is aligned to
the index's sessions and rebased to 100 at its first value, with five significant
figures, and eight for its last value. A name is null before its first close. A return on
the site is the ratio of two values of one series, so the rebase cancels. "Day", "Week", "Month", "3 months"
and "Year" are the last 1, 5, 21, 63 and 252 sessions, as in the trailing table. A name
that lists inside a period is measured from its first close, and is marked.

The "Day" chart is the last session that has 15-minute bars. Each line is that bar's
close over the same symbol's previous close, put on the last session's basis with the
sealed return so that a split or a dividend that day is not read as a move. The index line weights those moves with the index's weights for that
session. A name missing a bar holds its last move. Its end point can differ from the
sealed one-session return by the closing auction, so the sealed return
in the ring is the one to quote.

## 5c. Explosive growth

[`results/explosive.md`](../results/explosive.md) applies the backward sup ADF test of
Phillips, Shi and Yu (2015, *International Economic Review* 56(4)) to the index, every
name, and SPY, QQQ and SMH ([`src/bubble/explosive.py`](../src/bubble/explosive.py),
[`src/bubble/gauge.py`](../src/bubble/gauge.py)). The settings are in the `[explosive]`
table of `configs/study.toml`.

- **Series.** The log of the chained level, from the index base (30 Nov 2022) or the
  series' own first close if it lists later. The index is the published equal-weight
  level. A series with no more than `window_sessions` (63) levels is not tested.
- **Regression.** For a window of sessions, ordinary least squares of
  Δy<sub>t</sub> = a + b·y<sub>t−1</sub> + e<sub>t</sub>, with no lagged differences.
  The statistic is the t-ratio of b. A random walk gives a t-ratio near or below zero;
  a series that grows in proportion to its own level gives a large positive one.
- **BSADF.** On session e, the largest t-ratio over every window that ends on e and is
  at least 63 sessions long. It is first defined on the 63rd session after the first
  level. The 5 running sums the regression needs are computed once per series, and each
  window is a difference of two of them, so the full table costs O(T²) and is exact.
- **GSADF.** The largest BSADF up to that session.
- **Critical values.** BSADF and GSADF of `reps` (10,000) driftless Gaussian random
  walks, drawn with `seed` (20221130), the null of Phillips, Shi and Yu. With an
  intercept in each regression the statistics do not depend on the scale or the
  starting level, so one table indexed by the number of sessions serves every series. The 95% quantile on session e is the line a series is held to
  on its own e-th session. The table is cached in
  `results/explosive_critical_values.json` and redrawn only when a longer series or a
  new setting needs it. Each walk has its own seed, so a longer table starts with the same
  walks and does not move values already published. The line rises with e because more
  windows are searched.
- **Episode.** At least `min_episode_sessions` (7) consecutive sessions with BSADF
  above its 95% line. It is ongoing if it reaches the last session. Its return is from
  the close before its first session to the close of its last. A rising episode has a
  positive return. The statistic also crosses in an accelerating fall, which is
  labelled falling and is not counted as a bubble.
- **Chance of an episode.** The line is a separate 5% test on every session, so a series of
  about 1,000 sessions has about 957 chances to cross it. The table keeps the share of the
  simulated walks with at least 1, 2, ... 10 episodes, and the report prints the share with
  at least as many as each series has.
- **Whole-history test.** The series' GSADF against the GSADF's own 95% value. It is one
  test per series, so it carries more weight than an episode count. That value assumes
  steady volatility, which stock prices do not have. For the index, `wild_reps` (2,000)
  further walks multiply its own daily log moves, in order, by independent standard normal
  draws. This keeps when it was calm or stormy and removes any growth (the wild bootstrap
  of Harvey, Leybourne, Sollis and Taylor 2016, *Journal of Empirical Finance* 38). The
  share of them with a GSADF at least as large is the chance quoted for the index.
- **Stretch.** A level over its trailing `stretch_sessions` (200) session mean, minus
  one. Breadth is the share of the names held in the index that session (weight above
  zero) whose stretch is above zero. Both start once 200 levels exist.

`results/explosive_daily.csv` holds the statistic and its 95% line for every series
and session, and `results/explosive_episodes.csv` every episode. The site plots the
index's statistic, every episode on one time axis, breadth and the index's stretch.

An episode is weak evidence by itself: about 7 in 10 random walks as long as the index
show one. An episode close to the line can also come or go with the simulation: with 2,000
walks, the index had 2, 3 or 4 depending on the seed. The whole-history test is also run
on 23 series, so about one would pass by chance. The test is a description of the sealed path. It does not date the end of an
episode in advance, and a series in an episode can keep rising or fall the next day.

## 6. What this does not do

- It does not replace a sealed print when a vendor revises history.
- It does not fill missing yields or missing prices.
- It does not put SPY, the bond ETFs, or the fear score inside the index.
- It does not claim that a fear rating predicts the next week. The bucket table is a
  description of the sealed sample.
- It does not publish a cap-weighted history.
- It does not call a bubble from the test alone, or say when an episode will end.

## 7. SQL

`make sql` loads the sealed CSVs into `data/ledger/bubble.duckdb` and writes
[`results/sql.md`](../results/sql.md) from the queries in `sql/examples/`. The
database is rebuilt from the CSVs every time. It is not a second receipt, and it
is not committed. The primary key of each table is the seal key, so a duplicate
`(ticker, session)` or `(series, session)` is rejected instead of stored twice.

The views in `sql/views.sql` are the ones a query is expected to use:

| View | What it holds |
|---|---|
| `daily_return` | The return of one ticker over its previous session, from the chained level, with that level. |
| `name_return` | First and last chained level, and the total return of each name. |
| `curve` | 3-month, 2-year, 10-year, and 30-year par yields on one row per session. |
| `index_vs_market` | Index level and return, SPY, QQQ, the fear score, and the change in the 10-year yield. |
| `fear_forward` | The index return over the five sessions after a sealed fear rating. |
| `intraday_session` | One row per ticker and session of the 15-minute bars: bar count, first open, last close, high, low, volume. |
| `intraday_return` | The log return from one 15-minute close to the next inside one session. The first bar counts from its open. |

`intraday` is the sealed 15-minute table. A ledger sealed before intraday capture has
no `intraday.csv` and loads it empty. `sql/examples/15_recent_window.sql` recovers the
two-month returns of `results/recent.md`, and `16_intraday.sql` the realized
volatility over every sealed intraday session.

`explosive` holds the daily statistic and its 95% line, and `explosive_episodes` the
episodes, loaded from the two CSVs in `results/` when `analyze` has written them.
`17_explosive_episodes.sql` lists the longest rising episodes. `study` holds the
index name and title from `configs/study.toml`.

`returns` is the sealed return table, and a row can span two sessions (`prev_session`), so
use `daily_return` for a daily one. `dividends` is the sealed dividend table. `tr_level` is
the level chained from both, filled
by the same function the report uses. `index_daily`, `index_weight`, and `sleeve_daily`
are filled by the same equal-weight function the report uses, so a SQL total matches the report. The weight rule is not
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
query of the database matches those returns. They also check that a dividend between
two pulls stays in the return, that the rescaled adjusted history is not logged as a
revision, that a restated return is, that `seal --all` is idempotent, and that a
restated value seen by a later pull is logged once. They check a late dividend, an empty
past session, a symbol that lags, a fear reading that is not final, a missing new-year
yield file, a dropped connection, and that a ledger edited together with its manifest
fails the replay. They check that an unapplied split, a payload the seal cannot read, an
edited ledger and an interrupted seal are each refused or repaired, and work out beta, the
yield figures, volatility, drifting weights and a halted name by hand. They check an exit, a
later entry and a ticker change, and that a list which would rewrite the past is refused. For intraday bars they check the
open-session drop, the regular-session window, the untraded edge bars, and the
first-print rule. They check the pull window of a first and a later pull, the
two-month base date, and the realized volatility. For the site they check the
rebase and alignment, and that the last session is measured from the previous close and
weighted like the index. For the explosive test they check the closed-form t-ratio
against a direct least-squares fit, BSADF against a brute-force loop, that a random
walk is rarely flagged and an explosive path is, the critical values against a separate
simulation, the wild bootstrap on a walk of changing volatility, episode boundaries, the critical-value
cache, the stretch, and that a crash is labelled falling. A duplicate seal key is rejected by the table.
One test runs every command on made-up data, from the pull to the web page, and works out the index
by hand. Only `make all` and `make snapshot` use the network.
