.PHONY: build api-up api-down test

build:
	docker compose build
	docker build -t keychest-cli:latest ./cli

api-up:
	docker compose up -d --build

api-down:
	docker compose down

test:
	python3 -m unittest discover -s tests -v
