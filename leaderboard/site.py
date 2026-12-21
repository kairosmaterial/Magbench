"""Build the public pages from the current result records."""
import html
from pathlib import Path
import re
import shutil

import markdown

from . import tasks
from .datasets import load_datasets, references

ROOT = Path(__file__).resolve().parents[1]


def check_build(output):
    for path in Path(output).rglob('*'):
        if path.is_file() and path.suffix in ('.html','.js','.json','.css'):
            if 'to be provided' in path.read_text().casefold():
                raise ValueError('Unconfirmed placeholder in build: '+str(path.relative_to(output)))


def esc(value):
    return html.escape(str(value), quote=True)


def page(title, body, *, depth=0):
    prefix = '../'*depth
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="description" content="MagBench-PES and MagBench-Tasks results for magnetic interatomic potentials."><title>{esc(title)} · MagBench</title><link rel="icon" href="{prefix}assets/kairos-mark.png"><link rel="stylesheet" href="{prefix}assets/style.css"></head><body><a class="skip" href="#main">Skip to content</a><header class="masthead"><a class="brand" href="{prefix}index.html" aria-label="Kairos Materials, MagBench home"><img class="logo" src="{prefix}assets/kairos-mark.png" alt=""><span>KAIROS MATERIALS<br><small>MagBench</small></span></a><nav aria-label="Main navigation"><a href="{prefix}index.html">MagBench-Tasks</a><a href="{prefix}pes.html">MagBench-PES</a><a href="{prefix}datasets.html">Datasets</a><a href="{prefix}protocol.html">Protocol</a><a href="{prefix}submit.html">Submissions</a><a href="{prefix}runner.html">Runner</a><a href="https://github.com/kairosmaterial/Magbench">Repository ↗</a><a href="https://huggingface.co/datasets/kairosmaterial/Magbench">Dataset ↗</a></nav></header><main id="main">{body}</main></body></html>'''



def dataset_body(records, models):
    usage = references(models, records)
    blocks = ''
    def paragraphs(text):
        parts = []
        pattern = re.compile(r'\[([^\]\n]+)\]\((https://[^\s()<>"]+)\)')
        for paragraph in text.split('\n\n'):
            if not paragraph.strip():continue
            cursor = 0;content = ''
            for match in pattern.finditer(paragraph):
                content += esc(paragraph[cursor:match.start()])+f'<a href="{esc(match[2])}">{esc(match[1])}</a>'
                cursor = match.end()
            parts.append('<p>'+content+esc(paragraph[cursor:])+'</p>')
        return ''.join(parts)
    for key, record in records.items():
        if not usage[key]:
            continue
        links = ', '.join(
            f'<a href="models/{esc(model)}.html">{esc(name)}</a> ({esc(stage)})'
            for model, name, stage in usage[key])
        blocks += f'<section id="{esc(key)}"><h2>{esc(record["name"])}</h2>'
        blocks += f'<p>{links}</p>' + paragraphs(record['description'])
        if record.get('elements'):
            blocks += '<p>Elements · ' + esc(', '.join(record['elements'])) + '</p>'
        if 'states_per_geometry' in record['magnetic']:
            blocks += '<p>States per geometry · ' + esc(record['magnetic']['states_per_geometry']) + '</p>'
        if 'notes' in record:
            blocks += paragraphs(record['notes'])
        blocks += '</section>'
    return f'<article class="document" id="datasets"><h1>Training datasets</h1>{blocks}</article>'


def document(source):
    content = markdown.markdown(source.read_text(), extensions=['tables', 'fenced_code', 'toc'])
    content = content.replace('<table>', '<div class="table-frame" tabindex="0"><table>')
    return '<article class="document">' + content.replace('</table>', '</table></div>') + '</article>'


def build(root=ROOT, output=None):
    root = Path(root)
    output = Path(output or root / 'site/dist')
    models, pes = tasks.entries(root)
    records = load_datasets(root)
    pages = {
        'index.html': page('MagBench-Tasks', tasks.home(models)),
        'pes.html': page('MagBench-PES', tasks.pes_page(models, pes)),
        'datasets.html': page('Datasets', dataset_body(records, models)),
    }
    for key, (card, scores) in models.items():
        body = tasks.model_page(card, scores, models, pes, records)
        pages[f'models/{key}.html'] = page(card['name'], body, depth=1)
    for source, target, title in [('PROTOCOL.md', 'protocol.html', 'Protocol'),
                                  ('CONTRIBUTING.md', 'submit.html', 'Submissions'),
                                  ('preview240/RUNNER.md', 'runner.html', 'Runner guide')]:
        pages[target] = page(title, document(root / source))
    (output / 'models').mkdir(parents=True, exist_ok=True)
    assets = root / 'site/assets'
    for folder in (output, output / 'models'):
        for stale in folder.glob('*.html'):
            if stale.relative_to(output).as_posix() not in pages:
                stale.unlink()
    (output / 'data.json').unlink(missing_ok=True)
    for stale in (output / 'assets').glob('*'):
        if stale.is_file() and not (assets / stale.name).exists():
            stale.unlink()
    shutil.copytree(assets, output / 'assets', dirs_exist_ok=True)
    for name, content in pages.items():
        (output / name).write_text(content)
    (output / '.nojekyll').touch()
    check_build(output)
    return {'models': models, 'datasets': records}
