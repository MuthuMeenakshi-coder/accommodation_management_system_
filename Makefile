.PHONY: up down build logs ps test migrate seed psql clean

up:
	docker compose up -d --build

down:
	docker compose down

build:
	docker compose build

logs:
	docker compose logs -f backend frontend db

ps:
	docker compose ps

test:
	docker compose exec -T backend python -m pytest -q

migrate:
	docker compose exec -T backend alembic upgrade head

seed:
	docker compose exec -T backend python scripts/seed.py

psql:
	docker compose exec -T db psql -U $${POSTGRES_USER:-accommodation_user} -d accommodation_db

clean:
	docker compose down -v
