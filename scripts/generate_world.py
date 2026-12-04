"""Generate the deterministic fictional world and evaluator answer key."""

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import random


SEED = 271828
ROOT = Path(__file__).resolve().parents[1]
PREFIXES = ("192.0.2", "198.51.100", "203.0.113")


def generate(data_dir: Path) -> None:
    rng = random.Random(SEED)
    indicator_ids = iter(rng.sample(range(10000, 99999), 360))
    observation_ids = iter(rng.sample(range(10000, 99999), 1000))
    indicators = []
    observations = []
    epoch = datetime(2026, 1, 15, 9, tzinfo=timezone.utc)

    def add(kind, value):
        identifier = f"i{next(indicator_ids)}"
        indicators.append({"id": identifier, "kind": kind, "value": value})
        return identifier

    def observe(subject, relation, obj):
        identifier = f"o{next(observation_ids)}"
        timestamp = epoch + timedelta(minutes=len(observations) * 17)
        observations.append({
            "id": identifier,
            "subject_id": subject,
            "relation": relation,
            "object_id": obj,
            "observed_at": timestamp.isoformat().replace("+00:00", "Z"),
            "source_ref": f"observations.json#{identifier}",
        })

    tokens = iter(rng.sample(range(100000, 999999), 300))
    campaigns = {}
    clusters = []
    examples = {}
    expected = {}
    domain_names = ("notice", "check", "record", "support", "claim", "update")

    for campaign in range(3):
        first = len(indicators)
        domains = [
            add("domain", f"{rng.choice(domain_names)}-{next(tokens)}.example")
            for _ in range(40)
        ]
        upis = [add("upi", f"ref{next(tokens)}@dummypsp") for _ in range(20)]
        phones = [add("phone", f"+91-XXXX-{campaign * 20 + n + 7:04d}") for n in range(20)]
        certificates = [add("certificate", f"fixture-cert-{next(tokens)}") for _ in range(20)]
        for index, (upi, phone, cert) in enumerate(zip(upis, phones, certificates)):
            left, right = domains[2 * index:2 * index + 2]
            observe(left, "presented_certificate", cert)
            observe(right, "presented_certificate", cert)
            observe(right, "payment_to", upi)
            if index + 1 < len(upis):
                observe(domains[2 * index + 2], "payment_to", upi)
            observe(left, "listed_phone", phone)
        observe(domains[0], "presented_certificate", certificates[0])
        name = f"campaign_{campaign + 1}"
        campaigns[name] = sorted(row["id"] for row in indicators[first:])
        clusters.append(domains)

        kind = ("domain", "upi", "phone")[campaign]
        seed_id = {"domain": domains[0], "upi": upis[0], "phone": phones[0]}[kind]
        examples[kind] = next(row["value"] for row in indicators if row["id"] == seed_id)
        expected[examples[kind]] = {
            "seed_id": seed_id,
            "reachable_ids": campaigns[name],
            "multi_hop_target_id": domains[-1],
        }

    background = [add("domain", f"background-{next(tokens)}.example") for _ in range(20)]
    ips = [add("ip", f"{PREFIXES[index % 3]}.{index + 10}") for index in range(12)]
    kits = [add("kit", f"fixture-kit-{next(tokens)}") for _ in range(9)]
    trackers = [add("tracker", f"fixture-tracker-{next(tokens)}") for _ in range(8)]
    for index in range(8):
        add("phone", f"+91-XXXX-{9000 + index}")
    for index, domain in enumerate(background):
        observe(domain, "hosted_on", ips[index % len(ips)])
        if index < len(kits):
            observe(domain, "uses_kit", kits[index])
        if index < len(trackers):
            observe(domain, "embeds_tracker", trackers[index])

    decoys = {}
    for label, relation, kind, value, anchors, excluded in (
        ("shared_hosting", "hosted_on", "ip", "203.0.113.200",
         [clusters[0][0]], background[:4]),
        ("reused_kit", "uses_kit", "kit", "fixture-kit-shared",
         [clusters[0][1]], [clusters[1][2], clusters[2][3]]),
        ("noisy_tracker", "embeds_tracker", "tracker", "fixture-tracker-shared",
         [clusters[0][2]], [clusters[1][3], clusters[2][4], *background[4:14]]),
    ):
        hub = add(kind, value)
        for domain in anchors + excluded:
            observe(domain, relation, hub)
        decoys[label] = {
            "relation": relation,
            "hub_id": hub,
            "anchor_ids": anchors,
            "excluded_ids": excluded,
        }

    expected[examples["domain"]]["context_only_ids"] = sorted(
        decoy["hub_id"] for decoy in decoys.values()
    )
    for kind in ("upi", "phone"):
        expected[examples[kind]]["context_only_ids"] = sorted(
            decoy["hub_id"] for label, decoy in decoys.items() if label != "shared_hosting"
        )

    files = {
        "world/indicators.json": sorted(indicators, key=lambda row: row["id"]),
        "world/observations.json": sorted(observations, key=lambda row: row["id"]),
        "world/example_seeds.json": examples,
        "answer_key.json": {"campaigns": campaigns, "decoys": decoys, "expected": expected},
    }
    (data_dir / "world").mkdir(parents=True, exist_ok=True)
    for name, payload in files.items():
        (data_dir / name).write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    generate(parser.parse_args().data_dir)


if __name__ == "__main__":
    main()
