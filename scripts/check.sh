#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="${LOCALAPPDATA:-/nonexistent}/Microsoft/WinGet/Links:/c/Users/guo/AppData/Local/Microsoft/WinGet/Packages/astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe:/c/Users/guo/AppData/Roaming/fnm/node-versions/v26.13.0/installation:$PATH"
cd "$ROOT/backend"
uv run ruff check eagle_eye tests
uv run ruff format --check .
uv run pytest -q
TMP_DATA="$(mktemp -d)"
DATA_DIR="$TMP_DATA" DB_PATH="$TMP_DATA/eagle_eye.db" uv run eagle-eye dump-openapi --out openapi.json
rm -rf "$TMP_DATA"
cd "$ROOT/frontend"
npm run gen:api
git diff --exit-code -- src/api/schema.d.ts
npm run build
