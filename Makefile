.PHONY: setup test lint demo pipeline dashboard

setup:
	uv venv --python 3.12
	uv pip install -r requirements.txt

test:
	uv run pytest -q

lint:
	uv run ruff check src/flowmetrics tests app.py

demo:
	PYTHONPATH=src uv run python -m flowmetrics.cli --sample

pipeline:
	uv run python src/generate_data.py
	uv run python src/run_analysis.py
	uv run python src/staffing_forecast.py

dashboard:
	uv run streamlit run app.py
