"""Validate and render the fixed MagBench-Tasks cohorts and MagBench-PES results."""
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from html import escape
import json
import math
import re
from pathlib import Path

TASKS = {
    'ground_state': ('Magnetic ground state', 240),
    'hull': ('Magnetic phase stability', 191),
    'phonons': ('Phonon spectrum', 111),
    'J': ('Magnetic exchange', 172),
    'magnetovolume': ('Magnetovolume coupling', 133),
}
VERSION = '0.3.0-preview.1'


def read(path):
    return json.loads(path.read_bytes())


def validate(scores):
    def require(ok, field):
        if not ok:
            raise ValueError(f'Inconsistent MagBench-Tasks {field}')

    require(scores['protocol_version'] == VERSION, 'protocol')
    hull = scores['hull_protocol']
    require(hull == dict(competitors=9424, missing=0, energy_convention='raw_plus_MP2020',
                         target='selected_stage_one', reference='original_relaxation'), 'hull')
    rows = scores['materials']
    require(len(rows) == len({r['id'] for r in rows}) == 240, 'materials')
    require(scores['dimensions'].keys() == TASKS.keys(), 'dimensions')
    controls = {f'{i:03d}' for i in range(225, 274)}
    for group, n in [('original', 191), ('nonmagnetic', 49)]:
        cohort = [r for r in rows if (r['id'] in controls) == (group == 'nonmagnetic')]
        hits = sum(r['ground_state_pass'] for r in cohort)
        require(len(cohort) == n and scores['ground_state_breakdown'][group] ==
                dict(hits=hits, count=n, accuracy=hits/n), group)
    total = 0
    for key, (_, n) in TASKS.items():
        values = [r['scores'][key] for r in rows if r['scores'][key] is not None]
        require(len(values) == n and all(0 <= v <= 1 for v in values), key)
        mean = math.fsum(values) / n
        dim = scores['dimensions'][key]
        require(dim['weight'] == .2 and dim['materials'] == n and
                abs(dim['mean_material_score'] - mean) < 1e-12 and
                abs(dim['weighted_score'] - mean * .2) < 1e-12, key)
        total += mean * .2
    require(abs(total - scores['total_score']) < 1e-12, 'total')
    for r in rows:
        require(r['scores']['ground_state'] == int(r['ground_state_pass']), 'ground state')
        for key in TASKS.keys() - {'ground_state'}:
            v = r['scores'][key]
            require(r['id'] not in controls or v is None, 'control')
            require(r['ground_state_pass'] or v in (None, 0), 'gate')


def entries(root):
    folder = Path(root) / 'preview240'
    result = {}
    for d in sorted((folder / 'entries').iterdir()):
        if not d.is_dir():
            continue
        card = read(d/'card.json')
        for field in ('name', 'training', 'weights', 'moments', 'exchange'):
            if not isinstance(card[field], str) or not card[field].strip():
                raise ValueError(f'Missing {field} in {d.name}')
        if not isinstance(card['head_decides_ground'], bool):
            raise ValueError('Specify the moment route')
        if 'citation' in card and not all(card[k].startswith('https://') for k in
                                         ('paper', 'base_checkpoint', 'base_licence')):
            raise ValueError('Missing public reference')
        hashes = read(d/'sha256.json')
        if set(hashes) != {'scores.json', 'phonons.jsonl', 'predictions.json', 'hull_energies.json'}:
            raise ValueError('Incomplete prediction manifest')
        for name, record in hashes.items():
            if not (isinstance(record.get('size'), int) and record['size'] > 0
                    and re.fullmatch('[a-f0-9]{64}', record.get('sha256', ''))):
                raise ValueError(f'Invalid digest or size for {d.name}/{name}')
        raw = (d/'scores.json').read_bytes()
        if hashes['scores.json'] != dict(size=len(raw), sha256=sha256(raw).hexdigest()):
            raise ValueError(f'Changed {d.name}/scores.json')
        scores = read(d/'scores.json')
        validate(scores)
        result[d.name] = card, scores
    pes = read(folder/'pes.json')
    if [x['n'] for x in pes] != [188, 112, 387] or not result:
        raise ValueError('Missing benchmark records')
    for group in pes:
        if group['results'].keys() != result.keys():
            raise ValueError('Missing PES results')
        for row in group['results'].values():
            if not (0 <= row['order_percent'] <= 100 and 0 <= row['mae_meV_atom'] < math.inf):
                raise ValueError('Invalid PES metric')
    return dict(sorted(result.items(), key=lambda pair: -pair[1][1]['total_score'])), pes


def display(score):
    return str(Decimal(str(score)).quantize(Decimal('.001'), rounding=ROUND_HALF_UP))


def link(key, card):
    return f'<a href="models/{escape(key)}.html">{escape(card["name"])}</a>'


def table(headers, rows, name):
    head = ''.join(f'<th scope="col">{label}</th>' for label in headers)
    body = ''
    for first, *rest in rows:
        cells = ''.join(f'<td data-label="{label}">{v}</td>' for label, v in zip(headers[1:], rest))
        body += f'<tr><th scope="row">{first}</th>{cells}</tr>'
    return (f'<table class="results" id="{name}"><thead><tr>{head}</tr></thead>'
            f'<tbody>{body}</tbody></table>')


def home(models):
    headers = ['Model', 'Total', *(f'{name} ({n})' for name, n in TASKS.values()),
               'Magnetic passes / 191', 'Control passes / 49']
    rows = []
    for key, (card, scores) in models.items():
        dims = scores['dimensions']
        groups = scores['ground_state_breakdown']
        rows.append([link(key, card), f"{scores['total_score']:.3f}",
                     *(display(dims[k]['mean_material_score']) for k in TASKS),
                     groups['original']['hits'], groups['nonmagnetic']['hits']])
    return f"""<section class="current"><h1>MagBench-Tasks</h1>
    <p>240 materials · 191 magnetic materials and 49 non-magnetic controls</p>
    {table(headers, rows, 'task-board')}
    <p>Each task score is the mean over the indicated number of materials.
    The total is the mean of the five task scores. Pass counts refer to the ground-state task.</p>
    <h2>Evaluation</h2>
    <p>Protocol {VERSION}. Each model evaluates the same 9,424 competing phases for its own hull.
    Controls enter only the ground-state task.</p>
    <p><a href="archive.html">191-material leaderboard (v0.2.1)</a></p></section>"""


def pes_page(models, sets):
    body = """<section class="current"><h1>MagBench-PES</h1>
    <p>Models receive the signed final DFT moments. Order is the share of correctly
    ordered state pairs with a DFT energy gap above 1 meV/atom. The error is the
    mean absolute error of energy differences between magnetic states.
    The three sets have no chemical formula in common.</p>"""
    descriptions = [
        '188 materials with experimental magnetic structures from MAGNDATA, 13,031 frames.',
        '112 further compounds with contributed structures and spin patterns, 2,231 calculations recomputed with the reference settings.',
        '387 structures from random structure search, 2,247 converged states. The compositions are absent from Prophet-Spin training and backbone pretraining. We did not screen this set against the pretraining data of the public mMACE checkpoint.',
    ]
    for i, group in enumerate(sets):
        rows = []
        for key, (card, _) in models.items():
            metrics = group['results'][key]
            rows.append([link(key, card), f"{metrics['order_percent']:.2f}%",
                         f"{metrics['mae_meV_atom']:.2f}"])
        body += f"<h2>{escape(group['name'])}</h2><p>{descriptions[i]}</p>"
        body += table(['Model', 'Order', 'Energy-difference MAE (meV/atom)'], rows, f'pes-{i}')
    return body + """<h2>Data availability</h2><p>We plan to deposit ELEMENTA-Spin, the split, the third MagBench-PES set and the evaluation results on Hugging Face on publication.</p></section>"""


def model_page(card, scores):
    s = scores['ground_state_breakdown']
    body = f"""<section class="current"><h1>{escape(card['name'])}</h1>
    <p>MagBench-Tasks · {VERSION} · Total {scores['total_score']:.3f}</p>
    <p>Ground-state passes · {s['original']['hits']} of 191 magnetic materials ·
    {s['nonmagnetic']['hits']} of 49 controls</p>"""
    for label, field in [('Training', 'training'), ('Weights', 'weights'),
                         ('Predictions', 'prediction_status'), ('Ground-state moments', 'moments'),
                         ('Exchange and volume coupling', 'exchange')]:
        value = escape(card[field])
        if field == 'weights' and card.get('archive_model') == 'prophet-spin-v2l':
            value = value.replace('Prophet-Spin v2L', '<a href="prophet-spin-v2l.html">Prophet-Spin v2L</a>')
            value += ' ' + escape(card['weight_status']) + '.'
        body += f'<h2>{label}</h2><p>{value}</p>'
    if 'citation' in card:
        body += f"""<h2>References</h2><p><a href="{escape(card['paper'])}">{escape(card['citation'])}</a></p>
        <p><a href="{escape(card['base_checkpoint'])}">Public checkpoint · Junwen Yin, PSDI {escape(card['base_version'])}</a> ·
        <a href="{escape(card['base_licence'])}">CC BY 4.0</a></p>"""
    rows = [[task, n, display(scores['dimensions'][key]['mean_material_score'])]
            for key, (task, n) in TASKS.items()]
    return body + '<h2>Task scores</h2>' + table(['Task', 'Materials', 'Score'], rows, 'task-results') + '</section>'
