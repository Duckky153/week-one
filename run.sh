#!/bin/sh
# Shows the page on this machine: http://127.0.0.1:8765/
cd "$(dirname "$0")" || exit 1
exec python3 weekone.py serve
