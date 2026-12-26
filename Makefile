.PHONY: install seed api dashboard worker beat mcp test lint evals up down graph

install:
	pip install -r requirements-dev.txt

seed:
	python -m app.db.seed --reset

api:
	uvicorn app.api.main:app --reload --port 8000

dashboard:
	streamlit run app/dashboard/streamlit_app.py

worker:
	celery -A app.worker.celery_app worker -l info

beat:
	celery -A app.worker.celery_app beat -l info

mcp:
	python -m app.mcp_servers.zoho_server --http --port 8101 & \
	python -m app.mcp_servers.whatsapp_server --http --port 8102 & \
	python -m app.mcp_servers.email_server --http --port 8103

test:
	pytest

lint:
	ruff check .

evals:
	python -m evals.run_evals

graph:
	python -c "from app.agents.graph import mermaid; print(mermaid())"

up:
	docker compose up --build

down:
	docker compose down
