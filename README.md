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

All dependencies — runtime, analyser, gunicorn, dev, E2E — are declared in `pyproject.toml`; there is no separate `requirements.txt`.

After `pip install -e .`, the `fints-ledger` console script is on your `PATH`.

```bash
python fints-ledger.py
# same as: fints-ledger
```

**All-in-one:** one process loads `config.yaml`, serves the Dash UI (transactions, anchor-based balance, planned invests, **Settings**), and runs **APScheduler** when `sync.enabled` is true. There are **no** CLI flags for fetch/analyse/credentials — use **Settings** (unlock, fetch now, YAML) or production scripts below.

Runtime state lives under `var/` and `config.yaml` at the repo root. `fints-ledger.py` sets `FINTS_LEDGER_HOME` to its directory; override with `FINTS_LEDGER_HOME` if needed.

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

### 2. Credentials (`credentials.enc`)

Store **username**, **PIN**, and **smtp_password** as encrypted JSON. Supply the master password via `BANKING_MASTER_KEY`, `var/.master_key`, or unlock in the **Settings** tab after the app has started.

### 3. Email notification (optional)

Enable `notification` in `config.yaml`. The SMTP password is read from **`credentials.enc`** (`smtp_password`), not from a separate environment variable.

## Usage

```bash
pip install -e ".[analyzer,gunicorn]"   # web UI + production server
python fints-ledger.py
```

Open the URL shown in the logs (default `http://127.0.0.1:8050/`). Use **Settings** to unlock, trigger **Fetch now**, or edit **Raw YAML**. Background fetch uses `sync` in `config.yaml` (`enabled`, `interval_minutes`, `run_on_startup`, …).

### Settings in the web UI

The Settings tab exposes every field of `config.yaml` and the encrypted `credentials.enc` blob through dedicated forms. Sections live in the left subnav:

- **Bank connection** — FinTS endpoint (`endpoint`, `product_id`) and the banking credentials (username, PIN). The BLZ is auto-derived from the first DE-IBAN under Accounts. Credential edits require the master key to be unlocked.
- **Accounts** — Add or remove IBAN ↔ label rows.
- **Sync** — Scheduler toggle, interval, jitter, startup-fetch and retry-in-schedule. Saving here also reschedules the APScheduler job in-process.
- **Notifications** — SMTP host/port, TLS, sender/recipients, subject prefix, and the encrypted SMTP password (stored alongside the banking credentials). A *Send test email* button uses the currently stored SMTP password.
- **Advanced** — Archive database, analyzer bind host/port, logging level/rotation, retry policy, the path of `credentials.enc`, a raw-YAML escape hatch, and a placeholder *Reset settings* card. Each card has its own save button.

Each save validates via a YAML round-trip through `load_config`. If anything is rejected, the per-section feedback line shows the reason. The following fields take effect only after a process restart and are marked with a "requires restart" hint: `analyzer.host`, `analyzer.port`, `analyzer.invests_database`, `archive.database`, `logging.file`, `logging.max_bytes`, `logging.backup_count`, and `credential_file`. All other changes apply live to the running process.

Default bind is `127.0.0.1:8050`. Override with `analyzer.host` / `analyzer.port` or `FINTS_LEDGER_BIND` for Gunicorn.

#### Production (Gunicorn, Debian 12 / systemd)

```sh
cd /path/to/fints-ledger
chmod +x scripts/*.sh
sudo ./scripts/install-fints-ledger-debian.sh
sudo ./scripts/manage-fints-ledger-debian.sh status
```

Foreground smoke test:

```sh
export FINTS_LEDGER_HOME=/path/to/fints-ledger
./scripts/run-fints-ledger.sh
```

Environment variables: `FINTS_LEDGER_HOME`, `FINTS_LEDGER_BIND` (default `127.0.0.1:8050`), `FINTS_LEDGER_TIMEOUT` (seconds). Gunicorn uses **one worker** (Dash + APScheduler).

Uninstall: `sudo ./scripts/uninstall-fints-ledger-debian.sh`

#### Network exposure

The UI has **no authentication and no TLS** by default. Prefer SSH tunnel or a reverse proxy with TLS in front when exposing beyond localhost.

#### Balance history (anchors)

The **booked** line is a **step function between FinTS balance anchors** (HKSAL snapshots) only — not reconstructed from individual transactions. The **dashed** line projects from **today** using the latest anchor and subtracts **active planned invests** on their dates.

Schema migration adds `balance_anchors` automatically when an older DB is opened.

### Screenshots

See the top of this README.

### Remove local archive data

Stop the service and remove the desired files under `var/data/` and `var/logs/banking.log` via your shell. There is no `--drop-data` CLI flag in the all-in-one build.

### Scheduling

Prefer **`sync.enabled: true`** in `config.yaml` so the running web process performs periodic fetches (APScheduler). For a second machine or bare fetch without the UI, run `python fints-ledger.py` under systemd or use `fints_ledger.fetch_runner.run_with_retry` from a small script with `BANKING_MASTER_KEY` / `var/.master_key` set.

Store `var/.master_key` (or `BANKING_MASTER_KEY`) with strict permissions (`chmod 600`) on servers.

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
| `Decryption failed`        | Check `BANKING_MASTER_KEY`, `var/.master_key`, or unlock password in Settings |
| `Product ID rejected`      | Register at [fints.org](https://www.fints.org/de/hersteller/produktregistrierung) |
| `No transactions returned` | Many banks return a limited history window (often roughly 90–180 days); check your bank’s limits                       |


## Security

- **No hardcoded credentials** – banking PIN and SMTP password are encrypted in `credentials.enc`; the master key comes from `var/.master_key`, `BANKING_MASTER_KEY`, or web unlock.
- **Key derivation** – PBKDF2-HMAC-SHA256 with 480,000 iterations and random salt.
- **File permissions** – `var/credentials.enc` and the master key file should be `chmod 600`. Harden the whole runtime directory with `chmod 700 var/`.
- **Git-ignored** – everything below `var/` (except the empty `.gitkeep` markers) and `config.yaml` are excluded via `.gitignore`.
- **Read-only operations** – the script only fetches account statements; it cannot initiate transfers.

## Project Structure

```
banking/
├── fints-ledger.py                # Root launcher → fints_ledger.cli:main
├── pyproject.toml                 # Packaging, dependencies, dev tooling
├── Makefile                       # Dev tasks (install / test / lint / format)
├── justfile                       # Same tasks for Windows via `just`
├── .pre-commit-config.yaml        # Hook definitions (ruff, whitespace, pytest)
├── config.example.yaml            # Example configuration (commit this)
├── .gitignore
├── .gitattributes                 # EOL + binary attributes
├── fints_ledger/                  # Core Python package
│   ├── __init__.py
│   ├── cli.py                     # All-in-one entry (fints-ledger)
│   ├── server.py                  # load_config_and_state + Gunicorn/Flask runner
│   ├── app_state.py               # Config path, master key, scheduler, fetch lock
│   ├── scheduler.py               # APScheduler wrapper
│   ├── fetch_runner.py            # Single fetch + retry
│   ├── banking_client.py          # FinTS client wrapper
│   ├── config.py                  # Configuration loader & validation
│   ├── credential_store.py        # Encrypted credential storage
│   ├── database.py                # SQLite archive & CSV export
│   ├── notification.py            # SMTP email notification
│   └── analyzer/                  # Transaction Analyser (Dash)
│       ├── __init__.py
│       ├── main.py                # Dash factory + scheduler lifecycle
│       ├── layout.py              # Root layout shell + filter cards
│       ├── header.py              # Top app bar (account selector, status, theme)
│       ├── sidebar.py             # Icon sidebar (primary navigation)
│       ├── unlock_modal.py        # Master-key unlock dialog
│       ├── tabs/                  # Per-tab content (transactions/balance/invests)
│       ├── settings/              # Settings sub-panels (bank/sync/notif/tools/danger)
│       ├── forms.py               # Planned-invests Add/Edit form
│       ├── tables.py              # DataTable columns & HTML tables
│       ├── callbacks.py           # Callback registration (app-scoped)
│       ├── charts.py              # Plotly figure builders
│       ├── wsgi.py                # Gunicorn factory (create_wsgi_server)
│       ├── data_access.py         # Read-only queries against transactions.db
│       ├── invest_store.py        # Planned investments (invests.db)
│       └── assets/                # CSS + dark-mode init for analyser UI
├── scripts/
│   ├── run-fints-ledger.sh                # Gunicorn launcher (workers=1)
│   ├── install-fints-ledger-debian.sh     # systemd unit installer
│   ├── uninstall-fints-ledger-debian.sh   # systemd unit removal
│   └── manage-fints-ledger-debian.sh      # systemctl wrapper
├── tests/                         # pytest suite
│   ├── conftest.py
│   ├── test_config.py
│   ├── test_credential_store.py
│   ├── test_database.py
│   ├── test_cli.py
│   ├── test_analyzer_app.py
│   ├── test_scheduler.py
│   ├── test_charts.py
│   ├── test_data_access.py
│   ├── test_banking_client.py
│   └── test_ui_e2e.py             # Opt-in (FINTS_LEDGER_E2E=1)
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
