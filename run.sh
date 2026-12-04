#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if ! python3 -c 'import sys; assert sys.version_info >= (3, 11)' 2>/dev/null; then
  echo 'Python 3.11 or newer is required.' >&2; exit 1
fi
if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv; fi
# Install only if the pinned dependencies are absent or different.
if ! .venv/bin/python -c 'from importlib.metadata import version; import streamlit, reportlab, graphviz; assert version("streamlit") == "1.45.1" and version("reportlab") == "4.4.9" and version("graphviz") == "0.20.3"' 2>/dev/null; then
  .venv/bin/python -m pip install -r requirements.txt || { echo 'Dependency installation failed. Connect to the internet for the initial setup.' >&2; exit 1; }
fi
exec .venv/bin/python -m streamlit run app.py --server.address=127.0.0.1 --server.headless=true --browser.gatherUsageStats=false "$@"
