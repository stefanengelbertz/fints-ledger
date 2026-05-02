# FinTS Ledger

A simple tool for automated fetching and local archiving of bank account transactions from German banks using the **FinTS** protocol.

## Overview

This tool connects to your bank via FinTS/HBCI, retrieves new transactions, and stores them in a local SQLite database with an optional CSV export. It is designed to run unattended via cron and includes retry logic with optional email notification on failure.

![Transactions](/misc/screenshot_transactions.png)
![Balance history](/misc/screenshot_balance_history.png)
![Planned invests](/misc/screenshot_planned_invests.png)

## Prerequisites

- **Python 3.12+**
- **FinTS Product-ID** – all FinTS clients must be registered with [Deutsche Kreditwirtschaft](https://www.fints.org/de/hersteller/produktregistrierung) (free, takes up to 2 weeks)
- **FinTS access** – banking user ID and PIN as required by your bank (see your bank’s FinTS documentation)
- **90-day re-authentication** – Some banks require a web banking login with 2FA at least every 90 days, otherwise FinTS access is blocked

## Installation

```bash
git clone <repository-url>
cd banking
python -m venv venv
source venv/bin/activate          # Linux/macOS
pip install -e .
```

The optional **Transaction Analyser** (Dash web UI) uses additional packages. Install them only if you want the analyser:

```bash
pip install -e .[analyzer]
```

> Classic `requirements.txt` / `requirements-analyzer.txt` are still available for users who prefer them over the editable install.

After `pip install -e .`, two console scripts are on your `PATH`:

```bash
fints-ledger --help                 # same as: python fints-ledger.py
fints-ledger-credentials --help     # same as: python manage_credentials.py
```

The examples below use the legacy `python fints-ledger.py …` form — both invocations are equivalent. Runtime state (databases, logs, `credentials.enc`) lives under `var/` (`var/data/`, `var/logs/`, `var/credentials.enc`) and `config.yaml` sits at the repo root; paths resolve relative to the repo root for the root scripts and to the current directory for the console scripts. Override the base with the `FINTS_LEDGER_HOME` environment variable.

### Development setup

```bash
pip install -e ".[dev,analyzer]"   # pytest, ruff, pre-commit + analyser extras
pre-commit install                 # run lint/format hooks on every git commit
make test                          # run the test suite (or: just test)
make lint                          # static checks (ruff)
make format                        # auto-fix + format (ruff format)
```

Targets are mirrored in both `Makefile` (GNU make) and `justfile` ([just](https://github.com/casey/just)) for Windows-friendly usage. See `make help` / `just` for the full list.

## Configuration

### 1. Create config file

```bash
cp config.example.yaml config.yaml
```

Edit `config.yaml` with your bank details (BLZ, FinTS endpoint URL, and accounts from your bank):

```yaml
fints:
  blz: "12345678"
  endpoint: "https://hbci.example-bank.example/cgi-bin/hbciservlet"
  product_id: "your-registered-product-id"

accounts:
  - iban: "DE89370400440532013000"
    label: "Checking Account 1"
  - iban: "DE89370400440532013001"
    label: "Checking Account 2"
```

See `[config.example.yaml](config.example.yaml)` for all available options including retry, logging, and email notification settings.

### 2. Store credentials

Credentials are encrypted with AES (Fernet) using a master key from the `BANKING_MASTER_KEY` environment variable:

```bash
export BANKING_MASTER_KEY="your-secure-master-password"
python manage_credentials.py store
```

This creates `var/credentials.enc` (default path) containing the encrypted username and PIN. Override with `--file <path>` or with `credential_file: <path>` in `config.yaml`.

On **Windows (PowerShell)**, set the environment variable with `$env:` (not `$` alone):

```powershell
$env:BANKING_MASTER_KEY="your-secure-master-password"
python manage_credentials.py store
```

To verify stored credentials:

```bash
python manage_credentials.py verify
```

### 3. Email notification (optional)

To receive an email when all retry attempts fail, enable notifications in `config.yaml`:

```yaml
notification:
  enabled: true
  smtp_host: "smtp.example.com"
  smtp_port: 587
  smtp_use_tls: true
  smtp_username: "user@example.com"
  smtp_password_env: "BANKING_SMTP_PASSWORD"
  from_address: "banking-bot@example.com"
  to_addresses:
    - "admin@example.com"
```

The SMTP password is read from the environment variable named in `smtp_password_env`.

Verify the setup by sending a test email:

```bash
BANKING_SMTP_PASSWORD="smtp-pass" python fints-ledger.py --notification-test
```

## Usage

### Manual execution

Fetch with `config.yaml` (same behavior with or without `--fetch-data`):

```bash
export BANKING_MASTER_KEY="your-secure-master-password"
python fints-ledger.py
# or explicitly:
python fints-ledger.py --fetch-data
```

### Demo mode (testing)

Generate synthetic transactions without a bank connection:

```bash
python fints-ledger.py --fetch-demo-data
```

Demo mode creates realistic transactions (salary, rent, groceries, etc.) for the last 90 days on **two** synthetic IBANs (“Demo checking” and “Demo savings”). No bank account, Product-ID, or internet required.

### Transaction Analyser (optional)

After installing the analyser extras, start the local web UI (English interface). `**--analyze` only visualizes already archived data** (no fetch). Paths come from `config.yaml`; if missing, built-in defaults are used (`var/data/transactions.db`, `var/data/invests.db`).

```bash
pip install -e .[analyzer]        # or: pip install -r requirements-analyzer.txt
python fints-ledger.py --analyze
```

If the archive is empty, fill it first (for example with demo data), then run the analyser:

```bash
python fints-ledger.py --fetch-demo-data
python fints-ledger.py --analyze
```

Default bind is `127.0.0.1:8050`. Override `host`, `port`, and `invests_database` under `analyzer` in `config.yaml` if needed (see `config.example.yaml`).

#### Production (Gunicorn on Alpine Linux / LXC)

The analyser exposes a Gunicorn-ready factory (`fints_ledger.analyzer.wsgi:create_wsgi_server`, aliased as `fints_ledger.analyzer.main:create_wsgi_server` for backward compatibility) and ships Alpine helper scripts under `scripts/`.

Quickstart (Alpine LXC, OpenRC):

```sh
cd /home/user/fints-ledger
chmod +x scripts/*.sh
sudo ./scripts/manage-analyzer-service-alpine.sh install
```

This binds to `127.0.0.1:8050` (localhost only). To make the analyser reachable from other machines on the LAN, install with an explicit bind address:

```sh
sudo env ANALYZER_BIND=0.0.0.0:8050 ./scripts/manage-analyzer-service-alpine.sh install
```

The `env` prefix is required because `sudo` strips environment variables by default. See [Network exposure](#network-exposure) for the trade-offs and safer alternatives (SSH tunnel / reverse proxy).

> On Alpine `sudo` is not installed by default. Either install it once
> (`apk add sudo` as root, then add your user to `/etc/sudoers.d/wheel`) or
> run the commands below from a root shell (drop the `sudo` prefix).

Run without OpenRC (foreground, useful for smoke tests):

```sh
cd /home/user/fints-ledger
BANKING_CONFIG=/home/user/fints-ledger/config.yaml ./scripts/run-analyzer-gunicorn.sh
```

Service lifecycle:

```sh
./scripts/manage-analyzer-service-alpine.sh status
sudo ./scripts/manage-analyzer-service-alpine.sh restart
sudo ./scripts/manage-analyzer-service-alpine.sh stop
sudo ./scripts/manage-analyzer-service-alpine.sh uninstall
./scripts/manage-analyzer-service-alpine.sh logs   # tail -n 200 stdout+stderr
./scripts/manage-analyzer-service-alpine.sh tail   # follow logs live
```

Service stdout/stderr are captured at `/var/log/<service>.out` and `/var/log/<service>.err` by OpenRC (override with `LOG_DIR=…`). On uninstall, logs are preserved by default; pass `REMOVE_LOGS=1` to delete them.

Common overrides (all scripts):

- `BASE_DIR` (default: auto-detected as the repo root, i.e. the parent of `scripts/`; override only if you want to point the service at a different checkout)
- `BANKING_CONFIG` (default: `$BASE_DIR/config.yaml`)
- `ANALYZER_WORKERS` (default: `2`)
- `ANALYZER_BIND` (default: `127.0.0.1:8050` — localhost only. See [Network exposure](#network-exposure) for remote access.)
- `ANALYZER_TIMEOUT` (default: `120`)
- `SERVICE_NAME` (default: `fints-analyzer`)

Examples:

```sh
# Foreground run on a custom port:
BASE_DIR=/srv/fints-ledger ANALYZER_WORKERS=4 ANALYZER_BIND=127.0.0.1:8060 ./scripts/run-analyzer-gunicorn.sh

# Install the service, bound to all interfaces (LAN access):
sudo env ANALYZER_BIND=0.0.0.0:8050 ./scripts/manage-analyzer-service-alpine.sh install

# Install the service at a non-default location with a custom name + port:
sudo env BASE_DIR=/srv/fints-ledger ANALYZER_BIND=127.0.0.1:8060 SERVICE_NAME=ledger-analyzer ./scripts/manage-analyzer-service-alpine.sh install
```

Optional flags:

- install: `ENABLE_SERVICE=0`, `START_SERVICE=0`
- uninstall: `STOP_SERVICE=0`, `DISABLE_SERVICE=0`, `INITD_PATH=/etc/init.d/<name>`

#### Network exposure

The analyser has **no authentication and no TLS**. The default bind address `127.0.0.1:8050` therefore keeps it local-only. To make it reachable from other hosts, pick the option that matches your trust model:

1. **SSH tunnel (most secure, no service changes):** forward the port from a trusted client.
  ```sh
   ssh -L 8050:127.0.0.1:8050 user@alpine-host
   # then open http://localhost:8050 in your browser
  ```
2. **Bind to a specific LAN IP** so only clients on that network segment can reach the port (still unauthenticated):
  ```sh
   sudo env ANALYZER_BIND=192.168.1.42:8050 ./scripts/manage-analyzer-service-alpine.sh install
  ```
3. **Bind to all interfaces** (`0.0.0.0:8050`) and place a **reverse proxy with Basic-Auth + TLS** in front (nginx, Caddy, Traefik). Do not expose the port directly to untrusted networks.
  ```sh
   sudo env ANALYZER_BIND=0.0.0.0:8050 ./scripts/manage-analyzer-service-alpine.sh install
  ```

`ANALYZER_BIND` is stored in `/etc/init.d/<service>` at install time, so subsequent `restart`/`status` calls pick it up automatically. To change it later, re-run `install` with a different value (the service is restarted in place).

#### Absolute balance history

The balance-over-time chart shows the **absolute account balance** whenever a recent
booked-balance snapshot is available. Snapshots are stored in the new
`balance_anchors` table (schema v2) and are produced by every fetch:

- **Live mode** queries FinTS HKSAL/HISAL via `client.get_balance(...)`. If the
  bank does not support that segment for an account, fetch still succeeds and
  the analyser silently falls back to a relative cumulative line for that
  account (the chart legend says *Balance (relative – no bank anchor available)*).
- **Demo mode** (`--fetch-demo-data`) generates a deterministic anchor per
  account so the absolute curve is plotted out of the box.

Mechanics: the analyser computes the cumulative sum of booked transactions up
to the anchor date and shifts the entire series by `anchor.booked − cumulative`.
Past planned invests are excluded from the curve; future planned invests are
projected onto the dashed “including planned invests” trace. The summary line
under the table shows the latest anchor (`Last booked balance: … EUR (anchor
YYYY-MM-DD, source fints_hksal)`).

Schema migration is automatic: the first time `TransactionDB` opens an existing
v1 archive, the `balance_anchors` table is added in place. No manual step is
required.

### Screenshots

Transactions tabBalance history tabPlanned invests tab

### Remove local archive data (`--drop-data`)

Deletes files under `var/data/` whose names start with `invests` or contain `transactions` (for example `transactions.db`, `invests.db`, CSV exports, `*.db.bak`) and removes `var/logs/banking.log` if present. You must confirm with `**Y**` or `**N**`. Do not combine with fetch, analyse, or notification-test.

```bash
python fints-ledger.py --drop-data
```

### Cron setup

Store the master key (and optional SMTP password) in files with strict permissions:

```bash
echo -n "your-secure-master-password" > ~/.banking_key
chmod 600 ~/.banking_key

echo -n "your-smtp-password" > ~/.smtp_password
chmod 600 ~/.smtp_password
```

If notifications are disabled in `config.yaml`, omit `BANKING_SMTP_PASSWORD=...` in the examples below.

#### Alpine Linux (OpenRC, e.g. LXC container)

Alpine `crond` runs scripts in `/etc/periodic/daily/` once per day (see `/etc/crontabs/root` for the exact time). Create:

```bash
vi /etc/periodic/daily/fints-ledger
```

Use the following template — `LEDGER_USER` and `INSTALL_DIR` are the only values that normally need editing:

```sh
#!/bin/sh
# Daily FinTS fetch + archive run.
# Adjust the two variables below to match your setup.
LEDGER_USER="user"
INSTALL_DIR="/home/${LEDGER_USER}/fints-ledger"

VENV_PYTHON="${INSTALL_DIR}/venv/bin/python"
LAUNCHER="${INSTALL_DIR}/fints-ledger.py"
CONFIG="${INSTALL_DIR}/config.yaml"
LOG_FILE="${INSTALL_DIR}/var/logs/cron.log"

BANKING_MASTER_KEY="$(cat "/home/${LEDGER_USER}/.banking_key")" \
BANKING_SMTP_PASSWORD="$(cat "/home/${LEDGER_USER}/.smtp_password")" \
  "${VENV_PYTHON}" "${LAUNCHER}" --fetch-data --config "${CONFIG}" \
  >> "${LOG_FILE}" 2>&1
```

Notes:

- `--fetch-data` is required — without it the CLI prints its help text and exits without contacting the bank.
- `--config` is optional; omit it if `config.yaml` is already next to `fints-ledger.py`.
- `BANKING_SMTP_PASSWORD` is only needed when `notification.enabled: true` in `config.yaml`. Drop that line otherwise.
- For a dry run without real bank traffic, replace `--fetch-data` with `--fetch-demo-data` (synthetic transactions).

Make executable and restart cron:

```bash
chmod +x /etc/periodic/daily/fints-ledger
rc-service crond restart
```

If needed, enable at boot: `rc-update add crond default`.

## Archive Format

### SQLite (primary)

Stored at `var/data/transactions.db` with two tables:

`**transactions**` – one row per booking:


| Column           | Type        | Description                        |
| ---------------- | ----------- | ---------------------------------- |
| `hash`           | TEXT UNIQUE | SHA-256 for duplicate detection    |
| `account_iban`   | TEXT        | Account IBAN                       |
| `booking_date`   | TEXT        | Booking date (ISO 8601)            |
| `value_date`     | TEXT        | Value date                         |
| `amount`         | TEXT        | Decimal amount                     |
| `currency`       | TEXT        | Currency code (default EUR)        |
| `purpose`        | TEXT        | Payment reference                  |
| `booking_text`   | TEXT        | Booking type (e.g. "Direct Debit") |
| `applicant_name` | TEXT        | Counterparty name                  |
| `applicant_iban` | TEXT        | Counterparty IBAN                  |
| `applicant_bic`  | TEXT        | Counterparty BIC                   |
| `end_to_end_ref` | TEXT        | End-to-end reference               |
| `raw_data`       | TEXT        | Original MT940 data as JSON        |


`**fetch_log**` – audit log of each fetch operation.

### CSV (secondary)

Exported to `var/data/transactions.csv` after each successful fetch (temp file + rename for atomic write).

## Data Safety

- **Atomic writes**: All database inserts are wrapped in a single SQLite transaction. On error, the entire batch is rolled back.
- **Backup before write**: A backup (`transactions.db.bak`) is created before each insert operation.
- **Atomic CSV export**: Written to a temporary file first, then renamed.
- **Duplicate detection**: SHA-256 hash over core fields prevents duplicate entries even with overlapping date ranges.
- **Failure notification**: After all retry attempts fail, an optional email notification is sent.

## Troubleshooting


| Problem                    | Solution                                                                                                               |
| -------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `FinTS access blocked`     | Log into your bank’s web banking with 2FA if required (some banks enforce periodic strong authentication)              |
| `Decryption failed`        | Check that `BANKING_MASTER_KEY` matches the key used during `manage_credentials.py store`                              |
| `Product ID rejected`      | Register at [fints.org](https://www.fints.org/de/hersteller/produktregistrierung); use `--fetch-demo-data` for testing |
| `No transactions returned` | Many banks return a limited history window (often roughly 90–180 days); check your bank’s limits                       |


## Security

- **No hardcoded credentials** – banking PIN is AES-encrypted at rest; the master key is supplied via environment variable only.
- **Key derivation** – PBKDF2-HMAC-SHA256 with 480,000 iterations and random salt.
- **File permissions** – `var/credentials.enc` and the master key file should be `chmod 600`. Harden the whole runtime directory with `chmod 700 var/`.
- **Git-ignored** – everything below `var/` (except the empty `.gitkeep` markers) and `config.yaml` are excluded via `.gitignore`.
- **Notebook output stripping** – `nbstripout` automatically removes all cell outputs (which may contain real transaction data) from `*.ipynb` files before committing.
- **Read-only operations** – the script only fetches account statements; it cannot initiate transfers.

## Project Structure

```
banking/
├── fints-ledger.py                # Legacy launcher → fints_ledger.cli:main
├── manage_credentials.py          # Legacy launcher → fints_ledger.credentials_cli:main
├── pyproject.toml                 # Packaging, dependencies, dev tooling
├── Makefile                       # Dev tasks (install / test / lint / format)
├── justfile                       # Same tasks for Windows via `just`
├── .pre-commit-config.yaml        # Hook definitions (ruff, whitespace, pytest)
├── config.example.yaml            # Example configuration (commit this)
├── requirements.txt               # Legacy pin file (mirrors [project] deps)
├── requirements-analyzer.txt      # Legacy pin file (mirrors [analyzer] extras)
├── .gitignore
├── .gitattributes                 # nbstripout filter for notebooks
├── fints_ledger/                  # Core Python package
│   ├── __init__.py
│   ├── cli.py                     # Main CLI (entry point: fints-ledger)
│   ├── credentials_cli.py         # Credentials CLI (fints-ledger-credentials)
│   ├── banking_client.py          # FinTS client wrapper
│   ├── config.py                  # Configuration loader & validation
│   ├── credential_store.py        # Encrypted credential storage
│   ├── database.py                # SQLite archive & CSV export
│   ├── notification.py            # SMTP email notification
│   └── analyzer/                  # Optional Transaction Analyser (Dash)
│       ├── __init__.py
│       ├── main.py                # App factory + CLI entry (run_analyzer)
│       ├── layout.py              # Root layout shell + filter cards
│       ├── tabs.py                # Per-tab content builders
│       ├── forms.py               # Planned-invests Add/Edit form
│       ├── tables.py              # DataTable columns & HTML tables
│       ├── callbacks.py           # Callback registration (app-scoped)
│       ├── charts.py              # Plotly figure builders
│       ├── wsgi.py                # Gunicorn factory (create_wsgi_server)
│       ├── data_access.py         # Read-only queries against transactions.db
│       ├── invest_store.py        # Planned investments (invests.db)
│       └── assets/                # CSS + dark-mode init for analyser UI
├── scripts/
│   ├── run-analyzer-gunicorn.sh             # Alpine/Linux Gunicorn launcher
│   ├── install-analyzer-service-alpine.sh   # OpenRC installer for Alpine/LXC
│   ├── uninstall-analyzer-service-alpine.sh # OpenRC uninstaller for Alpine/LXC
│   └── manage-analyzer-service-alpine.sh    # Unified OpenRC helper (install/start/stop/...)
├── tests/                         # pytest suite (config, credentials, db, cli)
│   ├── conftest.py
│   ├── test_config.py
│   ├── test_credential_store.py
│   ├── test_database.py
│   ├── test_cli.py
│   └── test_analyzer_app.py
├── misc/                          # Documentation screenshots
│   ├── screenshot_transactions.png
│   ├── screenshot_balance_history.png
│   └── screenshot_planned_invests.png
└── var/                           # Runtime state (contents git-ignored)
    ├── credentials.enc            # Encrypted bank credentials
    ├── data/                      # SQLite archives + CSV export
    │   ├── transactions.db
    │   ├── transactions.csv
    │   └── invests.db
    └── logs/                      # Rotating log files
        └── banking.log
```

## License

[MIT](LICENSE)
