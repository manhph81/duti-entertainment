.PHONY: setup check test secrets schemas lint licenses sbom hooks doctor port-layout port-fixtures golden golden-replay parity inventory docker-test docker-build compose-secrets compose-config compose-up compose-app-up compose-golden compose-down

PORT_SOURCE ?= ../ai-workspace/projects/AI-film-studio
INVENTORY := docs/port/BASELINE-INVENTORY.md
IMAGE ?= duti/app

setup:
	uv sync

test:
	uv run pytest -q

secrets:
	uv run python tools/secret_scan.py

schemas:
	uv run python -m libs.contracts.schemas --check-all

# Same as `make doctor` of AI-film-studio (studio/platform.py → libs/platform/platform.py, ADR-0016).
doctor:
	uv run python -m libs.platform.platform

# Service boundaries (AGENTS.md rule 6): .importlinter, baseline of the G2 copy that G3.2 shrinks to 0
lint:
	uv run lint-imports

licenses:
	uv run python tools/sbom.py

sbom:
	uv run python tools/sbom.py --sbom

hooks:
	git config core.hooksPath .githooks
	chmod +x .githooks/pre-commit

check: test schemas secrets lint licenses

# Port progress vs AI-film-studio. STRICT=1 fails unless every item is done (SPEC P-1).
parity:
	uv run python tools/parity/check.py $(INVENTORY) $(if $(STRICT),--strict,)

# Copy studio/ + gateway/ + tests/ of the baseline into services/ + libs/ and rewrite imports (ADR-0016). Overwrites!
# Refused since G3 changed services/ libs/ (ADR-0018). A new clone only needs the fixtures: make port-fixtures
port-layout:
	python3 tools/port/layout.py $(PORT_SOURCE) --clean

# What git does not keep (job 0001 → tests/golden/0001, character pictures): safe on a new clone / another machine
port-fixtures:
	python3 tools/port/layout.py $(PORT_SOURCE) --fixtures

# G0.3 golden (P-2 + LINE replies + task argv): record on the source at the baseline (sandbox, nothing written to
# either repo) · replay on this repo. The golden is not in git (job 0001 content): record it once per machine.
golden:
	uv run python tools/parity/golden_api.py record $(PORT_SOURCE)

golden-replay:
	uv run python tools/parity/golden_api.py replay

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

compose-app-up: compose-secrets
	docker compose --profile app up -d
	uv run python tools/compose_ports.py --app

compose-golden:
	uv run python tools/compose_golden.py

compose-down:
	docker compose --profile app down
