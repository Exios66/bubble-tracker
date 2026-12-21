-- Typed tables for the sealed ledger. The CSVs in data/ledger/ are the receipt.
-- This database is rebuilt from those files. A primary key is the seal key:
-- the first print of that key is the only row.

-- Settings from configs/study.toml that queries print, such as the index's name.
CREATE TABLE study (
    key VARCHAR PRIMARY KEY,
    value VARCHAR NOT NULL
);

CREATE TABLE names (
    ticker VARCHAR PRIMARY KEY,
    name VARCHAR NOT NULL,
    role VARCHAR NOT NULL,
    group_name VARCHAR NOT NULL,
    reason VARCHAR NOT NULL
);

CREATE TABLE bars (
    ticker VARCHAR NOT NULL,
    session DATE NOT NULL,
    open DOUBLE NOT NULL,
    high DOUBLE NOT NULL,
    low DOUBLE NOT NULL,
    close DOUBLE NOT NULL,
    adj_close DOUBLE NOT NULL,
    volume BIGINT NOT NULL,
    snapshot_id VARCHAR NOT NULL,
    sealed_at VARCHAR NOT NULL,
    PRIMARY KEY (ticker, session)
);

-- The return of a session, from two adjusted closes in the one payload that
-- first held that session. This is what the index chains. The vendor rescales
-- adjusted history at each dividend or split, so bars.adj_close from two pulls
-- can sit on different bases. A return from one pull cannot.
CREATE TABLE returns (
    ticker VARCHAR NOT NULL,
    session DATE NOT NULL,
    prev_session DATE NOT NULL,
    ret DOUBLE NOT NULL,
    snapshot_id VARCHAR NOT NULL,
    sealed_at VARCHAR NOT NULL,
    PRIMARY KEY (ticker, session)
);

-- Level chained from the sealed returns, anchored at each ticker's first
-- sealed adjusted close. Filled by the same function the report uses.
CREATE TABLE tr_level (
    ticker VARCHAR NOT NULL,
    session DATE NOT NULL,
    level DOUBLE NOT NULL,
    PRIMARY KEY (ticker, session)
);

-- Regular-session 15-minute bars, raw prints (not dividend-adjusted). stamp is
-- the bar start in UTC, bar_time the same instant in New York, session the New
-- York date. The vendor keeps these for about 60 days. The ledger keeps them.
CREATE TABLE intraday (
    ticker VARCHAR NOT NULL,
    session DATE NOT NULL,
    bar_time VARCHAR NOT NULL,
    stamp VARCHAR NOT NULL,
    open DOUBLE NOT NULL,
    high DOUBLE NOT NULL,
    low DOUBLE NOT NULL,
    close DOUBLE NOT NULL,
    volume BIGINT NOT NULL,
    snapshot_id VARCHAR NOT NULL,
    sealed_at VARCHAR NOT NULL,
    PRIMARY KEY (ticker, stamp)
);

CREATE TABLE yields (
    series VARCHAR NOT NULL,
    session DATE NOT NULL,
    value DOUBLE NOT NULL,
    snapshot_id VARCHAR NOT NULL,
    sealed_at VARCHAR NOT NULL,
    PRIMARY KEY (series, session)
);

CREATE TABLE fear (
    session DATE PRIMARY KEY,
    score DOUBLE NOT NULL,
    rating VARCHAR NOT NULL,
    snapshot_id VARCHAR NOT NULL,
    sealed_at VARCHAR NOT NULL
);

CREATE TABLE fear_components (
    component VARCHAR NOT NULL,
    session DATE NOT NULL,
    value DOUBLE NOT NULL,
    rating VARCHAR NOT NULL,
    snapshot_id VARCHAR NOT NULL,
    sealed_at VARCHAR NOT NULL,
    PRIMARY KEY (component, session)
);

CREATE TABLE revisions (
    kind VARCHAR NOT NULL,
    key VARCHAR NOT NULL,
    session DATE NOT NULL,
    field VARCHAR NOT NULL,
    sealed_value VARCHAR NOT NULL,
    vendor_value VARCHAR NOT NULL,
    snapshot_id VARCHAR NOT NULL,
    observed_at VARCHAR NOT NULL
);

CREATE TABLE index_daily (
    session DATE PRIMARY KEY,
    level DOUBLE NOT NULL,
    ret DOUBLE,
    n_names INTEGER NOT NULL,
    hhi DOUBLE NOT NULL
);

CREATE TABLE index_weight (
    session DATE NOT NULL,
    ticker VARCHAR NOT NULL,
    weight DOUBLE NOT NULL,
    PRIMARY KEY (session, ticker)
);

-- Sleeve levels use the same equal-weight function as the index.
-- A sleeve with no sealed bar is absent.
CREATE TABLE sleeve_daily (
    sleeve VARCHAR NOT NULL,
    session DATE NOT NULL,
    level DOUBLE NOT NULL,
    ret DOUBLE,
    n_names INTEGER NOT NULL,
    PRIMARY KEY (sleeve, session)
);

-- Derived, not sealed: the explosive-growth test that bubble analyze writes to
-- results/explosive_daily.csv and results/explosive_episodes.csv. Empty until analyze
-- has run. Series INDEX is the index. See docs/methodology.md, section 5c.
CREATE TABLE explosive (
    series VARCHAR NOT NULL,
    session DATE NOT NULL,
    bsadf DOUBLE,
    cv95 DOUBLE,
    PRIMARY KEY (series, session)
);

CREATE TABLE explosive_episodes (
    series VARCHAR NOT NULL,
    first_session DATE NOT NULL,
    last_session DATE NOT NULL,
    sessions INTEGER NOT NULL,
    ongoing BOOLEAN NOT NULL,
    direction VARCHAR NOT NULL,
    peak_session DATE NOT NULL,
    peak_bsadf DOUBLE NOT NULL,
    ret DOUBLE,
    PRIMARY KEY (series, first_session)
);

-- Sealed: one value as one SEC filing reported it. days is the length of the period,
-- and 0 for a point-in-time value such as shares outstanding, whose period_start is null.
CREATE TABLE facts (
    ticker VARCHAR NOT NULL,
    taxonomy VARCHAR NOT NULL,
    tag VARCHAR NOT NULL,
    unit VARCHAR NOT NULL,
    period_start DATE,
    period_end DATE NOT NULL,
    days INTEGER NOT NULL,
    accn VARCHAR NOT NULL,
    value DOUBLE NOT NULL,
    form VARCHAR,
    filed DATE NOT NULL,
    fy VARCHAR,
    fp VARCHAR,
    snapshot_id VARCHAR NOT NULL,
    sealed_at VARCHAR NOT NULL,
    PRIMARY KEY (ticker, taxonomy, tag, unit, period_end, days, accn)
);

-- Sealed: numerator new shares for every denominator old ones, from that session.
CREATE TABLE splits (
    ticker VARCHAR NOT NULL,
    session DATE NOT NULL,
    numerator DOUBLE NOT NULL,
    denominator DOUBLE NOT NULL,
    snapshot_id VARCHAR NOT NULL,
    sealed_at VARCHAR NOT NULL,
    PRIMARY KEY (ticker, session)
);

-- Derived, not sealed: written by bubble analyze once SEC facts are sealed. Dollars,
-- from filings made before the session. See docs/methodology.md, section 5d.
CREATE TABLE valuation (
    ticker VARCHAR NOT NULL,
    session DATE NOT NULL,
    market_cap DOUBLE NOT NULL,
    price_to_sales DOUBLE,
    price_to_earnings DOUBLE,
    PRIMARY KEY (ticker, session)
);

CREATE TABLE valuation_group (
    session DATE PRIMARY KEY,
    names INTEGER,
    market_cap DOUBLE,
    revenue DOUBLE,
    net_income DOUBLE,
    buyer_capex DOUBLE,
    cap_weighted_level DOUBLE
);
