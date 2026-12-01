.PHONY: app-types app-setup app-check app-web app-e2e setup check test secrets schemas lint licenses sbom hooks doctor port-layout port-fixtures port-delta golden golden-replay parity inventory docker-test docker-build compose-secrets compose-config compose-up compose-app-up compose-golden compose-down migrate

# A git checkout of AI-film-studio, only if you have one: its folder was removed (ADR-0052). Empty = the baseline snapshot
# kept in this repo (docs/port/source-<BASELINE>.tar.gz) for port-fixtures / inventory; delta, golden record, migrate
# need a checkout and say so.
PORT_SOURCE ?=
INVENTORY := docs/port/BASELINE-INVENTORY.md
IMAGE ?= duti/app

setup:
	uv sync --group agent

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

check: test schemas secrets lint licenses app-check

# --- App Expo apps/app (ADR-0010, ADR-0034, PLAN U0). Node >= 20 only for this folder.
APP := apps/app

# TypeScript types from the contracts (schemas/, libs/contracts/messages/, request bodies of the bff); tests check it
app-types:
	uv run python tools/app_types.py

# First install downloads the Expo toolchain (hundreds of MB) → run it yourself (AGENTS.md rule 3).
# No lockfile yet: npm install + align versions to the Expo SDK, then commit apps/app/package-lock.json.
app-setup:
	@if [ -f $(APP)/package-lock.json ]; then cd $(APP) && npm ci; else cd $(APP) && npm install && npx expo install --fix; fi

app-check:
	@if [ ! -d $(APP)/node_modules ]; then echo "apps/app chưa cài: chạy make app-setup (người dùng chạy, lần đầu tải nhiều)"; exit 1; fi
	cd $(APP) && npm run check
	cd $(APP) && npm audit --omit=dev --audit-level=high

# Web export (output "static") → apps/app/dist, served at /ui/ when DUTI_UI_APP=expo (old UI stays at /ui-legacy/)
app-web:
	cd $(APP) && npm run export:web

# Web E2E (Playwright, SPEC P-8): the export of app-web on the real gateway with throw-away data
# (tools/app_e2e_server.py). Not in `check`: needs a fresh `make app-web` + Chromium (npx playwright install chromium).
app-e2e:
	@if [ ! -d $(APP)/node_modules/@playwright/test ]; then echo "Chưa cài Playwright: cd apps/app && npm i -D @playwright/test && npx playwright install chromium (người dùng chạy)"; exit 1; fi
	@if [ ! -f $(APP)/dist/index.html ]; then echo "Chưa dựng bản web: make app-web"; exit 1; fi
	cd $(APP) && npx playwright test $(ARGS)

# Data of AI-film-studio → here (PLAN G7.1, ADR-0042): dry-run by default; APPLY=1 copies (GBs: the person runs it)
migrate:
	uv run python tools/migrate.py $(PORT_SOURCE) $(if $(APPLY),--apply,)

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

# A delta of the source (ADR-0033): report by default; APPLY=1 writes the clean static files, DELETE=1 also removes
#   make port-delta TO=<commit> [FROM=aa7dd88] [APPLY=1] [DELETE=1]
port-delta:
	uv run python tools/port/delta.py $(PORT_SOURCE) --to $(TO) $(if $(FROM),--from $(FROM),) $(if $(APPLY),--apply,) $(if $(DELETE),--allow-delete,)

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

# `docker compose up` alone starts everything (ADR-0037): the `init` container makes the local secrets in a volume.
# compose-secrets: the older .compose/ files (ADR-0015 §2), no longer read by compose.yaml.
compose-secrets:
	uv run python tools/compose_secrets.py

compose-config:
	docker compose config --quiet

# ADR-0044: + compose.gpu.yaml when the machine has an NVIDIA card, + compose.localai.yaml when local-ai-agent is
# checked out, + compose.claude.yaml when Claude Code is logged in here (ADR-0066), + the WSL bridge on native Docker Engine (tools/compose_files.py; COMPOSE_FILE in .env wins)
compose-up:
	docker compose $$(uv run python tools/compose_files.py) up -d --build
	uv run python tools/compose_ports.py --app

compose-app-up: compose-up

compose-golden:
	uv run python tools/compose_golden.py

compose-down:
	docker compose $$(uv run python tools/compose_files.py) down
