.PHONY: setup extract load transform analyse figures test lint all bigquery
export PYTHONPATH := src

setup:            ## Install everything into the active virtual environment
	pip install -r requirements-dev.txt
	pip install -e . --no-deps
extract:          ## Download both sources into data/raw
	python -m pss.extract_journey
	python -m pss.extract_abs
load:             ## Load raw files into DuckDB
	python -m pss.load --target duckdb
transform:        ## Build and test the dbt models
	cd dbt && dbt build --profiles-dir .
analyse:          ## Score, traits, segments, response model, dashboard tables
	python -m pss.score
	python -m pss.traits
	python -m pss.segments
	python -m pss.response_model
	python -m pss.export
	python -m pss.tableau
figures:
	python -m pss.figures
test:
	pytest -q
lint:
	ruff check src tests
all: extract load transform analyse figures test
bigquery:         ## The same steps on Google Cloud (needs .env, see docs/google_cloud.md)
	python -m pss.extract_journey
	python -m pss.extract_abs
	python -m pss.load --target bigquery
	cd dbt && PSS_TARGET=bigquery dbt build --profiles-dir .
	PSS_TARGET=bigquery $(MAKE) analyse
