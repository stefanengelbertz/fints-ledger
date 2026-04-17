# FinTS Ledger — common developer tasks (Windows-friendly alternative to Makefile).
# Install: https://github.com/casey/just  —  then:  just <target>

set shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]
set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

py := env_var_or_default("PY", "py")

default:
    @just --list

install:
    {{py}} -m pip install -e .

install-dev:
    {{py}} -m pip install -e ".[dev,analyzer]"

install-analyzer:
    {{py}} -m pip install -e ".[analyzer]"

test:
    {{py}} -m pytest

lint:
    {{py}} -m ruff check .

format:
    {{py}} -m ruff check --fix .
    {{py}} -m ruff format .

precommit:
    {{py}} -m pre_commit run --all-files

analyzer:
    {{py}} fints-ledger.py --analyze

run:
    {{py}} fints-ledger.py --fetch-demo-data
    {{py}} fints-ledger.py --analyze

clean:
    if (Test-Path build) { Remove-Item -Recurse -Force build }
    if (Test-Path dist) { Remove-Item -Recurse -Force dist }
    if (Test-Path .pytest_cache) { Remove-Item -Recurse -Force .pytest_cache }
    if (Test-Path .ruff_cache) { Remove-Item -Recurse -Force .ruff_cache }
    Get-ChildItem -Recurse -Force -Directory -Filter __pycache__ | ForEach-Object { Remove-Item -Recurse -Force $_.FullName }
    Get-ChildItem -Recurse -Force -Directory -Filter *.egg-info | ForEach-Object { Remove-Item -Recurse -Force $_.FullName }
