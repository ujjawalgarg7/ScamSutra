from copy import deepcopy
import json
from pathlib import Path
import unittest

from scamsutra.casefile import make_case_file, render_json, render_pdf

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = json.loads((ROOT / 'fixtures/sample_result.json').read_text())


class CaseFileTests(unittest.TestCase):
    def test_preserves_contract_and_does_not_mutate(self):
        result = deepcopy(SAMPLE)
        case = make_case_file(result)
        self.assertEqual(result, SAMPLE)
        for key in ('status', 'seed', 'indicators', 'links'):
            self.assertEqual(case[key], SAMPLE[key])
        self.assertEqual(json.loads(render_json(case)), case)
        self.assertEqual(len(case['actions']), 3)
        self.assertIn('2 associated', case['summary'])
        self.assertIn('1 context-only', case['summary'])

    def test_deduplicates_and_orders_timeline(self):
        result = deepcopy(SAMPLE)
        result['links'][1]['evidence'].append(result['links'][0]['evidence'][0])
        result['links'].reverse()
        case = make_case_file(result)
        self.assertEqual([e['observation_id'] for e in case['timeline']], ['o1', 'o2', 'o3'])
        self.assertEqual(set(case['timeline'][0]['link_ids']), {'e1', 'e2'})
        for a in case['actions']:
            self.assertTrue(a['owner'] and a['suggested_step'])
            self.assertTrue(set(a['evidence_refs']) <= {'o1', 'o2', 'o3'})

    def test_isolated_seed(self):
        result = {**SAMPLE, 'indicators': SAMPLE['indicators'][:1], 'links': []}
        case = make_case_file(result)
        self.assertIn('no links were observed', case['summary'])
        self.assertEqual(case['timeline'], [])
        self.assertTrue(render_pdf(case).startswith(b'%PDF-'))

    def test_invalid_and_unknown_seed(self):
        for status in ('invalid_seed', 'unknown_seed'):
            with self.subTest(status=status):
                case = make_case_file({'status': status, 'seed': None, 'indicators': [], 'links': []})
                self.assertTrue(case['summary'])
                self.assertEqual(case['timeline'], [])
                self.assertTrue(render_pdf(case).startswith(b'%PDF-'))

    def test_pdf_and_json(self):
        case = make_case_file(SAMPLE)
        pdf = render_pdf(case)
        self.assertTrue(pdf.startswith(b'%PDF-'))
        self.assertTrue(pdf.rstrip().endswith(b'%%EOF'))
        self.assertEqual(json.loads(render_json(case)), case)

    def test_long_text_and_pagination(self):
        result = deepcopy(SAMPLE)
        result['links'][0]['reason'] = ('Long evidence <tag> & value ' * 450) + 'ENDMARKER'
        pdf = render_pdf(make_case_file(result))
        self.assertGreater(len(pdf), 4000)
        self.assertTrue(pdf.rstrip().endswith(b'%%EOF'))
        # /Type /Page followed by whitespace excludes /Type /Pages.
        import re
        self.assertGreater(len(re.findall(rb'/Type /Page\b', pdf)), 2)
