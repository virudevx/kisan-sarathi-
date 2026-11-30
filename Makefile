.PHONY: up down logs test migrate lint

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f

test:
	cd backend && pytest -v

migrate:
	cd backend && alembic upgrade head

lint:
	cd backend && ruff check .
