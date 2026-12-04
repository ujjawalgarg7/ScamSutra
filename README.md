# ScamSutra

An offline investigation console for a fictional scam-infrastructure graph. ScamSutra traces evidence-backed associations from a domain, UPI handle or phone placeholder, distinguishes weak context from traversable evidence, and exports a reproducible investigation record. Associations are leads, not proof of fraud, identity or ownership. No real indicators, API keys or live lookups are used.

## Start locally

Python 3.11+ (standard CPython), Bash, and the pinned packages in `requirements.txt`. Initial setup may require internet; subsequent investigations and exports work offline.

```bash
git clone https://github.com/ujjawalgarg7/ScamSutra.git
cd ScamSutra
bash run.sh
```

The launcher uses `.venv/bin/python` on Linux/macOS/WSL and `.venv/Scripts/python.exe` on Windows Git Bash (using the Windows `py` launcher when creating a new environment). Open http://127.0.0.1:8501. Choose an example and click **Investigate**. Live mode is the default. If the engine or data are missing, the UI reports the problem; it never silently falls back to fixture mode.

For standalone UI demonstration:

```bash
SCAMSUTRA_MODE=fixture bash run.sh
```

Fixture seed: `notice-17.example`. It has two associated indicators, two traversable links and one context-only link. The fixture is visibly labeled and accepts only its sample seed.

## Implemented scope

- **Part A — Pivot engine:** deterministic synthetic world, domain/UPI/phone normalization, graph indexing, multi-hop traversal, evidence provenance, confidence labels, weak-link exclusion, and invalid/unknown/isolated seed handling.
- **Part C — Evidence packs:** Streamlit investigation console, separate traversable/context-only evidence, association paths, dated UTC timeline, review actions, PDF and JSON downloads derived from the same case object. Graphs show a seed-centered neighborhood for large results; the tables and exports always retain the full investigation.
- Optional official Part B is not claimed as implemented.

## World and confidence

`data/world/` contains 360 unique indicators, including 300 members of three fictional campaigns (100 each), and 358 observations. Kinds: domain (140), phone (68), UPI (60), certificate (60), IP (13), kit (10), tracker (9). Decoy traps exercise shared hosting, kit reuse and noisy trackers. Domains use `.example`, IPs use documentation ranges, UPI handles use a dummy provider and phone values are non-routable placeholders.

`data/answer_key.json` is separate and used for evaluation only. The runtime engine does not read it. Distinctive low-frequency certificates and payment handles are high confidence; low-frequency listed phones are medium confidence. Shared hosting, kits, trackers and high-frequency clues are low confidence/context only. Duplicate observations do not increase confidence. The engine prefers an all-high path when available, otherwise an eligible shortest path; association confidence is the weakest direct confidence on that path. See [engine documentation](docs/engine.md) for the detailed rubric.

## Live examples and measured results

| Type | Seed | Associated indicators (excluding seed) | Context-only indicators | Links | Cold investigation estimate |
| --- | --- | ---: | ---: | ---: | ---: |
| Domain | `check-993297.example` | 99 | 3 | 102 | 0.0067 s |
| UPI | `ref918418@dummypsp` | 99 | 2 | 101 | 0.0082 s |
| Phone | `+91-XXXX-0047` | 99 | 2 | 101 | 0.0084 s |

Measured on the merged source with the final audit fixes using Python 3.13 on Linux. Cold estimates add world loading (0.0058 s) to investigation time, excluding interpreter startup, UI rendering and exports. All three smoke checks generated valid PDF headers and JSON round-tripped to the same case. All three met the 10-second investigation target. An additional audit compared all 240 supported campaign seeds with their answer-key membership; each recovered exactly its own campaign in the committed synthetic world. These are synthetic benchmark results, not a real-world accuracy claim.

## Verify

After initial setup, stop Streamlit with Ctrl+C and activate the environment:

```bash
# Linux/macOS/WSL
source .venv/bin/activate
# Windows Git Bash (use this instead on Windows)
# source .venv/Scripts/activate
python -m unittest discover -s tests/engine -v
python -m unittest discover -s tests/app -v
PYTHONPATH=. python tests/app/live_smoke.py
```

The final audit ran 11/11 engine tests successfully, plus 12 application tests successfully and one skipped Streamlit AppTest (Streamlit unavailable in the audit environment). All three live smoke checks passed. The earlier Windows fixture run passed 12/12 application tests before the final graph improvement. Re-run the application suite and check all three live examples and download controls locally for final UI verification. The launcher passed Bash syntax validation; Windows execution of the revised launcher remains to be checked.

Regenerate the deterministic dataset using `python scripts/generate_world.py`. The generator writes LF line endings and Git attributes preserve these for byte-for-byte reproducibility across platforms. Tests exercise the world without the answer key.

## Outputs and limitations

- Fixture example downloads: [PDF](samples/sample_evidence.pdf) and [JSON](samples/sample_evidence.json).
- `app.py` calls `load_world` and `investigate`, then `make_case_file`, `render_pdf` and `render_json`.
- The case preserves indicator and observation IDs, reasons, confidence, UTC timestamps, paths and local source references; timeline observations are sorted and deduplicated by ID.
- Confidence is qualitative and not a probability. Synthetic benchmark structure is simpler than real networks, and weak links are never traversed. Large PDF reports can span many pages; JSON is better suited to machine processing. The graph is a display subset for large cases, not a change to the evidence. Restart the app to reload changed world data.

## Team ownership

Teammate A: synthetic dataset, generation, world loader, pivot engine, engine tests and engine documentation. Teammate B: app, case file, exports, fixtures, app tests, startup and README. Git history records the respective contributions.
