# FinTS Ledger

A simple tool for automated fetching and local archiving of bank account transactions from German banks using the **FinTS** protocol.

## Overview

This tool connects to your bank via FinTS/HBCI, retrieves new transactions, and stores them in a local SQLite database with an optional CSV export. It is designed to run unattended via cron and includes retry logic with optional email notification on failure.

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
pip install -r requirements.txt
```

The optional notebook `analyze_transactions.ipynb` includes an account picker powered by **ipywidgets**. Install dependencies in the **same environment** your Jupyter kernel uses (VS Code: select that interpreter, then `%pip install -r requirements.txt` in a notebook cell if needed).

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

This creates `credentials.enc` containing the encrypted username and PIN.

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
BANKING_SMTP_PASSWORD="smtp-pass" python fetch_transactions.py --notification-test
```

## Usage

### Manual execution

```bash
export BANKING_MASTER_KEY="your-secure-master-password"
python fetch_transactions.py
```

### Demo mode (testing)

Generate synthetic transactions to test the full archive pipeline (database, deduplication, CSV export) without a real bank connection:

```bash
python fetch_transactions.py --demo
```

Demo mode creates realistic-looking transactions (salary, rent, groceries, etc.) covering the last 90 days. No bank account, Product-ID, or internet connection required.

### Cron setup

Store the master key (and, if you use SMTP notifications, the SMTP password) in files with strict permissions:

```bash
echo -n "your-secure-master-password" > ~/.banking_key
chmod 600 ~/.banking_key

echo -n "your-smtp-password" > ~/.smtp_password
chmod 600 ~/.smtp_password
```

Omit the `BANKING_SMTP_PASSWORD=...` assignment in the examples below when notifications are disabled in `config.yaml`.

#### Alpine Linux (OpenRC, e.g. LXC container)

Alpine’s `crond` runs scripts under `/etc/periodic/daily/` once per day (see `/etc/crontabs/root` for the exact time). Create a daily job:

```bash
vi /etc/periodic/daily/fints-ledger
```

Use a single-line command (adjust `/home/user` and `fints-ledger` to your deployment):

```sh
#!/bin/sh
BANKING_MASTER_KEY="$(cat /home/user/.banking_key)" BANKING_SMTP_PASSWORD="$(cat /home/user/.smtp_password)" /home/user/fints-ledger/venv/bin/python /home/user/fints-ledger/fetch_transactions.py >> /home/user/fints-ledger/logs/cron.log 2>&1
```

Make the script executable and restart the cron daemon:

```bash
chmod +x /etc/periodic/daily/fints-ledger
rc-service crond restart
```

If `crond` is not yet enabled at boot: `rc-update add crond default`.

#### Classic crontab (other Linux)

```bash
# Example: daily at 06:00 — include BANKING_SMTP_PASSWORD when notification is enabled.
0 6 * * * BANKING_MASTER_KEY="$(cat /home/user/.banking_key)" BANKING_SMTP_PASSWORD="$(cat /home/user/.smtp_password)" /path/to/venv/bin/python /path/to/fetch_transactions.py >> /path/to/logs/cron.log 2>&1
```

## Archive Format

### SQLite (primary)

Stored at `data/transactions.db` with two tables:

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

Exported to `data/transactions.csv` after each successful fetch. Written atomically (temp file + rename) to prevent corruption.

## Data Safety

- **Atomic writes**: All database inserts are wrapped in a single SQLite transaction. On error, the entire batch is rolled back.
- **Backup before write**: A backup (`transactions.db.bak`) is created before each insert operation.
- **Atomic CSV export**: Written to a temporary file first, then renamed.
- **Duplicate detection**: SHA-256 hash over core fields prevents duplicate entries even with overlapping date ranges.

After all attempts fail, an optional email notification is sent.

## Troubleshooting


| Problem                    | Solution                                                                                                    |
| -------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `FinTS access blocked`     | Log into your bank’s web banking with 2FA if required (some banks enforce periodic strong authentication)   |
| `Decryption failed`        | Check that `BANKING_MASTER_KEY` matches the key used during `manage_credentials.py store`                   |
| `Product ID rejected`      | Register at [fints.org](https://www.fints.org/de/hersteller/produktregistrierung); use `--demo` for testing |
| `No transactions returned` | Many banks return a limited history window (often roughly 90–180 days); check your bank’s limits            |


## Security

- **No hardcoded credentials** – banking PIN is AES-encrypted at rest; the master key is supplied via environment variable only.
- **Key derivation** – PBKDF2-HMAC-SHA256 with 480,000 iterations and random salt.
- **File permissions** – `credentials.enc` and the master key file should be `chmod 600`.
- **Git-ignored** – `credentials.enc`, `config.yaml`, `data/`, and `logs/` are excluded via `.gitignore`.
- **Notebook output stripping** – `nbstripout` automatically removes all cell outputs (which may contain real transaction data) from `*.ipynb` files before committing.
- **Read-only operations** – the script only fetches account statements; it cannot initiate transfers.

## Project Structure

```
banking/
├── fetch_transactions.py       # Main entry point
├── manage_credentials.py       # Interactive credential management
├── config.example.yaml         # Example configuration (commit this)
├── requirements.txt            # Python dependencies
├── .gitignore
├── .gitattributes              # nbstripout filter for notebooks
├── analyze_transactions.ipynb  # Interactive analysis notebook
├── modules/                    # Internal library modules
│   ├── __init__.py
│   ├── banking_client.py       # FinTS client wrapper
│   ├── config.py               # Configuration loader & validation
│   ├── credential_store.py     # Encrypted credential storage
│   ├── database.py             # SQLite archive & CSV export
│   └── notification.py         # SMTP email notification
├── data/                       # Transaction archive (git-ignored)
│   ├── transactions.db
│   └── transactions.csv
└── logs/                       # Log files (git-ignored)
    └── banking.log
```

## License

[MIT](LICENSE)