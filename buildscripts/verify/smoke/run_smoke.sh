#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")/../.."
exec .venv/bin/python3 verify/smoke/compare.py "$@"
