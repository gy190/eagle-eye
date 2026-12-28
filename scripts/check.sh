#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="$LOCALAPPDATA/Microsoft/WinGet/Links:/c/Users/guo/AppData/Local/Microsoft/WinGet/Packages/astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe:/c/Users/guo/AppData/Roaming/fnm/node-versions/v26.13.0/installation:$PATH"
cd "$ROOT/backend"
uv run ruff check eagle_eye tests
uv run ruff format --check .
uv run pytest -q
DATA_DIR="$ROOT/data" DB_PATH="$ROOT/data/eagle_eye.db" uv run eagle-eye dump-openapi --out openapi.json
cd "$ROOT/frontend"
npm run gen:api
git diff --exit-code -- src/api/schema.d.ts
npm run build
