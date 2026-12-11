#!/usr/bin/env sh
# SpendWise: stop everything (the data is kept).
cd "$(dirname "$0")" && docker compose stop
