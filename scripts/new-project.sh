#!/usr/bin/env bash
# Generate a new Java + Spring Boot + GraalVM native project from template/.
# See scripts/new-project.py --help and README.md for all flags.
set -euo pipefail
exec python3 "$(cd "$(dirname "$0")" && pwd)/new-project.py" "$@"
