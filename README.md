# aiogram-template

This is a template for creating Telegram bots using the aiogram library.

#### ❗️ Read [HELP.md](HELP.md) if something is unclear ❗️

### Template uses:

* Python 3.15
* aiogram 3
* SQLAlchemy 2.1 + Alembic
* PostgreSQL 19
* Redis 8
* Caddy Server
* Docker
* i18n (Project Fluent)
* uv, ruff, mypy, pytest

***

## Installation

### Step 1: Clone the repository

```shell
git clone https://github.com/andrew000/aiogram-template.git
cd aiogram-template
```

### Step 2: Install dependencies

1. Install [JUST](https://just.systems/man/en/introduction.html) to manage project commands.
2. Install [UV](https://docs.astral.sh/uv/) to manage your project.

```shell
# Create virtual environment using UV
uv venv --python=3.15

# Install dependencies (all groups: dev, lint, test)
uv sync
```

`just sync` does the same, but upgrades `uv.lock` to the latest allowed versions first.

### Step 3: Create `.env` file

Create a `.env` file in the root of the project and fill it with the necessary data.

```shell
cp .env.example .env
```

### Step 4: Deploy project

```shell
just up
```

`just up` builds the images, applies migrations and only then (re)creates the bot. A failed
migration stops the command before the running bot is touched.

### Step 5: Bot is ready and running

Bot is ready to use. You can check the logs using the following command:

```shell
docker compose logs -f
```

### Development mode

With `DEV=True` the bot connects to PostgreSQL and Redis on `localhost`, so it runs on your machine
while the databases run in Docker. Migrations still run in their container.

```shell
just dev
```

`just dev` starts the databases, applies migrations and runs the bot on the host. `just up`
refuses to start with `DEV=True` (the bot in Docker could not reach `localhost`), and `just dev`
refuses with `DEV=False`.

In development mode the bot also logs every SQL query.

***

## Explanation

### Project structure

The project structure is as follows:

```
AIOGRAM-TEMPLATE
├───app (main application)
│   ├───bot (bot)
│   │   ├───errors (error handlers)
│   │   ├───filters (custom filters)
│   │   ├───handlers (event handlers)
│   │   ├───locales (localization files)
│   │   ├───main.py (bot entrypoint)
│   │   ├───middlewares (event middlewares)
│   │   ├───pyproject.toml (bot workspace configuration)
│   │   ├───settings.py (bot settings)
│   │   ├───storages (database storages)
│   │   │   ├───psql (SQLAlchemy models)
│   │   │   ├───redis (Redis cache models)
│   │   │   ├───repositories (data access: users, chats)
│   │   │   └───uow.py (unit of work)
│   │   └───utils (utility functions)
│   ├───migrations (alembic migrations)
│   │   ├───alembic.ini (alembic configuration)
│   │   ├───env.py (alembic environment)
│   │   ├───pyproject.toml (alembic workspace configuration)
│   │   └───versions (migration files)
├───caddy (Caddy web server)
├───psql (PostgreSQL database)
│   ├───data (database data)
│   └───db-init-script (database initialization script)
├───redis (Redis database)
│   └───data (redis data)
├───tests (pytest tests, integration tests in tests/integration)
├───pyproject.toml (project configuration)
├───docker-compose.yml (docker-compose configuration)
├───.env.example (example environment file)
├───.pre-commit-config.yaml (pre-commit configuration)
└───Justfile (just commands)
```

The bot is located in the `app/bot` directory. The bot is divided into modules, each of which is
responsible for a specific functionality. `handlers` are responsible for processing events,
`middlewares` for preprocessing events, `storages` for declaring models and working with the
database, `locales` for localization, `filters` for own filters, `errors` for error handling.

### Working with the database

Handlers and middlewares get `uow_factory` and open a unit of work for each piece of work:

```python
async with uow_factory() as uow:
    user, user_settings = await uow.users.get_or_create(event.from_user, event.chat)
    await uow.users.set_language(user.id, "uk")
```

* One unit of work is one session and one transaction. It commits on exit and rolls back on an
  exception.
* Repositories (`uow.users`, `uow.chats`) never commit by themselves.
* Redis cache is updated by `after_commit` hooks, so a rolled back transaction never leaves a stale
  cache.
* Call Telegram before or after the block, not inside: a slow request would hold the transaction
  and its row locks.

### Logging

The bot logs to stdout through the standard `logging` module.

* While an update is handled, every line carries its context:
  `[update_id=1 event_type=message user_id=2 chat_id=3]`.
* The bot token, webhook secret and database passwords are replaced with `<secret>` in every line,
  tracebacks included.

### Tests

Unit tests need nothing but the dependencies:

```shell
just test
```

Integration tests run against PostgreSQL and Redis of the dev stack (`DEV=True`). The command
starts the databases; apply migrations first. Each test uses its own ids and cleans up after
itself.

```shell
just upgrade-revision head
just test-integration
```

To test a handler, call it directly with the fakes from `tests/helpers.py`: no dispatcher, no
Telegram. Examples are in `tests/test_handlers.py`, and in
`tests/integration/test_language_settings.py` for a handler that writes to the database.

```python
msg = make_message(text="/start")
await start_cmd(msg, make_i18n(), make_redis())
msg.answer.assert_awaited_once()
```

### CI

`.github/workflows/ci.yml` runs on every push to `master` and on pull requests:

* ruff, mypy, `ftl check` and unit tests, without `.env`;
* the dev stack from `.env.example`: both Docker images, migrations and integration tests.

### Health check

The bot answers `GET http://127.0.0.1:8081/health` inside its container: 200 if PostgreSQL and
Redis respond, 503 otherwise. Docker uses it for the container's health status
(`docker compose ps`). The port is not published.

### Migrations

Migration files are located in the `app/migrations` directory.

❗️ It is recommended to create migrations files before you push your code to the repository.

❗️ Always check your migrations before apply them to the production database.

To create initial migration, check if your models imported in the
`app/bot/storages/psql/__init__.py` file and run the
following command:

```shell
just create-init-revision
```

To apply `head` migration, run the following command:

```shell
just upgrade-revision head
```

To apply specific migration, run the following command:

```shell
just upgrade-revision <revision_id>
```

`revision_id` - id of the migration in the `app/migrations/versions` directory. Initial migration id
is
`000000000000`.

To check current migration `revision_id` in the database, run the following command:

```shell
just current-revision
```

### Localization

The Bot supports localization. Localization files are located in the `app/bot/locales` directory.
The bot uses the
`aiogram-i18n` library for localization and `FTL-Extract` for extracting FTL-keys from the code.

To extract FTL-keys from the code, run the following command:

```shell
just extract-locales
```

After extracting FTL-keys, you can find new directories and files in the `app/bot/locales`
directory. To add or remove locales for extraction, edit `languages` in
`[tool.ftl-extract.extract]` of `pyproject.toml`. `just ftl-check` checks the translations.

I recommend to make a submodule from `app/bot/locales` directory. It will allow you to control
locales versions and
publish them (without code exposing) for translations help by other people.

### Pre-commit

The project uses pre-commit hooks. To install pre-commit hooks, run the following command:

```shell
uv run pre-commit install
```

### Docker

The project uses Docker for deployment. To build and run the bot in Docker, run the following
command:

```shell
just up
```

Yes, little command to run large project. It will build the images, apply migrations and run the
bot, PostgreSQL and Redis containers (and Caddy, if enabled).

To gracefully stop the bot and remove containers, run the following command:

```shell
just down
```

### Caddy

The project uses Caddy as a web server. Caddy can automatically get and renew SSL certificates. To
configure Caddy, edit
the `Caddyfile` file in the `caddy` directory. `public` directory is used to store static files.

By default, Caddy is disabled in the `docker-compose.yml` file. To enable Caddy, uncomment the
`caddy` service in the
`docker-compose.yml` file.

### Webhooks

Bot may use webhooks. To enable webhooks, set `WEBHOOKS` environment variable to `True` in the
`.env` file. Also, set `WEBHOOK_URL` and `WEBHOOK_SECRET_TOKEN` environment variables: they are
required only in webhook mode and may stay empty for polling.

Don't forget to uncomment the `caddy` service in the `docker-compose.yml` file.
