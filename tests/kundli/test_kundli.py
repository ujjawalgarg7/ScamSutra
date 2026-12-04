import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from scamsutra.kundli import DATA_DIR, assess_business, load_reference_data


class KundliTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_reference_data()
        cls.scenarios = json.loads(
            Path(__file__).with_name("scenarios.json").read_text(encoding="utf-8")
        )
        cls.reports = {
            row["case"]: assess_business(row["input"], cls.data) for row in cls.scenarios
        }

    def test_fictional_scenario_outcomes(self):
        self.assertGreaterEqual(len(self.data.records["registry"]), 10)
        self.assertGreaterEqual(len(self.scenarios), 10)
        for case in self.scenarios:
            with self.subTest(case=case["case"]):
                report = self.reports[case["case"]]
                self.assertEqual(report["verdict"], case["verdict"])
                self.assertEqual((report["business"] or {}).get("business_id"), case["business_id"])
                self.assertEqual(report, json.loads(json.dumps(report)))

    def test_checks_have_resolvable_citations_and_explain_the_score(self):
        for name, report in self.reports.items():
            with self.subTest(case=name):
                self.assertGreaterEqual(report["score"], 0)
                self.assertLessEqual(report["score"], 100)
                self.assertEqual(report["score"], sum(
                    row["points"] for row in report["findings"] + report["adjustments"]
                ))
                for row in report["findings"]:
                    self.assertIn(row["status"], ("Found", "Not found", "Not checked"))
                    self.assertTrue(row["detail"])
                    if row["status"] == "Not checked":
                        self.assertEqual(row["citations"], [])
                        self.assertEqual(row["points"], 0)
                    elif row["status"] == "Found":
                        self.assertTrue(all(c["record_id"] for c in row["citations"]))
                    for citation in row["citations"]:
                        source = Path(citation["source"])
                        self.assertEqual(source.parent.as_posix(), "data/kundli")
                        self.assertTrue((DATA_DIR / source.name).is_file())
                        if citation["record_id"]:
                            self.assertIn(citation["record_id"], self.data.records[source.stem])
                    if row["status"] != "Not checked":
                        self.assertTrue(row["citations"])

    def test_impersonation_keeps_entity_evidence_without_trusting_sender(self):
        report = self.reports["impersonation"]
        findings = {row["check"]: row for row in report["findings"]}
        self.assertEqual(report["sender"]["state"], "conflict")
        self.assertEqual(report["score"], 0)
        for check in ("Business registry", "Claimed SEBI registration"):
            self.assertEqual(findings[check]["status"], "Found")
            self.assertEqual(findings[check]["points"], 0)
        sender = findings["Sender website identity"]
        self.assertEqual(sender["status"], "Not found")
        self.assertIn("aurora-tin-offers.example", sender["detail"])
        self.assertIn("aurora-tin.example", sender["detail"])
        self.assertEqual(sender["citations"][0]["record_id"], "DEMO-WEB-AURORA")

    def test_same_name_candidates_remain_visible_after_disambiguation(self):
        expected = {"DEMO-BIZ-MICA-NORTH", "DEMO-BIZ-MICA-SOUTH"}
        for case in ("same-name ambiguity", "same-name resolved by sender", "same-name conflicting candidate signals"):
            with self.subTest(case=case):
                self.assertEqual(
                    {candidate["business_id"] for candidate in self.reports[case]["candidates"]},
                    expected,
                )

    def test_missing_source_record_differs_from_an_unchecked_claim(self):
        findings = {
            row["check"]: row for row in self.reports["missing GST"]["findings"]
        }
        self.assertEqual(findings["GST reference"]["status"], "Not found")
        self.assertEqual(findings["GST reference"]["citations"], [
            {"source": "data/kundli/gst.json", "record_id": None},
        ])
        self.assertEqual(findings["Claimed GST ID"]["status"], "Not checked")
        self.assertEqual(findings["Claimed GST ID"]["citations"], [])

    def test_pasted_input_is_normalized_and_never_follows_links(self):
        report = assess_business(
            "Business: AURORA—TIN capital\nSender website: https://www.aurora-tin.example/"
            "?next=https://different.example\n"
            "A separate article lives at https://another.example.\n"
            "We are not SEBI-registered.",
            self.data,
        )
        self.assertEqual(report["business"]["business_id"], "DEMO-BIZ-AURORA")
        self.assertEqual(report["sender"], {"state": "matched", "websites": ["aurora-tin.example"]})
        self.assertEqual(report["findings"][-1]["status"], "Not checked")
        spoof = assess_business(
            "Business: Aurora Tin Capital\nSender website: https://aurora-tin.example@sender.example",
            self.data,
        )
        self.assertEqual(spoof["sender"], {"state": "conflict", "websites": ["sender.example"]})

    def test_other_business_domain_is_cited_even_without_target_website(self):
        report = assess_business(
            "Business: Cloud Thimble Logistics\nSender website: aurora-tin.example",
            self.data,
        )
        sender = next(finding for finding in report["findings"] if finding["check"] == "Sender website identity")
        self.assertEqual(report["verdict"], "Likely impersonation")
        self.assertIn("Aurora Tin Capital", sender["detail"])
        self.assertEqual(sender["citations"][0]["record_id"], "DEMO-WEB-AURORA")

    def test_reference_loader_rejects_unlinked_records(self):
        with TemporaryDirectory() as directory:
            copied = Path(directory) / "kundli"
            shutil.copytree(DATA_DIR, copied)
            gst = copied / "gst.json"
            records = json.loads(gst.read_text())
            records[0]["business_id"] = "DEMO-BIZ-MISSING"
            gst.write_text(json.dumps(records))
            with self.assertRaisesRegex(ValueError, "gst.json.*unknown business"):
                load_reference_data(copied)

    def test_empty_and_oversized_inputs(self):
        for text in (" \n ", "x" * 4001, None):
            with self.subTest(length=len(text) if text is not None else None):
                with self.assertRaises(ValueError):
                    assess_business(text, self.data)
