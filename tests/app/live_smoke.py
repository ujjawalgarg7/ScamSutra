"""Run from repo root: PYTHONPATH=. .venv/bin/python tests/app/live_smoke.py"""
import json
from time import perf_counter

from app import load_backend
from scamsutra.casefile import make_case_file, render_json, render_pdf


def main():
    start = perf_counter()
    investigate, examples = load_backend('live')
    load_seconds = perf_counter() - start
    print(f'World loading: {load_seconds:.4f} s')
    for kind in ('domain', 'upi', 'phone'):
        seed = examples[kind]
        start = perf_counter()
        result = investigate(seed)
        elapsed = perf_counter() - start
        assert result['status'] == 'ok', (kind, result['status'])
        assert elapsed + load_seconds <= 10, 'Cold investigation exceeded 10 seconds'
        by_id = {i['id']: i for i in result['indicators']}
        links = {l['id']: l for l in result['links']}
        for l in links.values():
            assert l['from_id'] in by_id and l['to_id'] in by_id
        for i in by_id.values():
            current = result['seed']['id']
            for edge_id in i['path_edge_ids']:
                l = links[edge_id]
                assert not l['context_only']
                assert current in (l['from_id'], l['to_id'])
                current = l['to_id'] if current == l['from_id'] else l['from_id']
            if i['path_edge_ids']:
                assert current == i['id']
        case = make_case_file(result)
        assert json.loads(render_json(case)) == case
        assert render_pdf(case).startswith(b'%PDF-')
        print(f'{kind}: {seed} | {len(by_id)} indicators | {len(links)} links | '
              f'{elapsed:.4f} s investigation | {load_seconds + elapsed:.4f} s cold estimate | PDF/JSON OK')
    print('All live smoke checks passed.')


if __name__ == '__main__':
    main()
