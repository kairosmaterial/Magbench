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
    'hull': ('Magnetic phase stability', 190),
    'phonons': ('Phonon spectrum', 111),
    'J': ('Magnetic exchange', 168),
    'magnetovolume': ('Magnetovolume coupling', 131),
}
VERSION = '0.3.0-preview.2'


def read(path):
    return json.loads(path.read_bytes())


def validate(scores, coverage=None):
    def require(ok, field):
        if not ok:
            raise ValueError(f'Inconsistent MagBench-Tasks {field}')

    require(scores['protocol_version'] == VERSION, 'protocol')
    hull = scores['hull_protocol']
    n_pool = 9424 if coverage is None else coverage['competitors']
    require(hull == dict(competitors=n_pool, missing=9424-n_pool, energy_convention='raw_plus_MP2020',
                         target='selected_stage_one', reference='original_relaxation'), 'hull')
    rows = scores['materials']
    require(len(rows) == len({r['id'] for r in rows}) == 240, 'materials')
    require(scores['dimensions'].keys() == TASKS.keys(), 'dimensions')
    controls = {f'{i:03d}' for i in range(225, 274)}
    if coverage is not None:
        supported = set(coverage['materials'])
        require(len(supported) == len(coverage['materials']) == 47 and
                len(supported & controls) == 16 and n_pool == 513 and
                supported <= {r['id'] for r in rows}, 'coverage')
        require(all(v in (0, None) for r in rows if r['id'] not in supported
                    for v in r['scores'].values()), 'unsupported material')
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
        pes_only = card.get('pes_only') is True
        fields = ('name', 'training', 'weights')
        for field in fields if pes_only else fields + ('moments', 'exchange'):
            if not isinstance(card[field], str) or not card[field].strip():
                raise ValueError(f'Missing {field} in {d.name}')
        if not pes_only and not isinstance(card['head_decides_ground'], bool):
            raise ValueError('Specify the moment route')
        if 'citation' in card and not all(card[k].startswith('https://') for k in
                                         ('paper', 'base_checkpoint', 'base_licence')):
            raise ValueError('Missing public reference')
        if pes_only:
            if (d/'scores.json').exists() or (d/'sha256.json').exists():
                raise ValueError(f'Unexpected Tasks files for {d.name}')
            result[d.name] = card, None
            continue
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
        validate(scores, card['coverage'] if d.name == 'magpt' else None)
        result[d.name] = card, scores
    pes = read(folder/'pes.json')
    if [x['n'] for x in pes] != [188, 112, 387] or not result:
        raise ValueError('Missing benchmark records')
    for group in pes:
        if group['results'].keys() != result.keys():
            raise ValueError('Missing PES results')
        subset = group['magpt_subset']
        if (subset['results'].keys() != result.keys() or set(subset['axes']) != set('xyz')
                or subset['results']['magpt'] != subset['axes']['z']
                or not 0 < subset['pairs'] < subset['full_pairs']):
            raise ValueError('Invalid MagPT subset')
        for row in (*subset['results'].values(), *subset['axes'].values()):
            if not (0 <= row['correct'] <= subset['pairs'] and 0 <= row['mae_meV_atom'] < math.inf):
                raise ValueError('Invalid subset metric')
        for key, row in group['results'].items():
            if key == 'magpt':
                expected = 100 * subset['axes']['z']['correct'] / subset['full_pairs']
                if row['mae_meV_atom'] is not None or row['order_percent'] != expected:
                    raise ValueError('Invalid MagPT full-set metric')
            elif not (0 <= row['order_percent'] <= 100 and 0 <= row['mae_meV_atom'] < math.inf):
                raise ValueError('Invalid PES metric')
    return {key: result[key] for key in pes[0]['results']}, pes


def task_entries(models):
    scored = ((key, entry) for key, entry in models.items() if entry[1] is not None)
    return sorted(scored, key=lambda pair: -pair[1][1]['total_score'])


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
    style = 'results stacked' if len(headers) > 3 else 'results'
    return (f'<table class="{style}" id="{name}"><thead><tr>{head}</tr></thead>'
            f'<tbody>{body}</tbody></table>')


COVERAGE = ('MagPT supports 47 of 240 materials and 457 of 2,644 core pairs, 83 of 4,653 '
            'independent pairs and 603 of 5,497 pairs in the third set, with all other '
            'materials and pairs scoring zero.')


def home(models):
    headers = ['Model', 'Total', *(f'{name} ({n})' for name, n in TASKS.values()),
               'Magnetic passes / 191', 'Control passes / 49']
    rows = []
    for key, (card, scores) in task_entries(models):
        dims = scores['dimensions']
        groups = scores['ground_state_breakdown']
        rows.append([link(key, card), f"{scores['total_score']:.3f}",
                     *(display(dims[k]['mean_material_score']) for k in TASKS),
                     groups['original']['hits'], groups['nonmagnetic']['hits']])
    return f"""<section class="current"><h1>MagBench-Tasks</h1>
    <p>240 materials · 191 magnetic materials and 49 non-magnetic controls</p>
    {table(headers, rows, 'task-board')}
    <p>{COVERAGE}</p>
    <p>Each task score is the mean over the indicated number of materials.
    The total is the mean of the five task scores. Pass counts refer to the ground-state task.</p>
    <h2>Evaluation</h2>
    <p>Protocol {VERSION}. Each model uses its own energies for competing phases.
    MagPT uses all 513 phases needed for its covered systems. The other models use all 9,424 phases.
    Controls enter only the ground-state task.</p>
</section>"""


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
    body += f'<p>{COVERAGE}</p>'
    body += '<p>— Energy-difference MAE is undefined on a full set when some pairs have no prediction.</p>'
    for i, group in enumerate(sets):
        rows = []
        for key, (card, _) in models.items():
            metrics = group['results'][key]
            mae = metrics['mae_meV_atom']
            rows.append([link(key, card), f"{metrics['order_percent']:.2f}%",
                         '—' if mae is None else f'{mae:.2f}'])
        body += f"<h2>{escape(group['name'])}</h2><p>{descriptions[i]}</p>"
        body += table(['Model', 'Order', 'Energy-difference MAE (meV/atom)'], rows, f'pes-{i}')
    return body + """<h2>Data availability</h2>
    <p>All three sets are available in <a href="https://huggingface.co/datasets/kairosmaterial/Magbench/tree/97b0a734c8a2c502cb11eab9b1c06c2c52faf49b/pes">kairosmaterial/Magbench on Hugging Face</a>.
    See the <a href="runner.html#magbench-pes">runner guide</a> for download and scoring commands.</p>
    <p>We plan to deposit ELEMENTA-Spin, the split and the evaluation results on Hugging Face on publication.</p></section>"""


def subset_scores(scores, supported):
    rows = [r for r in scores['materials'] if r['id'] in supported]
    means = {}
    for key in TASKS:
        values = [r['scores'][key] for r in rows if r['scores'][key] is not None]
        means[key] = math.fsum(values) / len(values)
    return means, math.fsum(means.values()) / len(TASKS)


def comparisons(models, sets):
    supported = set(models['magpt'][0]['coverage']['materials'])
    rows = []
    for _, (card, scores) in task_entries(models):
        means, total = subset_scores(scores, supported)
        rows.append([escape(card['name']), display(total), *(display(means[k]) for k in TASKS)])
    headers = ['Model', 'Total', 'Ground state (47)', 'Phase stability (31)', 'Phonons (24)',
               'Exchange (24)', 'Magnetovolume (18)']
    body = '<h2>MagBench-Tasks on supported materials</h2>'
    body += '<p>All three models are scored on the same 31 magnetic materials and 16 controls. Each task uses the count in its heading.</p>'
    body += table(headers, rows, 'subset-tasks')
    body += '<h2>MagBench-PES on supported structures</h2>'
    body += '<p>All models use the same structures and pairs within each set. Each cell gives order accuracy (%) / energy-difference MAE (meV/atom). MagPT uses z.</p>'
    rows, axes = [], []
    for group in sets:
        sub = group['magpt_subset']
        label = (f"{escape(group['name'])}<br><small>{sub['structures']} structures · "
                 f"{sub['pairs']} pairs · {sub['differences']} energy differences</small>")

        def cell(row):
            return f"{100 * row['correct'] / sub['pairs']:.2f}% / {row['mae_meV_atom']:.2f}"

        rows.append([label, *(cell(sub['results'][k]) for k in models)])
        axes.append([label, *(cell(sub['axes'][k]) for k in 'xyz')])
    body += table(['Set', *(escape(c['name']) for c, _ in models.values())], rows, 'subset-pes')
    body += '<h2>MagPT sensitivity to moment direction</h2>'
    body += '<p>Order accuracy (%) / energy-difference MAE (meV/atom) on the same pairs for each Cartesian axis.</p>'
    return body + table(['Set', 'x', 'y', 'z'], axes, 'subset-axes')


def model_page(card, scores, models=None, sets=None, datasets=None):
    body = f'<section class="current"><h1>{escape(card["name"])}</h1>'
    if scores is None:
        body += '<p><a href="../pes.html">MagBench-PES results</a></p>'
    else:
        s = scores['ground_state_breakdown']
        body += f"""
    <p>MagBench-Tasks · {VERSION} · Total {scores['total_score']:.3f}</p>
    <p>Ground-state passes · {s['original']['hits']} of 191 magnetic materials ·
    {s['nonmagnetic']['hits']} of 49 controls</p>"""
    if 'coverage' in card:
        body += f'<p>{COVERAGE}</p>'
        body += '<p>Of the 193 excluded materials, 192 contain an element outside the training data. One has a nonzero reference moment on an element without spin support.</p>'
        body += f"<p>{escape(card['axis'])}</p>"
        body += comparisons(models, sets)
    for label, field in [('Training', 'training'), ('Weights', 'weights'),
                         ('Predictions', 'prediction_status'), ('Ground-state moments', 'moments'),
                         ('Exchange and volume coupling', 'exchange')]:
        if scores is None and field in ('moments', 'exchange'):
            continue
        value = escape(card[field])
        if field == 'training' and datasets:
            for ref in card.get('training_sets', []):
                key = ref['dataset_key']
                label = escape(datasets[key]['name'])
                link = f'<a href="../datasets.html#{escape(key)}">{label}</a>'
                if label in value:
                    value = value.replace(label, link, 1)
                else:
                    value += f' {escape(ref["usage"].capitalize())} dataset · {link}'
        if field == 'weights' and 'weight_status' in card:
            value += ' ' + escape(card['weight_status']) + '.'
        body += f'<h2>{label}</h2><p>{value}</p>'
    if 'coverage' in card:
        commit = escape(card['commit'])
        source = escape(card['repository']) + '/tree/' + commit
        body += f'''<h2>Element coverage</h2>
        <p>The MagPT repository reports {len(card['training_elements'])} training elements.
        The checkpoint accepts spin inputs for {len(card['spin_elements'])} of them.
        The {len(card['mapped_untrained'])} additional elements in its type map are absent from training
        ({', '.join(map(escape, card['mapped_untrained']))}).</p>
        <p>{escape(card['overlap'])}</p>
        <h2>Implementation check</h2><p>{escape(card['implementation'])}</p>
        <h2>Sources</h2>
        <p><a href="{source}">MagPT repository</a> · <a href="{escape(card['base_licence'])}">{escape(card['licence'])}</a><br>
        Commit <code>{commit}</code></p>
        <p><a href="{escape(card['base_checkpoint'])}">MagPT_399168.pth</a><br>
        SHA256 <code>{escape(card['checkpoint_sha256'])}</code></p>
        <p><a href="{escape(card['paper'])}">{escape(card['citation'])}</a></p>'''
    elif 'citation' in card:
        body += f"""<h2>References</h2><p><a href="{escape(card['paper'])}">{escape(card['citation'])}</a></p>
        <p><a href="{escape(card['base_checkpoint'])}">Public checkpoint · Junwen Yin, PSDI {escape(card['base_version'])}</a> ·
        <a href="{escape(card['base_licence'])}">CC BY 4.0</a></p>"""
    if scores is None:
        return body + '</section>'
    rows = [[task, n, display(scores['dimensions'][key]['mean_material_score'])]
            for key, (task, n) in TASKS.items()]
    title = 'MagBench-Tasks on all 240 materials' if 'coverage' in card else 'Task scores'
    return body + f'<h2>{title}</h2>' + table(['Task', 'Materials', 'Score'], rows, 'task-results') + '</section>'
