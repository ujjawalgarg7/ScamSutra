import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import app

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = json.loads((ROOT / 'fixtures/sample_result.json').read_text())


class BackendTests(unittest.TestCase):
    def test_fixture_known_unknown_and_invalid(self):
        backend, examples = app.load_backend('fixture')
        self.assertEqual(backend(examples['domain']), SAMPLE)
        self.assertEqual(backend('missing.example')['status'], 'unknown_seed')
        self.assertEqual(backend('')['status'], 'invalid_seed')
        self.assertEqual(backend('not a seed')['status'], 'invalid_seed')
        self.assertEqual(backend(' NOTICE-17.EXAMPLE '), SAMPLE)

    def test_unknown_mode_fails(self):
        with self.assertRaises(ValueError):
            app.load_backend('typo')

    def test_missing_engine_does_not_fall_back(self):
        with patch.dict(sys.modules, {'scamsutra.world': None}):
            with self.assertRaises(ImportError):
                app.load_backend('live')

    def test_live_contract_with_mock_engine(self):
        calls = []
        world = object()
        w = types.ModuleType('scamsutra.world')
        p = types.ModuleType('scamsutra.pivot')
        def load_world(path):
            calls.append(path)
            return world
        def investigate(seed, loaded):
            self.assertIs(loaded, world)
            calls.append(seed)
            return SAMPLE
        w.load_world = load_world
        p.investigate = investigate
        examples = {'domain': 'demo.example', 'upi': 'demo@dummy', 'phone': '+91-XXXX-0007'}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / 'data/world'
            path.mkdir(parents=True)
            (path / 'example_seeds.json').write_text(json.dumps(examples))
            with patch.object(app, 'ROOT', root), patch.dict(sys.modules, {'scamsutra.world': w, 'scamsutra.pivot': p}):
                backend, buttons = app.load_backend('live')
                self.assertEqual(buttons, examples)
                for seed in examples.values():
                    self.assertEqual(backend(seed), SAMPLE)
                self.assertEqual(calls, [path, *examples.values()])

    def test_graph_and_paths(self):
        dot = app.graph_dot(SAMPLE)
        self.assertIn('style=dashed', dot)
        self.assertIn('style=solid', dot)
        self.assertEqual(app.path_label(SAMPLE['indicators'][2]), 'e1 -> e2')

    def test_focused_graph_preserves_context_without_expansion(self):
        graph = app.focused_graph(SAMPLE, 1)
        self.assertEqual({i['id'] for i in graph['indicators']}, {'i1', 'i2', 'i4'})
        self.assertEqual({l['id'] for l in graph['links']}, {'e1', 'e3'})
        self.assertEqual(len(SAMPLE['indicators']), 4)
        self.assertEqual(app.focused_graph(SAMPLE, 2), SAMPLE)



@unittest.skipUnless(importlib.util.find_spec('streamlit'), 'Streamlit not installed')
class StreamlitTests(unittest.TestCase):
    def test_fixture_screen_and_download_controls(self):
        from streamlit.testing.v1 import AppTest
        with patch.dict(os.environ, {'SCAMSUTRA_MODE': 'fixture'}):
            at = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=20).run()
            self.assertFalse(at.exception)
            at.button(key='example_domain').click().run()
            self.assertEqual(at.text_input[0].value, 'notice-17.example')
            next(b for b in at.button if b.label == 'Investigate').click().run()
            self.assertFalse(at.exception)
            self.assertEqual(at.metric[0].value, '2')
            self.assertEqual(len(at.get('download_button')), 2)
            at.text_input[0].set_value('missing.example').run()
            next(b for b in at.button if b.label == 'Investigate').click().run()
            self.assertFalse(at.exception)
            self.assertTrue(any('not in the fixture' in w.value for w in at.warning))
