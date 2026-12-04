"""ScamSutra investigator console. All analysis is local and fictional."""
import json
import os
import re
from pathlib import Path
from time import perf_counter

from scamsutra.casefile import make_case_file, render_json, render_pdf, NOTICE

ROOT = Path(__file__).resolve().parent
FIXTURE_COMMAND = 'SCAMSUTRA_MODE=fixture bash run.sh'


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def fixture_investigate(seed, sample):
    """Only the exact fixture seed is supported; no fake live results."""
    value = seed.strip()
    if value.casefold() == sample['seed']['value'].casefold():
        return sample
    # Fixture-only syntax check; live normalization belongs to Teammate A.
    looks_supported = any(re.fullmatch(pattern, value, re.IGNORECASE) for pattern in (
        r'(?:[a-z0-9-]+\.)+[a-z]{2,}', r'[a-z0-9._-]+@[a-z0-9._-]+',
        r'\+?[0-9xX][0-9xX -]{6,19}',
    ))
    return {'status': 'unknown_seed' if looks_supported else 'invalid_seed',
            'seed': None, 'indicators': [], 'links': []}


def load_backend(mode):
    if mode == 'fixture':
        sample = read_json(ROOT / 'fixtures/sample_result.json')
        return lambda seed: fixture_investigate(seed, sample), {'domain': sample['seed']['value']}
    if mode != 'live':
        raise ValueError('SCAMSUTRA_MODE must be live or fixture.')
    from scamsutra.world import load_world
    from scamsutra.pivot import investigate
    world = load_world(ROOT / 'data/world')
    examples = read_json(ROOT / 'data/world/example_seeds.json')
    for kind in ('domain', 'upi', 'phone'):
        if not isinstance(examples.get(kind), str) or not examples[kind].strip():
            raise ValueError(f'Missing valid {kind} example in example_seeds.json')
    return lambda seed: investigate(seed, world), examples


def path_label(indicator):
    return ' -> '.join(indicator['path_edge_ids']) or 'None'


def evidence_rows(links, by_id):
    return [{'Link ID': l['id'], 'From': by_id[l['from_id']]['value'],
             'To': by_id[l['to_id']]['value'], 'Relation': l['relation'],
             'Confidence': l['confidence'].upper(), 'Reason': l['reason'],
             'Observations': len(l['evidence'])} for l in links]


def graph_dot(result):
    """Escape fixture/world text as DOT string literals, never as HTML labels."""
    q = lambda s: json.dumps(str(s), ensure_ascii=False)
    lines = ['digraph evidence {', 'rankdir=LR;', 'graph [bgcolor="transparent"];',
             'node [shape=box, style="rounded,filled", fillcolor="#E8F3F4", fontcolor="#153746"];']
    for i in result['indicators']:
        label = q(i['value'] + '\n' + i['id'] + ' / ' + i['kind'])
        fill = '#F9E4AA' if i['id'] == result['seed']['id'] else ('#EEEEEE' if not i['path_edge_ids'] else '#E8F3F4')
        lines.append(f'{q(i["id"])} [label={label}, fillcolor="{fill}"];')
    for l in result['links']:
        style = 'dashed' if l['context_only'] else 'solid'
        lines.append(f'{q(l["from_id"])} -> {q(l["to_id"])} [dir=none, style={style}, label={q(l["id"]+" / "+l["confidence"])}];')
    return '\n'.join(lines + ['}'])


def focused_graph(result, depth):
    """Select a seed-centered neighborhood without altering the investigation."""
    reached = {result['seed']['id']}
    frontier = set(reached)
    for _ in range(depth):
        neighbors = set()
        for link in result['links']:
            if link['context_only']:
                continue
            if link['from_id'] in frontier:
                neighbors.add(link['to_id'])
            if link['to_id'] in frontier:
                neighbors.add(link['from_id'])
        frontier = neighbors - reached
        reached.update(frontier)
        if not frontier:
            break
    visible = set(reached)
    for link in result['links']:
        if link['context_only'] and (link['from_id'] in reached or link['to_id'] in reached):
            visible.update((link['from_id'], link['to_id']))
    return {**result,
            'indicators': [i for i in result['indicators'] if i['id'] in visible],
            'links': [l for l in result['links']
                      if l['from_id'] in visible and l['to_id'] in visible
                      and ((l['from_id'] in reached and l['to_id'] in reached)
                           or (l['context_only'] and (l['from_id'] in reached or l['to_id'] in reached)))]}


def main():
    import streamlit as st
    st.set_page_config(page_title='ScamSutra | Investigation Console', page_icon='🔎', layout='wide')
    st.title('ScamSutra')
    st.caption('INVESTIGATION CONSOLE  /  OFFLINE SYNTHETIC INTELLIGENCE')
    mode = os.getenv('SCAMSUTRA_MODE', 'live').lower()
    with st.sidebar:
        st.header('Workspace')
        st.write('Mode:', mode.upper())
        st.caption(NOTICE)
        st.divider()
        st.markdown('**Confidence guide**')
        st.write('HIGH / MEDIUM / LOW: engine evidence assessments, not probabilities.')
        st.write('Context-only: not traversed or counted as an established association.')
        st.caption('No live lookups or API keys.')
    if mode == 'fixture':
        st.warning('FIXTURE MODE — demonstration data only. Only the sample domain is available.')
    try:
        # Cache startup data per mode; restart to reload modified world files.
        backend, examples = st.cache_resource(show_spinner=False)(load_backend)(mode)
        import reportlab  # Fail visibly if the exporter dependency is missing.
    except (ImportError, OSError, ValueError, KeyError, TypeError) as exc:
        st.error(f'Startup failed: {exc}')
        st.code(FIXTURE_COMMAND, language='bash')
        st.stop()
    if st.session_state.get('mode') != mode:
        st.session_state['mode'] = mode
        st.session_state['seed_input'] = ''
        st.session_state.pop('result', None)
        st.session_state.pop('elapsed', None)

    def set_example(value):
        st.session_state['seed_input'] = value
        st.session_state.pop('result', None)

    st.subheader('01 / Investigate a seed')
    cols = st.columns(len(examples))
    for col, (kind, value) in zip(cols, examples.items()):
        col.button(f'Example {kind.upper()}', key=f'example_{kind}', on_click=set_example, args=(value,))
    seed = st.text_input('Domain, UPI ID or phone number', key='seed_input',
                         placeholder='Enter a fictional indicator from the dataset', max_chars=512)
    if st.button('Investigate', type='primary'):
        st.session_state.pop('result', None)
        try:
            with st.spinner('Tracing local evidence...'):
                start = perf_counter()
                result = backend(seed)
                st.session_state['elapsed'] = perf_counter() - start
                st.session_state['result'] = result
                st.session_state['submitted_seed'] = seed
        except (ValueError, OSError, TypeError, KeyError) as exc:
            st.error(f'Investigation failed: {exc}')
    result = st.session_state.get('result')
    if result is None:
        st.info('Choose an example or enter a seed, then select Investigate.')
        return
    if st.session_state['submitted_seed'] != seed:
        st.info('The seed has changed. Select Investigate to refresh the results.')
        return
    status = result['status']
    if status == 'invalid_seed':
        st.error('Invalid seed. Enter a supported domain, UPI ID or phone number.')
        return
    if status == 'unknown_seed':
        st.warning('Seed not found in the local fictional dataset.' if mode == 'live' else 'This seed is not in the fixture. Use the sample domain or launch live mode.')
        return
    if status != 'ok':
        st.error(f'Unexpected engine status: {status}')
        return
    case = make_case_file(result)
    by_id = {i['id']: i for i in case['indicators']}
    strong = [l for l in case['links'] if not l['context_only']]
    weak = [l for l in case['links'] if l['context_only']]
    related = [i for i in case['indicators'] if i['path_edge_ids']]
    st.divider()
    st.subheader('02 / Investigation results')
    st.write('Seed:', case['seed']['value'])
    cols = st.columns(4)
    for col, (name, value) in zip(cols, [('Associated indicators', len(related)), ('Traversable links', len(strong)), ('Context-only links', len(weak)), ('Engine time', f"{st.session_state['elapsed']:.3f} s")]):
        col.metric(name, value)
    st.info(case['summary'])
    try:
        pdf = render_pdf(case)
        raw = render_json(case)
        a, b = st.columns(2)
        a.download_button('Download PDF evidence pack', pdf, 'scamsutra-evidence.pdf', 'application/pdf', use_container_width=True)
        b.download_button('Download JSON evidence pack', raw, 'scamsutra-evidence.json', 'application/json', use_container_width=True)
    except Exception as exc:
        st.error(f'Export failed: {exc}')
    tabs = st.tabs(['Associated indicators', 'Traversable evidence', 'Context-only evidence', 'Timeline', 'Actions', 'Graph'])
    with tabs[0]:
        st.caption('Association confidence describes the entire path from the seed, not an individual link.')
        rows = []
        for i in case['indicators']:
            if not i['path_edge_ids'] and i['id'] != case['seed']['id']:
                continue
            rows.append({'ID': i['id'], 'Kind': i['kind'], 'Value': i['value'], 'Association confidence': (i['association_confidence'] or 'SEED').upper(), 'Path link IDs': path_label(i)})
        st.dataframe(rows, hide_index=True, use_container_width=True)
    for tab, links, is_context in [(tabs[1], strong, False), (tabs[2], weak, True)]:
        with tab:
            if is_context:
                st.warning('Context-only links are weak signals, not established associations.')
                context_nodes = [i for i in case['indicators'] if not i['path_edge_ids'] and i['id'] != case['seed']['id']]
                if context_nodes:
                    st.dataframe([{'ID': i['id'], 'Kind': i['kind'], 'Value': i['value'], 'Association confidence': 'Not established'} for i in context_nodes], hide_index=True, use_container_width=True)
            if not links:
                st.info('No links observed in this category.')
            else:
                st.dataframe(evidence_rows(links, by_id), hide_index=True, use_container_width=True)
                selected = st.selectbox('Inspect link evidence', [l['id'] for l in links], key='weak_detail' if is_context else 'strong_detail')
                link = next(l for l in links if l['id'] == selected)
                st.write(link['reason'])
                st.caption(f"{link['id']} / {link['confidence'].upper()}")
                if link['evidence']:
                    st.dataframe(link['evidence'], hide_index=True, use_container_width=True)
    with tabs[3]:
        if case['timeline']:
            st.dataframe([{**e, 'link_ids': ', '.join(e['link_ids'])} for e in case['timeline']], hide_index=True, use_container_width=True)
        else:
            st.info('No dated observations.')
    with tabs[4]:
        for a in case['actions']:
            st.write(a['owner'], '—', a['suggested_step'])
            st.caption('Observation references: ' + (', '.join(a['evidence_refs']) or 'None'))
    with tabs[5]:
        st.caption('Solid links are traversable. Dashed links are context-only. Gold marks the seed.')
        graph_result = result
        if len(case['indicators']) > 80:
            depth = st.slider('Graph neighborhood depth (traversable hops)', 1, 8, 3)
            graph_result = focused_graph(result, depth)
            st.info(f"Showing {len(graph_result['indicators'])} of {len(case['indicators'])} indicators. All evidence remains in tables and downloads.")
        if len(graph_result['indicators']) > 80:
            st.info('Reduce the neighborhood depth to render the graph.')
        else:
            try:
                st.graphviz_chart(graph_dot(graph_result), use_container_width=True)
            except Exception as exc:
                st.warning(f'Graph unavailable: {exc}. Evidence tables and downloads remain available.')


if __name__ == '__main__':
    main()
