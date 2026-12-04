#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*)
        PYTHON=.venv/Scripts/python.exe
        if [[ ! -f "$PYTHON" ]]; then
            if [[ -d .venv ]]; then
                echo 'Existing .venv is incompatible. Remove only .venv and retry.' >&2; exit 1
            fi
            py -3 -m venv .venv
        fi
        ;;
    *)
        PYTHON=.venv/bin/python
        if [[ ! -x "$PYTHON" ]]; then python3 -m venv .venv; fi
        ;;
esac
if ! "$PYTHON" -c 'import sys; assert sys.version_info >= (3, 11)' 2>/dev/null; then
    echo 'Python 3.11 or newer is required.' >&2; exit 1
fi
if ! "$PYTHON" -c 'from importlib.metadata import version; import streamlit, reportlab, graphviz; assert version("streamlit") == "1.45.1" and version("reportlab") == "4.4.9" and version("graphviz") == "0.20.3"' 2>/dev/null; then
    "$PYTHON" -m pip install --only-binary=:all: -r requirements.txt || { echo 'Dependency installation failed. Check Python compatibility and internet access.' >&2; exit 1; }
fi
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
exec "$PYTHON" -m streamlit run app.py --server.address=127.0.0.1 --server.headless=true --browser.gatherUsageStats=false "$@"
