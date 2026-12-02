#!/usr/bin/env bash
# Run the whole plugin test suite inside a real QGIS (official qgis/qgis image), headless.
#   qgis_plugin/scripts/qgis_docker_test.sh                 # qgis/qgis:latest
#   QGIS_IMAGE=qgis/qgis:ltr qgis_plugin/scripts/qgis_docker_test.sh -k load_outputs
# The repository is mounted read-only; tests write only to their own temporary folders.
set -euo pipefail
IMAGE="${QGIS_IMAGE:-qgis/qgis:latest}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
docker run --rm \
  -v "$ROOT":/repo:ro -w /repo \
  -e QT_QPA_PLATFORM=offscreen -e PYTHONDONTWRITEBYTECODE=1 -e HOME=/tmp \
  "$IMAGE" bash -c '
    set -e
    python3 -c "import pytest" 2>/dev/null || python3 -m pip install -q --break-system-packages pytest \
      || (apt-get update -qq && apt-get install -y -qq python3-pytest)
    python3 -c "from qgis.core import Qgis; print(\"QGIS\", Qgis.version())"
    python3 -m pytest -q -p no:cacheprovider -c /dev/null --rootdir /repo qgis_plugin/tests "$@"
  ' _ "$@"
