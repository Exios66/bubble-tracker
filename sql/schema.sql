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
    reason VARCHAR NOT NULL,
    -- For a company that joined or left the index after the ledger began.
    index_from DATE,
    index_until DATE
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

-- Cash dividends per share by ex-dividend session, from the pull that first listed
-- each. When that pull is later than the one that sealed the return, the return lacks
-- the dividend and tr_level adds it.
CREATE TABLE dividends (
    ticker VARCHAR NOT NULL,
    session DATE NOT NULL,
    amount DOUBLE NOT NULL,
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
