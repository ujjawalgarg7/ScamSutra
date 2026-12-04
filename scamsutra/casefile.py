"""Build and render evidence packs from the public engine contract."""
from copy import deepcopy
from datetime import datetime
from io import BytesIO
import json
from xml.sax.saxutils import escape

NOTICE = 'Synthetic investigation only. Associations are leads, not proof of fraud or identity.'


def make_case_file(result: dict) -> dict:
    """Preserve engine facts; derive a timeline and non-enforcement next steps."""
    case = deepcopy(result)
    seed, indicators, links = case['seed'], case['indicators'], case['links']
    status = case['status']
    related = [i for i in indicators if i['path_edge_ids']]
    context = [l for l in links if l['context_only']]
    observations = {}
    for link in links:
        for ev in link['evidence']:
            oid = ev['observation_id']
            row = observations.setdefault(oid, {**ev, 'link_ids': []})
            if link['id'] not in row['link_ids']:
                row['link_ids'].append(link['id'])
    timeline = sorted(observations.values(), key=lambda e: (
        datetime.fromisoformat(e['observed_at'].replace('Z', '+00:00')), e['observation_id']))

    def refs(selected):
        return sorted({e['observation_id'] for l in selected for e in l['evidence']})

    def action(owner, step, selected=()):
        return {'owner': owner, 'suggested_step': step, 'evidence_refs': refs(selected)}

    if status != 'ok':
        summary = ('The input is not a supported seed.' if status == 'invalid_seed'
                   else 'The seed was not found in the local fictional dataset.')
        actions = [action('Investigator', 'Check the seed format or try a known example.')]
    elif not links:
        summary = f"{seed['value']} is known, but no links were observed in the local dataset."
        actions = [action('Investigator', 'Record the isolated seed and seek corroborating observations.')]
    else:
        summary = (f"Starting from {seed['value']}, the engine returned {len(related)} associated "
                   f"indicator(s), {len(links)-len(context)} traversable link(s) and "
                   f"{len(context)} context-only link(s). Context-only evidence does not establish an association.")
        strong = [l for l in links if not l['context_only']]
        actions = [
            action('Investigator', 'Review the returned paths and corroborate associations before escalating.', strong),
            action('Evidence custodian', 'Preserve the original observation references and UTC timestamps.', links),
            action('Fraud analyst', 'Review weak or shared infrastructure separately; avoid attributing guilt from a weak signal.', context),
        ]
    case.update(version='1.0', summary=summary, timeline=timeline, actions=actions, notice=NOTICE)
    return case


def render_json(case_file: dict) -> bytes:
    return (json.dumps(case_file, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def render_pdf(case_file: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=42, leftMargin=42,
                            topMargin=55, bottomMargin=50, title='ScamSutra Evidence Pack')
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name='BrandTitle', fontName='Helvetica-Bold', fontSize=26,
                              leading=30, textColor=colors.HexColor('#102D40'), spaceAfter=9))
    styles.add(ParagraphStyle(name='Section', fontName='Helvetica-Bold', fontSize=13,
                              leading=17, textColor=colors.HexColor('#116D70'),
                              spaceBefore=13, spaceAfter=6, keepWithNext=True))
    styles.add(ParagraphStyle(name='Entry', fontName='Helvetica', fontSize=10,
                              leading=14, spaceAfter=6, splitLongWords=True, alignment=TA_LEFT))
    story = []

    def p(text, style='Entry'):
        story.append(Paragraph(escape(str(text)).replace('\n', '<br/>'), styles[style]))

    def section(text):
        p(text, 'Section')

    c = case_file
    p('ScamSutra', 'BrandTitle')
    p('EVIDENCE PACK  /  VERSION ' + c['version'])
    p(c['notice'])
    section('01 / Investigation summary')
    seed = c['seed']
    p(f"Seed: {seed['value']} ({seed['kind']}, {seed['id']})" if seed else 'Seed: unavailable')
    p('Status: ' + c['status'])
    p(c['summary'])
    section('02 / Recommended next steps')
    for a in c['actions']:
        p(f"{a['owner']} - {a['suggested_step']}")
        p('Observation references: ' + (', '.join(a['evidence_refs']) or 'None'))
    section('03 / Indicators and association paths')
    for i in c['indicators']:
        label = i['association_confidence'] or ('seed' if seed and i['id'] == seed['id'] else 'not established')
        p(f"{i['id']} | {i['kind']} | {i['value']} | Association confidence: {label}")
        p('Path: ' + (' -> '.join(i['path_edge_ids']) or 'None'))
    if not c['indicators']:
        p('No indicators returned.')
    for context_only, heading in [(False, '04 / Traversable evidence'), (True, '05 / Context-only evidence')]:
        section(heading)
        selected = [l for l in c['links'] if l['context_only'] == context_only]
        if not selected:
            p('No links observed in this category.')
        for l in selected:
            p(f"{l['id']} | {l['from_id']} -> {l['to_id']} | {l['relation']} | Link confidence: {l['confidence']}")
            p(l['reason'])
            for e in l['evidence']:
                p(f"Observation {e['observation_id']} | {e['observed_at']} | {e['source_ref']}")
    section('06 / Observation timeline (UTC)')
    for e in c['timeline']:
        p(f"{e['observed_at']} | {e['observation_id']} | {e['source_ref']} | Links: {', '.join(e['link_ids'])}")
    if not c['timeline']:
        p('No dated observations.')

    def footer(canvas, document):
        canvas.saveState()
        w, h = A4
        canvas.setFillColor(colors.HexColor('#116D70'))
        canvas.rect(0, h-8, w, 8, fill=1, stroke=0)
        canvas.setStrokeColor(colors.HexColor('#CCD9DF'))
        canvas.line(42, 38, w-42, 38)
        canvas.setFont('Helvetica', 8)
        canvas.setFillColor(colors.HexColor('#52616B'))
        canvas.drawString(42, 25, 'SCAMSUTRA / FICTIONAL EVIDENCE ONLY')
        canvas.drawRightString(w-42, 25, f'Page {document.page}')
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
