# Snapshot the vendors, seal the first print of each session, and write the report.
# Only `make all` and `make snapshot` touch the network.

PY := uv run python -m bubble.pipeline
export MPLBACKEND := Agg

.PHONY: all check test lint snapshot seal analyze verify replay sql

all: ## pull, seal, analyze, verify
	$(PY) all

snapshot: ## download one snapshot
	$(PY) snapshot

seal: ## fold the newest snapshot into the ledger
	$(PY) seal

analyze: ## write results/ from the ledger
	$(PY) analyze

verify: ## check ledger file hashes
	$(PY) verify

replay: ## verify, then reseal every snapshot from its raw files and compare
	$(PY) verify --replay

sql: ## rebuild the DuckDB database, results/sql.md, and results/exploration.md
	$(PY) sql

check: lint test ## ruff and the test suite

test: ## tests on synthetic payloads
	uv run pytest

lint: ## ruff
	uv run ruff check src tests
