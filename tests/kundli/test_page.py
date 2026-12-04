from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest


PAGE = Path(__file__).resolve().parents[2] / "pages" / "2_Business_Kundli.py"


class KundliPageTest(unittest.TestCase):
    def test_standalone_page_and_impersonation_example(self):
        page = AppTest.from_file(PAGE).run()
        self.assertFalse(page.exception)
        self.assertEqual(page.title[0].value, "Business Kundli")
        page.button[1].click().run()
        self.assertFalse(page.exception)
        self.assertEqual(page.metric[0].value, "0 / 100")
        self.assertEqual(page.metric[1].value, "Likely impersonation")
        self.assertIn("aurora-tin-offers.example", page.text_area[0].value)
        headings = [item.label for item in page.expander]
        self.assertIn("Business registry · Found · +0 points", headings)
        self.assertIn("Sender website identity · Not found · +0 points", headings)
        self.assertIn("data/kundli/footprint.json#DEMO-WEB-AURORA", [item.value for item in page.code])

    def test_user_input_and_changed_input(self):
        page = AppTest.from_file(PAGE).run()
        page.text_area[0].set_value("Business: Mica Harbor Services\nWebsite: mica-harbor-north.example")
        page.button[3].click().run()
        self.assertFalse(page.exception)
        self.assertEqual(page.metric[1].value, "Corroborated")
        self.assertIn("Mica Harbor Services · DEMO-REG-MICA-NORTH · active", [item.value for item in page.text])
        page.text_area[0].set_value("Amber Lantern Trading").run()
        self.assertEqual(len(page.metric), 0)
        self.assertIn("updated input", page.info[0].value)
        page.button[3].click().run()
        self.assertEqual(page.metric[1].value, "Closed business")
