"""Check business and sender claims against a fictional, offline snapshot."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit


DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "kundli"
SOURCES = ("registry", "gst", "regulator", "footprint")
FOUND, NOT_FOUND, NOT_CHECKED = "Found", "Not found", "Not checked"
MAX_INPUT = 4000
WEIGHTS = {"registry": 25, "gst": 15, "regulator": 15, "footprint": 10, "sender": 20}
CLAIM_POINTS = 5
CORROBORATED_MIN = 70
NAME_LINE = re.compile(r"^[ \t]*(?:business(?: name)?|company(?: name)?|firm)[ \t]*:[ \t]*(.+)$", re.I | re.M)
HOST = re.compile(r"(?<![a-z0-9_.@-])(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}(?![a-z0-9_@-]|\.[a-z0-9-])", re.I)
WEBSITE_LINE = re.compile(
    r"^[ \t]*(?:sender(?: website| domain)?|website|site|domain)[ \t]*:[ \t]*(.+)$",
    re.I | re.M,
)
WEB_URL = re.compile(r'https?://[^\s<>()"]+', re.I)
CLAIM_PATTERNS = {
    "registry": re.compile(r"\b(?:registration|registry|reg)\s*(?:id|number|no\.?)\s*[:#=-]?\s*([a-z0-9][a-z0-9/-]*)", re.I),
    "gst": re.compile(r"\b(?:gstin|gst\s*(?:id|number|no\.?))\s*[:#=-]?\s*([a-z0-9][a-z0-9/-]*)", re.I),
    "regulator": re.compile(r"\bsebi\s*(?:id|number|no\.?|registration\s*(?:id|number))\s*[:#=-]?\s*([a-z0-9][a-z0-9/-]*)", re.I),
}
SEBI_CLAIM = re.compile(r"\b(?:sebi[-\s]+registered|registered\s+with\s+sebi)\b", re.I)
NEGATED_CLAIM = re.compile(r"\b(?:not|never)\s+(?:currently\s+)?$", re.I)


@dataclass(frozen=True)
class ReferenceData:
    records: dict
    by_business: dict
    domains: dict
    names: dict


def normalize_name(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.findall(r"[^\W_]+", text))


def _host(value):
    return value.lower().removesuffix(".").removeprefix("www.")


def load_reference_data(path=DATA_DIR):
    """Read and validate the four fictional sources."""
    path = Path(path)
    records, by_business, domains, names = {}, {}, {}, {}
    for source in SOURCES:
        file = path / f"{source}.json"
        try:
            rows = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"Cannot load {file}: {exc}") from exc
        if not isinstance(rows, list):
            raise ValueError(f"{file} must contain a list of records.")
        records[source], by_business[source] = {}, {}
        for row in rows:
            valid = isinstance(row, dict) and all(
                isinstance(row.get(key), str) and re.fullmatch(r"DEMO-[A-Z0-9-]+", row[key])
                for key in ("id", "business_id")
            )
            if not valid:
                raise ValueError(f"{file} contains an invalid fictional record or business ID.")
            identifier, business = row["id"], row["business_id"]
            if identifier in records[source] or business in by_business[source]:
                raise ValueError(f"{file} contains a duplicate ID or business: {identifier}.")
            if source == "registry":
                name = row.get("name")
                if not isinstance(name, str) or not normalize_name(name) or row.get("status") not in ("active", "closed"):
                    raise ValueError(f"{file} contains an invalid business name or status: {identifier}.")
                names.setdefault(normalize_name(name), []).append(business)
            elif business not in by_business["registry"]:
                raise ValueError(f"{file} links {identifier} to an unknown business.")
            if source == "gst" and row.get("status") not in ("active", "cancelled"):
                raise ValueError(f"{file} contains an invalid GST status: {identifier}.")
            if source == "regulator" and (row.get("authority"), row.get("status")) not in (
                ("SEBI", "active"), ("SEBI", "inactive"),
            ):
                raise ValueError(f"{file} contains an invalid regulator record: {identifier}.")
            if source == "footprint":
                hosts = row.get("domains")
                if not isinstance(hosts, list) or not hosts:
                    raise ValueError(f"{file} needs domains for {identifier}.")
                for host in hosts:
                    if not isinstance(host, str) or not HOST.fullmatch(host) or not _host(host).endswith(".example"):
                        raise ValueError(f"{file} contains an invalid fictional domain for {identifier}.")
                    if _host(host) in domains:
                        raise ValueError(f"{file} contains a duplicate domain: {host}.")
                    domains[_host(host)] = row
            records[source][identifier] = row
            by_business[source][business] = row
    return ReferenceData(records, by_business, domains, names)


def _candidates(text, data):
    declared = NAME_LINE.findall(text)
    if declared:
        return sorted({business for name in declared for business in data.names.get(normalize_name(name), [])})
    normalized = normalize_name(text)
    return sorted({
        business for name, ids in data.names.items()
        if f" {name} " in f" {normalized} "
        for business in ids
    })


def _websites(text):
    # An explicit sender/website field takes precedence over links elsewhere.
    fields = WEBSITE_LINE.findall(text)
    sample = "\n".join(fields) if fields else text
    hosts = set()
    for match in WEB_URL.finditer(sample):
        try:
            host = urlsplit(match.group()).hostname
        except ValueError:
            continue
        if host and HOST.fullmatch(host.removesuffix(".")):
            hosts.add(_host(host))
    hosts.update(_host(match.group()) for match in HOST.finditer(WEB_URL.sub(" ", sample)))
    return sorted(hosts)


def _extract(text):
    claims = {
        source: sorted({value.upper() for value in pattern.findall(text)})
        for source, pattern in CLAIM_PATTERNS.items()
    }
    sebi = any(
        not NEGATED_CLAIM.search(text[max(0, match.start() - 24):match.start()])
        for match in SEBI_CLAIM.finditer(text)
    )
    return _websites(text), claims, sebi


def _resolve(candidates, hosts, claims, data):
    if len(candidates) <= 1:
        return candidates[0] if candidates else None
    owners = {data.domains[host]["business_id"] for host in hosts if host in data.domains}
    for source, ids in claims.items():
        owners.update(
            data.records[source][identifier]["business_id"]
            for identifier in ids if identifier in data.records[source]
        )
    if len(owners) == 1:
        owner = next(iter(owners))
        if owner in candidates:
            return owner
    return None


def _finding(check, status, detail, source, *records, points=0):
    citations = [
        {"source": f"data/kundli/{source}.json", "record_id": record["id"]}
        for record in records
    ]
    if not citations and status != NOT_CHECKED:
        citations.append({"source": f"data/kundli/{source}.json", "record_id": None})
    return {"check": check, "status": status, "detail": detail, "citations": citations, "points": points}


def _entity_findings(data, candidates, business):
    registry = data.by_business["registry"]
    if not candidates:
        findings = [_finding("Business registry", NOT_FOUND, "No named business matched the local registry.", "registry")]
    elif business is None:
        findings = [_finding("Business registry", FOUND, "Several firms share the name or are mentioned. The available identifiers do not resolve one firm.", "registry", *(registry[item] for item in candidates))]
    else:
        record = registry[business]
        findings = [_finding(
            "Business registry", FOUND, f"{record['name']} has a registry record marked {record['status']}.",
            "registry", record, points=WEIGHTS["registry"] if record["status"] == "active" else 0,
        )]
    labels = {"gst": "GST reference", "regulator": "SEBI reference", "footprint": "Public footprint"}
    for source, label in labels.items():
        record = data.by_business[source].get(business)
        if business is None:
            findings.append(_finding(label, NOT_CHECKED, "A unique business must be identified before this record can be checked.", source))
        elif record is None:
            findings.append(_finding(label, NOT_FOUND, "The local source has no record for this business.", source))
        elif source == "footprint":
            domains = ", ".join(record["domains"])
            findings.append(_finding(label, FOUND, f"Recorded business website: {domains}.", source, record, points=WEIGHTS[source]))
        else:
            status = record["status"]
            findings.append(_finding(label, FOUND, f"The local record is marked {status}.", source, record, points=WEIGHTS[source] if status == "active" else 0))
    return findings


def _sender_finding(data, business, hosts):
    label = "Sender website identity"
    if not hosts:
        return "unchecked", _finding(label, NOT_CHECKED, "No website hostname was supplied.", "footprint")
    if business is None:
        return "unresolved", _finding(label, NOT_CHECKED, "A unique business is required to compare the supplied website identity.", "footprint")
    footprint = data.by_business["footprint"].get(business)
    owners = {data.domains[host]["id"]: data.domains[host] for host in hosts if host in data.domains}
    witnesses = list(owners.values())
    if footprint is not None and footprint["id"] not in owners:
        witnesses.insert(0, footprint)
    foreign = any(record["business_id"] != business for record in owners.values())
    if footprint is None and not foreign:
        return "unresolved", _finding(label, NOT_FOUND, "No recorded website is available for comparison.", "footprint")
    matching = all(host in data.domains and data.domains[host]["business_id"] == business for host in hosts)
    if matching:
        return "matched", _finding(label, FOUND, "Every supplied website hostname matches this business's local record.", "footprint", *witnesses, points=WEIGHTS["sender"])
    expected = ", ".join(footprint["domains"]) if footprint else "none on record"
    observed = ", ".join(hosts)
    names = sorted({
        data.by_business["registry"][record["business_id"]]["name"]
        for record in owners.values() if record["business_id"] != business
    })
    ownership = f" A supplied website is recorded for: {', '.join(names)}." if names else ""
    return "conflict", _finding(
        label, NOT_FOUND, f"Supplied website(s): {observed}. Recorded for this business: {expected}.{ownership}",
        "footprint", *witnesses,
    )


def _claim_findings(data, business, claims, sebi):
    findings = []
    labels = {"registry": "Claimed registration ID", "gst": "Claimed GST ID", "regulator": "Claimed SEBI ID"}
    for source, label in labels.items():
        ids = claims[source]
        if not ids:
            findings.append(_finding(label, NOT_CHECKED, "No identifier of this type was supplied.", source))
            continue
        for identifier in ids:
            record = data.records[source].get(identifier)
            witnesses = [record] if record else []
            if record is None:
                findings.append(_finding(label, NOT_FOUND, f"{identifier} is absent from the local source.", source))
            elif business is None:
                findings.append(_finding(label, NOT_CHECKED, "An identifier exists, but a unique named business is needed to verify the claim.", source))
            elif record["business_id"] != business:
                expected = data.by_business[source].get(business)
                if expected:
                    witnesses.append(expected)
                findings.append(_finding(label, NOT_FOUND, f"{identifier} belongs to a different business in the local source.", source, *witnesses))
            else:
                active = record["status"] == "active"
                findings.append(_finding(label, FOUND, f"{identifier} matches the named business and is marked {record['status']}.", source, record, points=CLAIM_POINTS if active else 0))
    label = "Claimed SEBI registration"
    record = data.by_business["regulator"].get(business)
    if not sebi:
        findings.append(_finding(label, NOT_CHECKED, "No affirmative SEBI registration claim was detected.", "regulator"))
    elif business is None:
        findings.append(_finding(label, NOT_CHECKED, "A unique business is required to check this claim.", "regulator"))
    elif record is None:
        findings.append(_finding(label, NOT_FOUND, "No SEBI record supports the claim for the named business.", "regulator"))
    elif record["status"] != "active":
        findings.append(_finding(label, NOT_FOUND, "The named business's SEBI record is inactive.", "regulator", record))
    else:
        findings.append(_finding(label, FOUND, "An active fictional SEBI record supports this claim about the named entity. Sender identity is checked separately.", "regulator", record))
    return findings


def assess_business(text, data):
    """Return a JSON-compatible report for a name or pasted message."""
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_INPUT:
        raise ValueError(f"Enter a business name or message of 1–{MAX_INPUT} characters.")
    hosts, claims, sebi = _extract(text)
    candidates = _candidates(text, data)
    business = _resolve(candidates, hosts, claims, data)
    registry = data.by_business["registry"]
    sender, sender_finding = _sender_finding(data, business, hosts)
    claim_findings = _claim_findings(data, business, claims, sebi)
    findings = [*_entity_findings(data, candidates, business), sender_finding, *claim_findings]
    adjustments = []
    verdict = "Unverified"
    if sender == "conflict":
        for finding in findings:
            finding["points"] = 0
        adjustments.append({"reason": "Conflicting sender identity blocks all entity and claim points.", "points": 0})
        if registry[business]["status"] == "active":
            verdict = "Likely impersonation"
    raw_score = sum(finding["points"] for finding in findings)
    if business is not None and registry[business]["status"] == "closed":
        verdict = "Closed business"
        limit, reason = 20, "The business is marked closed."
    elif sender == "unresolved" or any(finding["status"] == NOT_FOUND for finding in claim_findings):
        limit, reason = 49, "A supplied identity or claim remains unsupported."
    else:
        limit, reason = 100, "The score is bounded at 100."
    score = min(raw_score, limit)
    if raw_score > score:
        adjustments.append({"reason": reason, "points": score - raw_score})
    if score >= CORROBORATED_MIN and sender == "matched" and verdict == "Unverified":
        verdict = "Corroborated"
    return {
        "business": registry.get(business),
        "candidates": [registry[item] for item in candidates],
        "sender": {"state": sender, "websites": hosts},
        "findings": findings,
        "score": score,
        "adjustments": adjustments,
        "verdict": verdict,
    }
