import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from scamsutra.pivot import investigate
from scamsutra.world import load_world


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
WORLD = DATA / "world"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


def observation(identifier, subject, relation, obj):
    return {
        "id": identifier,
        "subject_id": subject,
        "relation": relation,
        "object_id": obj,
        "observed_at": "2026-01-15T09:00:00Z",
        "source_ref": f"observations.json#{identifier}",
    }


class WorldTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.world_dir = self.root / "world"
        shutil.copytree(WORLD, self.world_dir)

    def test_generation_is_byte_for_byte_reproducible(self):
        generated = self.root / "generated"
        subprocess.run(
            [sys.executable, str(ROOT / "scripts/generate_world.py"), "--data-dir", str(generated)],
            cwd=self.root,
            check=True,
        )
        for original in [*WORLD.glob("*.json"), DATA / "answer_key.json"]:
            with self.subTest(original=original.name):
                self.assertEqual(original.read_bytes(), (generated / original.relative_to(DATA)).read_bytes())

    def test_runtime_without_answer_key(self):
        world = load_world(self.world_dir)
        self.assertFalse((self.root / "answer_key.json").exists())
        self.assertEqual(len(world.indicators), 360)
        for seed in read(self.world_dir / "example_seeds.json").values():
            self.assertEqual(investigate(seed, world)["status"], "ok")

    def test_missing_and_malformed_world_files(self):
        with self.assertRaisesRegex(OSError, "indicators.json"):
            load_world(self.root / "missing")
        path = self.world_dir / "indicators.json"
        path.write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Invalid JSON.*indicators.json"):
            load_world(self.world_dir)

    def test_duplicate_ids_and_canonical_values_are_rejected(self):
        path = self.world_dir / "indicators.json"
        records = read(path)
        domain = next(record for record in records if record["kind"] == "domain")
        write(path, [*records, domain])
        with self.assertRaisesRegex(ValueError, "duplicate ID"):
            load_world(self.world_dir)
        write(path, [*records, {**domain, "id": "extra", "value": domain["value"].upper() + "."}])
        with self.assertRaisesRegex(ValueError, "duplicate canonical indicator value"):
            load_world(self.world_dir)

    def test_invalid_observations_are_rejected(self):
        path = self.world_dir / "observations.json"
        records = read(path)
        for field, value, error in (
            ("object_id", "missing", "unknown indicator endpoint"),
            ("relation", "unknown", "unsupported relation"),
            ("observed_at", "2026-02-30T09:00:00Z", "ISO 8601 UTC"),
            ("observed_at", "2026-01-15T09:00:00+05:30", "ISO 8601 UTC"),
            ("source_ref", "https://outside.example/observation", "local observation"),
        ):
            with self.subTest(field=field, value=value):
                write(path, [{**records[0], field: value}, *records[1:]])
                with self.assertRaisesRegex(ValueError, error):
                    load_world(self.world_dir)


class PivotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = load_world(str(WORLD))
        cls.examples = read(WORLD / "example_seeds.json")
        cls.answer_key = read(DATA / "answer_key.json")
        cls.observations = {row["id"]: row for row in read(WORLD / "observations.json")}

    def test_working_seed_types_normalize_and_match_evaluation(self):
        variants = {
            "domain": "  " + self.examples["domain"].upper() + ".  ",
            "upi": " " + self.examples["upi"].upper() + " ",
            "phone": self.examples["phone"].lower().replace("-", " "),
        }
        for kind, seed in variants.items():
            with self.subTest(kind=kind):
                expected_seed = self.examples[kind]
                result = investigate(seed, self.world)
                expected = self.answer_key["expected"][expected_seed]
                self.assertEqual(set(result), {"status", "seed", "indicators", "links"})
                self.assertEqual(result["status"], "ok")
                self.assertEqual(result["seed"], {
                    "id": expected["seed_id"], "kind": kind, "value": expected_seed,
                })
                self.assertEqual(json.loads(json.dumps(result)), result)
                self.assertEqual(result, investigate(expected_seed, self.world))

                reached = {result["seed"]["id"]}
                context = set()
                for row in result["indicators"]:
                    self.assertEqual(
                        set(row), {"id", "kind", "value", "path_edge_ids", "association_confidence"}
                    )
                    if row["path_edge_ids"]:
                        reached.add(row["id"])
                    elif row["id"] != result["seed"]["id"]:
                        context.add(row["id"])
                        self.assertIsNone(row["association_confidence"])
                self.assertEqual(reached, set(expected["reachable_ids"]))
                self.assertEqual(context, set(expected["context_only_ids"]))
                target = next(row for row in result["indicators"] if row["id"] == expected["multi_hop_target_id"])
                self.assertGreater(len(target["path_edge_ids"]), 2)
                self.check_paths_and_evidence(result)

    def check_paths_and_evidence(self, result):
        links = {link["id"]: link for link in result["links"]}
        ids = {row["id"] for row in result["indicators"]}
        self.assertEqual(len(links), len(result["links"]))
        self.assertEqual(len(ids), len(result["indicators"]))
        for link in links.values():
            self.assertEqual(set(link), {
                "id", "from_id", "to_id", "relation", "reason",
                "confidence", "context_only", "evidence",
            })
            self.assertIn(link["from_id"], ids)
            self.assertIn(link["to_id"], ids)
            self.assertTrue(link["reason"])
            self.assertTrue(link["evidence"])
            for evidence in link["evidence"]:
                self.assertEqual(set(evidence), {"observation_id", "source_ref", "observed_at"})
                source = self.observations[evidence["observation_id"]]
                self.assertEqual(source["subject_id"], link["from_id"])
                self.assertEqual(source["object_id"], link["to_id"])
                self.assertEqual(source["relation"], link["relation"])
                self.assertEqual(source["source_ref"], evidence["source_ref"])
                self.assertEqual(source["observed_at"], evidence["observed_at"])
        seed_id = result["seed"]["id"]
        for row in result["indicators"]:
            current = seed_id
            visited = {seed_id}
            confidences = []
            for edge_id in row["path_edge_ids"]:
                link = links[edge_id]
                self.assertFalse(link["context_only"])
                endpoints = {link["from_id"], link["to_id"]}
                self.assertIn(current, endpoints)
                (current,) = endpoints - {current}
                self.assertNotIn(current, visited)
                visited.add(current)
                confidences.append(link["confidence"])
            if confidences:
                self.assertEqual(current, row["id"])
                self.assertEqual(row["association_confidence"], "medium" if "medium" in confidences else "high")
            else:
                self.assertIsNone(row["association_confidence"])

    def test_invalid_and_unknown_seeds(self):
        for seed, status in (
            ("", "invalid_seed"), (None, "invalid_seed"), ("https://domain.example/", "invalid_seed"),
            ("bad@@dummypsp", "invalid_seed"), ("+91-XXXX-12ZZ", "invalid_seed"),
            ("missing.example", "unknown_seed"), ("missing@dummypsp", "unknown_seed"),
            ("+91-XXXX-9999", "unknown_seed"),
        ):
            with self.subTest(seed=seed):
                self.assertEqual(investigate(seed, self.world), {
                    "status": status, "seed": None, "indicators": [], "links": [],
                })

    def test_isolated_seed(self):
        result = investigate("+91-XXXX-9000", self.world)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["links"], [])
        self.assertEqual(result["indicators"], [{
            **result["seed"], "path_edge_ids": [], "association_confidence": None,
        }])

    def test_each_decoy_stops_expansion(self):
        result = investigate(self.examples["domain"], self.world)
        ids = {row["id"] for row in result["indicators"]}
        for name, decoy in self.answer_key["decoys"].items():
            with self.subTest(decoy=name):
                self.assertIn(decoy["hub_id"], ids)
                self.assertTrue(ids.isdisjoint(decoy["excluded_ids"]))
                links = [link for link in result["links"] if link["to_id"] == decoy["hub_id"]]
                self.assertEqual({link["from_id"] for link in links}, set(decoy["anchor_ids"]))
                for link in links:
                    self.assertTrue(link["context_only"])
                    self.assertEqual(link["confidence"], "low")
                    self.assertEqual(link["relation"], decoy["relation"])

    def test_duplicates_do_not_change_confidence_or_paths(self):
        seed = self.examples["domain"]
        original = investigate(seed, self.world)
        existing = next(link for link in original["links"] if link["relation"] == "hosted_on")
        sample = self.observations[existing["evidence"][0]["observation_id"]]
        duplicates = [
            {**sample, "id": f"duplicate{index}", "source_ref": f"observations.json#duplicate{index}"}
            for index in range(10)
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory)
            shutil.copy(WORLD / "indicators.json", path)
            write(path / "observations.json", [*self.observations.values(), *duplicates])
            updated = investigate(seed, load_world(path))
        self.assertEqual(original["indicators"], updated["indicators"])
        for before, after in zip(original["links"], updated["links"], strict=True):
            if before["id"] == existing["id"]:
                self.assertEqual(len(after["evidence"]), len(before["evidence"]) + 10)
                self.assertEqual(before, {**after, "evidence": before["evidence"]})
            else:
                self.assertEqual(before, after)

    def test_cycles_and_strongest_path_preference(self):
        indicators = [
            {"id": "a", "kind": "domain", "value": "a.example"},
            {"id": "b", "kind": "domain", "value": "b.example"},
            {"id": "c", "kind": "domain", "value": "c.example"},
            {"id": "p", "kind": "phone", "value": "+91-XXXX-0007"},
            {"id": "x", "kind": "certificate", "value": "fixture-cert-x"},
            {"id": "y", "kind": "certificate", "value": "fixture-cert-y"},
        ]
        observations = [
            observation("o1", "a", "listed_phone", "p"),
            observation("o2", "c", "listed_phone", "p"),
            observation("o3", "a", "presented_certificate", "x"),
            observation("o4", "b", "presented_certificate", "x"),
            observation("o5", "b", "presented_certificate", "y"),
            observation("o6", "c", "presented_certificate", "y"),
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory)
            write(path / "indicators.json", indicators)
            write(path / "observations.json", observations)
            result = investigate("a.example", load_world(path))
        rows = {row["id"]: row for row in result["indicators"]}
        self.assertEqual(len(rows), 6)
        self.assertEqual(len(result["links"]), 6)
        self.assertEqual(rows["c"]["association_confidence"], "high")
        self.assertEqual(len(rows["c"]["path_edge_ids"]), 4)
        self.assertEqual(rows["p"]["association_confidence"], "medium")
        self.assertEqual(rows["a"]["path_edge_ids"], [])


if __name__ == "__main__":
    unittest.main()
