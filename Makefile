.PHONY: setup check test secrets parity inventory docker-test docker-build compose-secrets compose-config compose-up compose-down

PORT_SOURCE ?= ../ai-workspace/projects/AI-film-studio
INVENTORY := docs/port/BASELINE-INVENTORY.md
IMAGE ?= duti/app

setup:
	uv sync

test:
	uv run pytest -q

secrets:
	uv run python tools/secret_scan.py

check: test secrets

# Port progress vs AI-film-studio. STRICT=1 fails unless every item is done (SPEC P-1).
parity:
	uv run python tools/parity/check.py $(INVENTORY) $(if $(STRICT),--strict,)

# Regenerate the inventory from the baseline commit of docs/port/BASELINE.md (keeps IDs and filled cells).
inventory:
	uv run python tools/parity/inventory.py $(PORT_SOURCE) $(INVENTORY)

# --- Docker (ADR-0015). Builds pull base images: the first run takes minutes → run them yourself (AGENTS.md rule 3).
docker-test:
	docker build --target test -t $(IMAGE):test .

docker-build:
	docker build --target runtime -t $(IMAGE):local .

# Random password for the local compose stack only, written to .compose/ (gitignored + dockerignored).
compose-secrets:
	uv run python tools/compose_secrets.py

compose-config: compose-secrets
	docker compose config --quiet

compose-up: compose-secrets
	docker compose up -d temporal postgres s3
	uv run python tools/compose_ports.py

compose-down:
	docker compose down
