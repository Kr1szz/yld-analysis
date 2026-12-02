#!/usr/bin/env bash
# Run the plugin test suite against a locally installed QGIS, headless.
#   qgis_plugin/scripts/qgis_local_test.sh                     # QGIS in /opt/qgis-git (qgis-git package) or /usr
#   QGIS_PREFIX_PATH=/usr qgis_plugin/scripts/qgis_local_test.sh -k load_outputs
# Needs a Python that sees QGIS's bindings and has pytest; by default the repository's .venv-qgis, created with
#   python3 -m venv --system-site-packages .venv-qgis && .venv-qgis/bin/pip install pytest
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
if [[ -z "${QGIS_PREFIX_PATH:-}" ]]; then
  for p in /opt/qgis-git /usr; do
    if [[ -d "$p/share/qgis/python/qgis" ]]; then QGIS_PREFIX_PATH="$p"; break; fi
  done
fi
: "${QGIS_PREFIX_PATH:?QGIS not found; set QGIS_PREFIX_PATH}"
PY="${QGIS_PYTHON:-$ROOT/.venv-qgis/bin/python}"
export QGIS_PREFIX_PATH QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$QGIS_PREFIX_PATH/share/qgis/python:$QGIS_PREFIX_PATH/share/qgis/python/plugins${PYTHONPATH:+:$PYTHONPATH}"
cd "$ROOT"
"$PY" -c "from qgis.core import Qgis; print('QGIS', Qgis.version(), 'prefix', '$QGIS_PREFIX_PATH')"
exec "$PY" -m pytest -q -p no:cacheprovider qgis_plugin/tests "$@"
