"""Validate and index the local fictional observation records."""

from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import re


SEED_KINDS = frozenset({"domain", "upi", "phone"})
KINDS = SEED_KINDS | {"ip", "certificate", "tracker", "kit"}
RELATION_KINDS = {
    "presented_certificate": ("domain", "certificate"),
    "payment_to": ("domain", "upi"),
    "listed_phone": ("domain", "phone"),
    "hosted_on": ("domain", "ip"),
    "uses_kit": ("domain", "kit"),
    "embeds_tracker": ("domain", "tracker"),
}
DOMAIN_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
DOMAIN = re.compile(rf"(?:{DOMAIN_LABEL}\.)+[a-z](?:[a-z0-9-]{{0,61}}[a-z0-9])?")
UPI = re.compile(r"[a-z0-9][a-z0-9._-]{0,127}@[a-z][a-z0-9]{0,63}")
PHONE = re.compile(r"(?:\+91XXXX[0-9]{4}|\+?[1-9][0-9]{6,14})")
UTC_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|\+00:00)"
)


@dataclass(frozen=True, slots=True)
class Indicator:
    id: str
    kind: str
    value: str


@dataclass(frozen=True, slots=True)
class Observation:
    id: str
    subject_id: str
    relation: str
    object_id: str
    observed_at: str
    source_ref: str


@dataclass(frozen=True, slots=True)
class World:
    indicators: dict[str, Indicator]
    seeds: dict[tuple[str, str], str]
    observations: dict[tuple[str, str, str], tuple[Observation, ...]]
    neighbors: dict[str, frozenset[str]]


def normalize_seed(seed: str) -> tuple[str, str] | None:
    if not isinstance(seed, str):
        return None
    value = seed.strip().lower()
    if UPI.fullmatch(value):
        return "upi", value
    domain = value.removesuffix(".")
    if len(domain) <= 253 and DOMAIN.fullmatch(domain):
        return "domain", domain
    phone = value.replace(" ", "").replace("-", "").upper()
    if PHONE.fullmatch(phone):
        return "phone", phone
    return None


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise OSError(f"Cannot read {path}: {exc.strerror}") from exc
    except ValueError as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc}") from exc


def _records(path: Path, fields: tuple[str, ...]):
    records = _read_json(path)
    if not isinstance(records, list):
        raise ValueError(f"{path} must contain a JSON array")
    seen_ids = set()
    for index, record in enumerate(records):
        where = f"{path} row {index + 1}"
        if not isinstance(record, dict):
            raise ValueError(f"{where} must be an object")
        for field in fields:
            value = record.get(field)
            if not isinstance(value, str) or not value or value != value.strip():
                raise ValueError(f"{where} needs a nonblank {field} string")
        identifier = record["id"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", identifier):
            raise ValueError(f"{where} has an invalid ID {identifier!r}")
        if identifier in seen_ids:
            raise ValueError(f"{where} has duplicate ID {identifier!r}")
        seen_ids.add(identifier)
        yield where, {field: record[field] for field in fields}


def load_world(path: str | Path) -> World:
    """Load indicators and observations from a world directory."""
    path = Path(path)
    indicators = {}
    seeds = {}
    values = set()
    for where, record in _records(path / "indicators.json", ("id", "kind", "value")):
        indicator = Indicator(**record)
        if indicator.kind not in KINDS:
            raise ValueError(f"{where} has unsupported kind {indicator.kind!r}")
        key = (indicator.kind, indicator.value)
        if indicator.kind in SEED_KINDS:
            key = normalize_seed(indicator.value)
            if key is None or key[0] != indicator.kind:
                raise ValueError(f"{where} has an invalid {indicator.kind} value")
            seeds[key] = indicator.id
        if key in values:
            raise ValueError(f"{where} has duplicate canonical indicator value {key[1]!r}")
        values.add(key)
        indicators[indicator.id] = indicator

    groups = {}
    neighbors = {identifier: set() for identifier in indicators}
    fields = ("id", "subject_id", "relation", "object_id", "observed_at", "source_ref")
    for where, record in _records(path / "observations.json", fields):
        observation = Observation(**record)
        subject = indicators.get(observation.subject_id)
        obj = indicators.get(observation.object_id)
        if subject is None or obj is None:
            raise ValueError(f"{where} refers to an unknown indicator endpoint")
        if RELATION_KINDS.get(observation.relation) != (subject.kind, obj.kind):
            raise ValueError(f"{where} has unsupported relation or endpoint kinds")
        try:
            if not UTC_TIMESTAMP.fullmatch(observation.observed_at):
                raise ValueError
            datetime.fromisoformat(observation.observed_at)
        except ValueError as exc:
            raise ValueError(f"{where} needs an ISO 8601 UTC observed_at timestamp") from exc
        if observation.source_ref != f"observations.json#{observation.id}":
            raise ValueError(f"{where} needs a source_ref pointing to its local observation ID")
        key = (subject.id, observation.relation, obj.id)
        groups.setdefault(key, []).append(observation)
        neighbors[subject.id].add(obj.id)
        neighbors[obj.id].add(subject.id)

    examples_path = path / "example_seeds.json"
    if examples_path.exists():
        examples = _read_json(examples_path)
        if not isinstance(examples, dict) or examples.keys() != SEED_KINDS:
            raise ValueError(f"{examples_path} needs exactly the domain, upi and phone keys")
        for kind, value in examples.items():
            key = normalize_seed(value)
            if key is None or key[0] != kind or key not in seeds:
                raise ValueError(f"{examples_path} has an unknown or invalid {kind} seed")

    return World(
        indicators,
        seeds,
        {key: tuple(sorted(group, key=lambda item: item.id)) for key, group in groups.items()},
        {key: frozenset(group) for key, group in neighbors.items()},
    )
