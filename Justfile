set shell := ["bash", "-c"]
set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]
set dotenv-load := true
# The guards below fail only in the recipes that use them
set lazy := true

app-dir := "app"
bot-dir := "bot"

# `DEV` from .env, parsed like pydantic does. In development mode the bot connects to localhost,
# so it runs on the host (`just dev`), not in Docker (`just up`)
dev-mode := if lowercase(env("DEV", "false")) =~ '^(1|true|yes|on)$' { "true" } else { "false" }
docker-bot-guard := if dev-mode == "true" { error("DEV=True in .env: the bot connects to localhost and can't run in Docker. Use `just dev`, or set DEV=False") } else { "" }
host-bot-guard := if dev-mode == "true" { "" } else { error("DEV=False in .env: the bot connects to PSQL_HOST/REDIS_HOST, which only resolve inside Docker. Use `just up`, or set DEV=True") }

# Deploy order: `migrations` runs `alembic upgrade head` once the database is healthy, then the
# bot is (re)created. A failed migration stops the recipe before the bot is touched: `up`
# replaces the bot container before it waits for its `migrations` dependency, so the
# `depends_on` in docker-compose.yml alone would leave no bot running.
# `run --rm` removes the migrations container; `--no-deps` keeps `up` from running them again
# (and leaving an exited container): the databases are already up, started by `run`.
[windows]
up:
    {{ docker-bot-guard }}
    docker compose \
      --env-file .env \
      --file docker-compose.yml \
      run \
      --rm \
      --build \
      migrations

    docker compose \
      --env-file .env \
      --file docker-compose.yml \
      up \
      -d \
      --build \
      --no-deps \
      --timeout 60 \
      bot

# Migrations run before the bot: see the comment above the Windows `up`.
[unix]
up:
    {{ docker-bot-guard }}
    docker compose \
      --env-file .env \
      --file docker-compose.yml \
      build \
      --build-arg USER_ID=$(id -u) \
      --build-arg GROUP_ID=$(id -g) \
      --build-arg USER_NAME=$(whoami) \
      bot migrations

    docker compose \
      --env-file .env \
      --file docker-compose.yml \
      run \
      --rm \
      migrations

    docker compose \
      --env-file .env \
      --file docker-compose.yml \
      up \
      -d \
      --no-deps \
      --timeout 60 \
      bot

# Development mode: databases and migrations in Docker, the bot on the host
[working-directory("app/bot")]
dev: _require-dev-mode up-db (upgrade-revision "head")
    uv run --env-file ../../.env python main.py

# Fails before `dev` starts anything in Docker
[private]
_require-dev-mode:
    {{ host-bot-guard }}

[windows]
up-db:
    docker compose \
      --env-file .env \
      --file docker-compose.yml \
      up \
      -d \
      --build \
      --timeout 60 \
      database redis

[unix]
up-db:
    docker compose \
      --env-file .env \
      --file docker-compose.yml \
      build \
      --build-arg USER_ID=$(id -u) \
      --build-arg GROUP_ID=$(id -g) \
      --build-arg USER_NAME=$(whoami) \
      database redis

    docker compose \
      --env-file .env \
      --file docker-compose.yml \
      up \
      -d \
      --timeout 60 \
      database redis

[windows]
build:
    docker compose \
      --env-file .env \
      --file docker-compose.yml \
      build \
      bot migrations

[unix]
build:
    docker compose \
      --env-file .env \
      --file docker-compose.yml \
      build \
      --build-arg USER_ID=$(id -u) \
      --build-arg GROUP_ID=$(id -g) \
      --build-arg USER_NAME=$(whoami) \
      bot migrations

down:
    docker compose \
      --env-file .env \
      --file docker-compose.yml \
      down \
      --timeout 60

pull:
    git pull origin master
    git submodule update --init --recursive

extract-locales:
    uv run ftl extract

stub:
    uv run ftl stub
    uv run ruff check {{ app-dir }}/{{ bot-dir }}/stub.pyi --fix --unsafe-fixes
    uv run ruff format {{ app-dir }}/{{ bot-dir }}/stub.pyi

ftl-check:
    uv run ftl check

lint:
    echo "Running ruff..."
    uv run ruff check {{ app-dir }} tests

format:
    echo "Running ruff check with --fix..."
    uv run ruff check {{ app-dir }} tests --fix --unsafe-fixes

    echo "Running ruff..."
    uv run ruff format {{ app-dir }} tests

mypy:
    echo "Running MyPy..."
    uv run mypy \
    --explicit-package-bases \
    --num-workers 8 \
    --native-parser \
    {{ app-dir }}/{{ bot-dir }} tests

outdated:
    uv tree --universal --outdated --depth 2

sync:
    uv lock --upgrade
    uv sync

# Unit tests only: PostgreSQL/Redis integration tests are skipped
test *args:
    uv run pytest {{ args }}

# All tests on the dev stack (`.env`, database and redis are brought up first)
[unix]
test-integration *args: up-db
    RUN_INTEGRATION=1 uv run --env-file .env pytest {{ args }}

# All tests on the dev stack (`.env`, database and redis are brought up first)
[windows]
test-integration *args: up-db
    $env:RUN_INTEGRATION = '1'; uv run --env-file .env pytest {{ args }}

create-revision message: build
    docker compose \
        --env-file .env \
        --file docker-compose.yml \
        run \
        --rm \
        migrations \
        bash -c ".venv/bin/alembic --config alembic.ini revision --autogenerate -m '{{ message }}'"

upgrade-revision revision: build
    docker compose \
        --env-file .env \
        --file docker-compose.yml \
        run \
        --rm \
        migrations \
        bash -c ".venv/bin/alembic --config alembic.ini upgrade {{ revision }}"

downgrade-revision revision: build
    docker compose \
        --env-file .env \
        --file docker-compose.yml \
        run \
        --rm \
        migrations \
        bash -c ".venv/bin/alembic --config alembic.ini downgrade {{ revision }}"

current-revision: build
    docker compose \
        --env-file .env \
        --file docker-compose.yml \
        run \
        --rm \
        migrations \
        bash -c ".venv/bin/alembic --config alembic.ini current"

create-init-revision: build
    docker compose \
        --env-file .env \
        --file docker-compose.yml \
        run \
        --rm \
        migrations \
        bash -c ".venv/bin/alembic --config alembic.ini revision --autogenerate -m 'Initial' --rev-id 000000000000"
