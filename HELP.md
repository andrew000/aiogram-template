# Helpful information

### In this file, you can find answers to frequently asked questions and useful commands.

***

<details>
    <summary><b>💬 Useful commands</b></summary>

#### Update Dependencies

First, run `just outdated` to check for outdated dependencies. Then, edit the pinned versions in
`pyproject.toml` (`[project.dependencies]` and `[dependency-groups]`) and run `just sync`: it
upgrades `uv.lock` and installs everything.

```shell
just outdated

# Edit pyproject.toml

just sync
```

Keep `ruff` in `pyproject.toml` and `rev` of the ruff hook in `.pre-commit-config.yaml` on the
same version.

#### Check Dependencies Updates

```shell
just outdated
```

#### Linting

```shell
just lint
```

#### MyPy

```shell
just mypy
```

#### Formatting

```shell
just format
```

#### Tests

```shell
# Unit tests
just test

# Unit and integration tests, against PostgreSQL and Redis of the dev stack
just test-integration
```

#### Locales

```shell
# Extract FTL keys from the code
just extract-locales

# Regenerate app/bot/stub.pyi (type hints for i18n keys)
just stub

# Check translations: missing keys, untranslated strings, wrong variables
just ftl-check
```

</details>

***

<details>
  <summary>💢 The term 'just' is not recognized as the name of a cmdlet, function, script file, or operable program.</summary>

#### ⚠️ You, as developer, **MUST** have `just` installed on your system to use `Justfile` commands.

#### Installation: https://just.systems/man/en/introduction.html

</details>

***

<details>
    <summary>❓ How to install UV?</summary>

#### [Windows] Answer:

1. Open PowerShell
2. Install UV using the following command:
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```
3. Restart PowerShell to apply changes.
4. Verify the installation by running:
   ```powershell
   uv --version
   ```

#### [Linux] Answer:

1. Open your terminal.
2. Install UV using the following command:
   ```bash
    curl -LsSf https://astral.sh/uv/install.sh | sh
    ```
3. Restart your terminal to apply changes.
4. Verify the installation by running:
   ```bash
   uv --version
   ```

</details>

***

<details>
    <summary>❓ How to install Docker?</summary>

#### [Windows] Answer:

1. Download Docker Desktop from the official Docker
   website: https://www.docker.com/products/docker-desktop
2. Run the installer and follow the on-screen instructions.
3. After installation, Docker Desktop should start automatically. If not, you can start it from the
   Start menu.
4. Verify the installation by opening PowerShell and running:
   ```powershell
   docker --version
   ```
5. You may need to log in to Docker Desktop with your Docker Hub account or create a new one.
6. Ensure that WSL 2 is enabled on your system for better performance.
7. Restart your computer if prompted.

#### [Linux] Answer:

1. Open https://docs.docker.com/engine/install
2. Follow the instructions for your specific Linux distribution.
3. After installation, you may need to start the Docker service:
   ```bash
   sudo systemctl start docker
   ```
4. Enable Docker to start on boot:
   ```bash
   sudo systemctl enable --now docker
   ```
5. Verify the installation by running:
   ```bash
   docker --version
   ```

</details>

***

<details>
    <summary>❓ Why PyCharm marks import with red color?</summary>

I use "unique" project structure, where app directory contains code, but root directory contains
configuration files.

In PyCharm, right-click on the bot directory and select Mark Directory as -> Sources Root. Also,
unmark project root
directory Unmark as Sources Root. This will fix the problem.

![image](https://github.com/user-attachments/assets/f4acbd42-f4e7-4e1b-9e16-a40db71ac672)

![image](https://github.com/user-attachments/assets/01f4f030-46e0-4267-a5bc-4b05ae0b9015)

![image](https://github.com/user-attachments/assets/f2e02548-173b-4be6-944f-623ff7dc2207)

</details>

***

<details>
    <summary>❓ Why `lazy from ... import ...`?</summary>

Python 3.15 lazy imports (PEP 810) replace `if TYPE_CHECKING:` blocks: a module imported only for
type hints is loaded on first use, if ever. Ruff keeps them sorted together with the other imports.
</details>

***

<details>
    <summary>❓ Why not use aiogram-cli?</summary>

It's a good library, but I prefer to use my own code 🤷‍♂️
</details>

***

<details>
    <summary>❓ How to properly set up .env file?</summary>

1. After cloning the repository, navigate to the project root.
2. Copy the example file based on your development environment:
    - For local: `cp .env.example .env`

3. Open the new `.env` file in a text editor.
4. Fill in the required variables:
    - `DEV`: Set to `True` for development environment, `False` for production. If set to `True`,
      the bot connects to `localhost` and should run on your machine, not in Docker (migrations
      still use `PSQL_HOST`).
    - `DEVELOPER_ID`: Your Telegram user id.
    - `BOT_TOKEN`: Your Telegram bot token from BotFather.
    - `PSQL_USER`, `PSQL_PASSWORD`, `PSQL_DB`, `PSQL_HOST`, `PSQL_PORT`: PostgreSQL credentials.
    - `REDIS_USER`, `REDIS_PASSWORD`, `REDIS_DB`, `REDIS_HOST`, `REDIS_PORT`: Redis credentials.
    - `PSQL_EXTERNAL_PORT`, `REDIS_EXTERNAL_PORT`: Ports published on `127.0.0.1` for
      development mode.
    - `WEBHOOKS`: Set to `True` if using webhooks, otherwise False.
    - `TEST_SERVER`: Set to `True` to use the Telegram test server.
    - `WEBHOOK_URL` and `WEBHOOK_SECRET_TOKEN`: Required if webhooks are enabled; leave them
      empty for polling. The bot refuses to start with `WEBHOOKS=True` and either one missing.
5. Save the file. Avoid committing `.env` to version control - add it to `.gitignore` if not
   already.

</details>

***

<details>
    <summary>❓ How to enable and configure webhooks?</summary>

1. In your `.env` file, set `WEBHOOKS=True`.
2. Set `WEBHOOK_URL` to your bot's webhook endpoint (e.g., `https://example.com/webhook`).
3. Set `WEBHOOK_SECRET_TOKEN` to a secure random string.
4. Uncomment the `caddy` service in `docker-compose.yml` to enable Caddy.

</details>

***
