#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")/../.."
if [[ " $* " == *" --upgrade "* ]]; then
    for tool in ffmpeg brotli zstd openssl; do
        command -v "$tool" >/dev/null || { echo "missing fixture tool: $tool" >&2; exit 1; }
    done
fi
exec .venv/bin/python3 verify/smoke/compare.py "$@"
