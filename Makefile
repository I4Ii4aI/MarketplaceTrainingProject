.PHONY: up down migrate revision seed test lint fmt run

up:
	docker compose up -d postgres redis

down:
	docker compose down

migrate:
	alembic upgrade head

revision:
	alembic revision --autogenerate -m "$(m)"

seed:
	python -m app.db.seed

run:
	uvicorn main:app --reload

test:
	pytest -v

lint:
	ruff check .
	mypy app

fmt:
	ruff format .
	ruff check --fix .