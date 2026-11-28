#!/bin/sh
export PYTHONDONTWRITEBYTECODE=1
exec python3 /app/lib/telegramor/main.py "$@"
