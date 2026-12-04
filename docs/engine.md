# ScamSutra Part A engine

The fictional world contains 360 indicators, including 300 members of three
campaigns, with 358 local observations. The file `data/world/example_seeds.json`
is the source for the interface's example inputs. All values and observations
are synthetic. The engine uses the Python 3.11+ standard library and local
files.

## Integration

```python
from pathlib import Path

from scamsutra.pivot import investigate
from scamsutra.world import load_world

# Use the absolute path to your checkout.
repo_root = Path("/path/to/ScamSutra")
world = load_world(repo_root / "data" / "world")
result = investigate("check-993297.example", world)
```

Load once and reuse the returned index for multiple investigations.
`load_world` accepts a string or a Path to the world directory. The directory
must contain `indicators.json` and `observations.json`. The loader validates
`example_seeds.json` when it is present. It raises `ValueError` for invalid
data and `OSError` for files it cannot read. `data/answer_key.json` supplies
campaign membership, decoys, and expectations for evaluation. The investigation
uses only the world index.

Seed normalization trims surrounding whitespace, folds domain and UPI case,
removes a domain's final DNS dot, and ignores spaces, hyphens, and placeholder
letter case in phone inputs. Supported phone syntax includes the generated
`+91-XXXX-0007` format and 7–15 digit numeric inputs with an optional plus.
Results preserve the stored fictional indicator value. A recognized input
shape that has no matching indicator returns `unknown_seed`. Inputs outside
the supported shapes return `invalid_seed`. Both return a null seed and empty
indicator and link arrays.

A known seed returns `ok`. Its indicator has an empty path and null
association confidence. An isolated seed returns just that indicator and no
links. Context-only endpoints also have an empty path and null confidence
unless an eligible path reaches them independently.

## Confidence and traversal

| Observation relation | Direct confidence and eligibility |
| --- | --- |
| `presented_certificate`, `payment_to` | High and traversable when the certificate or payment handle is observed on at most three distinct domains. |
| `listed_phone` | Medium and traversable when the number is observed on at most three distinct domains. A listed contact has weaker attribution than a presented certificate or payment destination in this world. |
| Any of the three above with more than three distinct domains | Low and context only. |
| `hosted_on`, `uses_kit`, `embeds_tracker` | Low and context only. Hosting, page kits, and tracking IDs can be shared by unrelated domains. |

A typed link groups observations with the same subject, relation, and object.
Confidence depends on the relation and the number of distinct observed domains.
Repeated observations preserve their provenance without adding distinct domains
or changing the confidence. Each evidence entry identifies the corresponding
record by `observations.json#<observation_id>` and carries its UTC timestamp.

The engine traverses eligible links in either direction and visits each
indicator at most once per search. It chooses the fewest hops among all-high
paths when one exists. Otherwise it chooses the fewest hops among eligible
paths, which can include medium links. Sorted link groups break ties
deterministically. Association confidence is the weakest direct confidence
on the chosen path. Returned path IDs follow traversal order from the seed.
Context links appear only when at least one endpoint was reached by eligible
traversal or is the seed. The search cannot continue from a context-only
endpoint through weak links.

This rubric uses distinctiveness within the supplied snapshot. An incomplete
snapshot can undercount how widely a clue is used, and a rule-based confidence
label does not establish ownership. The loader accepts the typed relations in
the table. Input values and evidence are never queried online.

## Reproduce and verify

Run from the repo root.

```sh
python scripts/generate_world.py
python -m unittest discover -s tests/engine
```

The generator uses a fixed seed. Pass `--data-dir` to write a separate copy.
The test suite compares generated JSON byte for byte, checks all working seed
types and their evidence paths, exercises all three decoys, and runs against a
copy of the world without an answer key.

## Measured results

Python 3.12.14 on Linux x86_64. Each seed was measured 30 times with
`time.perf_counter`. Every measurement includes loading a fresh world index and
running the investigation. Python startup and JSON serialization of the result
are outside the measurement. The 10-second requirement was met in all trials.

| Seed kind | Example seed | Campaign indicators reached | Context-only indicators | Median | Slowest |
| --- | --- | ---: | ---: | ---: | ---: |
| Domain | `check-993297.example` | 100 | 3 | 4.105 ms | 6.573 ms |
| UPI | `ref918418@dummypsp` | 100 | 2 | 4.241 ms | 5.998 ms |
| Phone | `+91-XXXX-0047` | 100 | 2 | 3.943 ms | 5.936 ms |
