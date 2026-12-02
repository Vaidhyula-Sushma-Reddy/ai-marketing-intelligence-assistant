#!/usr/bin/env bash
# One command to set up and start the app (Linux / macOS).
#
#   ./run.sh          set up everything (first time only) and start the app
#   ./run.sh test     set up everything and run the automated tests
#
# Gemini API key: the first run asks for it (input hidden) and saves it in
# .env, which is never committed. Press Enter to skip: the app still works
# and uses a rule-based action list. You can also pass it without a prompt:
#   GEMINI_API_KEY=your_key ./run.sh
#
# Options: PORT=8080 ./run.sh   |   PYTHON=python3.12 ./run.sh

set -euo pipefail

cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
PORT="${PORT:-8000}"

fail() {
    echo "ERROR: $*" >&2
    exit 1
}

# 1. Python 3.10 or newer
command -v "$PYTHON" >/dev/null 2>&1 || fail "$PYTHON not found. Install Python 3.10 or newer."

"$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
    || fail "Python 3.10 or newer is needed (found $("$PYTHON" --version 2>&1))."

# 2. Virtual environment (created once)
if [ ! -x venv/bin/python ]; then
    echo "==> Creating virtual environment in ./venv"
    "$PYTHON" -m venv venv \
        || fail "Could not create a virtual environment. On Ubuntu/Debian: sudo apt install python3-venv"
fi

# shellcheck disable=SC1091
source venv/bin/activate

# 3. Dependencies (installed again only when requirements.txt changes)
REQ_HASH="$(python -c 'import hashlib; print(hashlib.sha256(open("requirements.txt", "rb").read()).hexdigest())')"

if [ "$(cat venv/.requirements-hash 2>/dev/null || true)" != "$REQ_HASH" ]; then
    echo "==> Installing dependencies"
    python -m pip install --quiet --upgrade pip
    python -m pip install --quiet -r requirements.txt \
        || fail "pip install failed. Behind a proxy? Set HTTPS_PROXY (with your login if needed) and try again."
    echo "$REQ_HASH" > venv/.requirements-hash
fi

# 4. Tests only?
if [ "${1:-}" = "test" ]; then
    echo "==> Running tests"
    exec python -m pytest
fi

# 5. Gemini API key (asked once, saved in .env)
if [ ! -f .env ]; then
    KEY="${GEMINI_API_KEY:-}"

    if [ -z "$KEY" ] && [ -t 0 ]; then
        echo
        echo "Gemini API key (free at https://aistudio.google.com/apikey)."
        echo "Press Enter to skip: the app then uses a rule-based action list."
        read -r -s -p "API key: " KEY
        echo
    fi

    (umask 077 && printf 'GEMINI_API_KEY=%s\n' "$KEY" > .env)

    if [ -n "$KEY" ]; then
        echo "==> Saved the key in .env (not committed to Git)"
    else
        echo "==> No key given: using the rule-based action list (edit .env to add one later)"
    fi
fi

# 6. Start the app
echo
echo "==> Starting the app. Open:  http://127.0.0.1:${PORT}/ui/"
echo "    API docs:                http://127.0.0.1:${PORT}/docs"
echo "    Stop with Ctrl+C."
echo

exec python -m uvicorn backend.app.main:app --host 127.0.0.1 --port "$PORT"
