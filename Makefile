# Snapshot the vendors, seal the first print of each session, and write the report.
# make check does not touch the network.

PY := uv run python -m bubble.pipeline
export MPLBACKEND := Agg

.PHONY: all check test lint snapshot sec seal analyze verify sql

all: ## pull, seal, analyze, verify
	$(PY) all

snapshot: ## download one snapshot
	$(PY) snapshot

sec: ## pull SEC EDGAR facts now and seal them (needs BUBBLE_SEC_CONTACT)
	$(PY) sec

seal: ## fold the newest snapshot into the ledger
	$(PY) seal

analyze: ## write results/ from the ledger
	$(PY) analyze

verify: ## check ledger file hashes
	$(PY) verify

sql: ## rebuild the DuckDB database, results/sql.md, and results/exploration.md
	$(PY) sql

check: lint test ## ruff and the test suite

test: ## tests on synthetic payloads
	uv run pytest

lint: ## ruff
	uv run ruff check src tests
