# Business Kundli

Business Kundli checks a business name or pasted message against a fictional local
registry, GST register, regulator snapshot, and public footprint. It can run
without the pivot engine, campaign detection, or the Case File code.

## Launch

From the repository root with the existing dependencies installed
(`python -m pip install -r requirements.txt`), run:

```sh
python -m streamlit run pages/2_Business_Kundli.py --browser.gatherUsageStats=false
```

Business Kundli also appears in the sidebar when launching the main app with
`bash run.sh`. The page works offline with the dependencies installed.

## Demo inputs

**Corroborated (95/100)**

```text
Business: Aurora Tin Capital
Sender website: aurora-tin.example
Registration ID: DEMO-REG-AURORA
SEBI-registered. SEBI ID: DEMO-SEBI-AURORA
```

**Likely impersonation (0/100)**

```text
Business: Aurora Tin Capital
Sender website: aurora-tin-offers.example
We are SEBI-registered. SEBI ID: DEMO-SEBI-AURORA
```

Both messages name a firm with a fictional active SEBI record. The second
sender's website conflicts with the recorded domain. The report shows the
registry match and the sender mismatch as separate findings. For a same-name
example, enter `Mica Harbor Services`. Add
`Sender website: mica-harbor-south.example` on its own line to resolve the
south business in the local data.

## How checks work

- The checker folds case and normalizes Unicode and punctuation in business
  names. A labeled `Business:`, `Company:`, or `Firm:` line is matched as a
  complete name. Otherwise the checker looks for known names as whole phrases.
- Multiple name matches remain visible. A known website or claimed ID can
  select one candidate when the recognized details agree. Conflicting details
  leave the match unresolved.
- Use a `Sender website:` or `Website:` field to specify which website to
  check. Without a labeled field, the checker considers hostnames found in
  pasted text. It compares exact hostnames after folding case and removing
  `www.` and a trailing DNS dot. URL paths and redirects are outside the
  comparison. Hostnames are parsed as text and never contacted.
- `Registration ID:`, `GST ID:`, `SEBI ID:`, and affirmative
  `SEBI-registered` or `registered with SEBI` claims are recognized.
  This is a rule-based extractor for the demo's input formats.
- Each performed check cites the local source and any relevant record IDs.
  **Found** indicates a supporting record or a record whose status is
  explicitly reported. **Not found** indicates no support for that check in
  the snapshot, including contradictory sender evidence. **Not checked**
  means the input lacked the relevant claim or the business could not be
  resolved for that comparison.

## Scoring

| Evidence | Points |
| --- | ---: |
| Active business registry record | +25 |
| Active GST record | +15 |
| Active SEBI record | +15 |
| Recorded public footprint | +10 |
| Supplied website matches the footprint | +20 |
| Each claimed ID that matches an active record | +5 |

A conflicting sender zeroes all points, including a genuine-in-world firm's
record points. For an active firm that gives **Likely impersonation**. A known
closed firm receives **Closed business** and a score capped at 20. An
unresolved sender or unsupported claim caps the score at 49. **Corroborated**
requires a matching sender and at least 70 points. Cases without sufficient
or unambiguous evidence receive **Unverified**. The score is bounded to
0–100 and is a heuristic on the fictional snapshot. It cannot verify a
real organization or determine fraud.

## Verify

```sh
python -m unittest discover -s tests/kundli
```

The tests exercise 13 scenarios, source citations, score arithmetic, input
handling, and the standalone Streamlit page. Expected outcomes are in
`tests/kundli/scenarios.json`. The engine reads its four reference files in
`data/kundli/` and does not load the scenario expectations.
