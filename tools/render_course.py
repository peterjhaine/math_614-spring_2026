#!/usr/bin/env python3
"""Render a reusable static course page; Python standard library only."""
import html
import re
from pathlib import Path
from string import Template
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
REFERENCE_CODES = set()

def escape(value):
    return html.escape(str(value), quote=True)

def href(value):
    value = str(value)
    if urlsplit(value).scheme not in ('', 'https', 'http', 'mailto'):
        raise ValueError(f'Unsupported URL scheme: {value}')
    return escape(value)

def link(text, url, **attrs):
    attributes = ''.join(f' {key.replace("_", "-")}="{escape(value)}"' for key, value in attrs.items())
    return f'<a href="{href(url)}"{attributes}>{escape(text)}</a>'

def math_inline(source):
    expressions = {
        'X': '<i>X</i>', 'n': '<i>n</i>', r'\mathrm{K}': '<span class="math">K</span>',
        '6': '6', r'\kappa_{\Sigma}': '<span class="math">κ<sub>Σ</sub></span>',
        r'\mathbf{R}^n': '<span class="math">ℝ<sup><i>n</i></sup></span>',
        r'\mathbf{R}^n \to \mathbf{Z}': '<span class="math">ℝ<sup><i>n</i></sup> → ℤ</span>',
    }
    return expressions.get(source.strip(), f'<span class="math">{escape(source)}</span>')

def rich(text):
    """Small, escaped Markdown subset used by the course source (no raw HTML)."""
    text = str(text)
    tokens = []
    def token(markup):
        tokens.append(markup)
        return f'\x00{len(tokens)-1}\x00'
    # Code is protected before links, math, or emphasis are processed.
    text = re.sub(r'`([^`]+)`', lambda m: token('<code>'+escape(m[1])+'</code>'), text)
    def markdown_link(match):
        parts = re.split(r'(\x00\d+\x00)', match[1])
        label = ''.join(tokens[int(part[1:-1])] if re.fullmatch(r'\x00\d+\x00', part) else rich(part) for part in parts)
        return token(f'<a href="{href(match[2])}">{label}</a>')
    text = re.sub(r'\[([^\[\]]+)\]\(([^\s)]+)\)', markdown_link, text)
    text = re.sub(r'\$([^$]+)\$', lambda m: token(math_inline(m[1])), text)
    def reference(m):
        return '['+token(link(m[1], '#ref-'+m[1])) if m[1] in REFERENCE_CODES else m[0]
    text = re.sub(r'\[([A-Za-z][A-Za-z0-9-]*)(?=[,;\]])', reference, text)
    text = escape(text)
    text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'(?<!\w)_(.+?)_(?!\w)', r'<em>\1</em>', text)
    return re.sub(r'\x00(\d+)\x00', lambda m: tokens[int(m[1])], text)

def markdown(text, heading_level=3):
    lines = str(text).splitlines()
    output = []
    paragraph = []
    bullets = []
    code = None
    def flush_paragraph():
        if paragraph:
            output.append('<p>'+rich(' '.join(paragraph))+'</p>')
            paragraph.clear()
    def flush_list():
        if bullets:
            output.append('<ul>'+''.join('<li>'+rich(item)+'</li>' for item in bullets)+'</ul>')
            bullets.clear()
    for line in lines:
        if line.startswith('```'):
            if code is None:
                flush_paragraph(); flush_list(); code=[]
            else:
                output.append('<pre><code>'+escape('\n'.join(code))+'</code></pre>'); code=None
            continue
        if code is not None:
            code.append(line); continue
        if not line.strip():
            flush_paragraph(); flush_list(); continue
        if re.match(r'^#{1,6} ',line):
            flush_paragraph(); flush_list()
            output.append(f'<h{heading_level}>'+rich(re.sub(r'^#+ ', '', line))+f'</h{heading_level}>')
        elif re.match(r'^[+-] ',line):
            flush_paragraph(); bullets.append(line[2:])
        elif bullets:
            bullets[-1]+=' '+line.strip()
        else:
            paragraph.append(line.strip())
    flush_paragraph(); flush_list()
    if code is not None: raise ValueError('Unclosed code block')
    return '\n'.join(output)

def paragraphs(items):
    return ''.join(f'<p>{rich(item)}</p>' for item in items)

def render(data):
    global REFERENCE_CODES
    REFERENCE_CODES = {r['code'] for r in data['resources']}
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',data['slug']):
        raise ValueError('Course slug must use lowercase letters, numbers, and single hyphens.')
    values = {key:escape(data[key]) for key in ('title','number','term','institution','institution_short','meta_description')}
    source_link = next((item['url'] for item in data['shortcuts'] if 'github.com' in item['url']), None)
    values['course_source'] = link('Course source', source_link) if source_link else ''
    values['description'] = paragraphs(data.get('description',[]))
    values['topics'] = '<h3>Topics</h3><ul class="course-topics">'+''.join(f'<li>{rich(topic)}</li>' for topic in data.get('topics',[]))+'</ul>' if data.get('topics') else ''
    values['prerequisites'] = '<h3>Prerequisites</h3>'+paragraphs(data['prerequisites']) if data.get('prerequisites') else ''
    values['details'] = ''.join(f'<div><dt>{escape(item["label"])}</dt><dd>{link(item["value"],item["url"]) if item.get("url") else escape(item["value"])}'+(f'<span class="detail-note">{escape(item["note"])}</span>' if item.get('note') else '')+'</dd></div>' for item in data['details'])
    values['lecture_intro'] = f'<p class="lecture-intro">{rich(data["lecture_intro"])}</p>' if data.get('lecture_intro') else ''
    values['lecture_links'] = '<div class="lecture-links">'+''.join('<div>'+link(item['label'],item['url'])+(f'<span>{escape(item["note"])}</span>' if item.get('note') else '')+'</div>' for item in data.get('lecture_links',[]))+'</div>'
    lectures = data.get('lectures',[])
    n = sum(not item.get('break') for item in lectures)
    rows = []
    for lecture in lectures:
        date = f'<time datetime="{escape(lecture["iso_date"])}">{escape(lecture["date"])}</time><span class="lecture-day">{escape(lecture["day"])}</span>'
        if lecture.get('break'):
            rows.append(f'<tr class="lecture-break" data-break role="row"><td role="cell" class="lecture-number"><span aria-hidden="true">—</span></td><td role="cell" class="lecture-date">{date}</td><td role="cell" colspan="3">{rich(lecture["title"])}</td></tr>')
            continue
        reading = f'<div class="lecture-reading">{rich(lecture["reading"])}</div>' if lecture.get('reading') else ''
        material = []
        if lecture.get('notes_url'): material.append(link('Notes',lecture['notes_url'],aria_label=f'Lecture {lecture["number"]} notes (PDF)'))
        if lecture.get('recording_url'): material.append(link('Recording',lecture['recording_url'],aria_label=f'Lecture {lecture["number"]} recording'))
        if not material: material=['<span aria-hidden="true">—</span><span class="visually-hidden">No materials linked</span>']
        rows.append(f'<tr data-lecture role="row"><th role="rowheader" scope="row" class="lecture-number"><span class="visually-hidden">Lecture </span>{escape(lecture["number"])}</th><td role="cell" class="lecture-date">{date}</td><td role="cell" class="lecture-topic">{rich(lecture["title"])}{reading}</td><td role="cell" class="lecture-scribe">{escape(lecture.get("scribe",""))}</td><td role="cell" class="lecture-materials">'+''.join(material)+'</td></tr>')
    values['lectures'] = f'''<div class="lecture-toolbar js-only"><div class="lecture-search"><label for="lecture-search">Search lectures</label><div class="search-control"><input type="search" id="lecture-search" placeholder="Topic, date, reference, or scribe…" aria-describedby="lecture-count" autocomplete="off"><button id="clear-search" type="button" hidden>Clear</button></div></div><p class="lecture-count" id="lecture-count" role="status" aria-live="polite" aria-atomic="true">{n} lectures</p></div><div class="course-table-wrap"><table class="course-table" role="table"><caption class="visually-hidden">Lecture schedule with dates, topics, references, scribes, notes, and recordings</caption><thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col" class="lecture-number"><abbr title="Lecture number">No.</abbr></th><th role="columnheader" scope="col">Date</th><th role="columnheader" scope="col">Topic &amp; reading</th><th role="columnheader" scope="col" class="lecture-scribe">Scribe</th><th role="columnheader" scope="col" class="lecture-materials">Materials</th></tr></thead><tbody role="rowgroup">'''+''.join(rows)+'''</tbody></table></div><p class="empty-search" id="empty-search" hidden>No lectures match your search. Try another topic or clear the search.</p>'''
    values['resources'] = ''.join(f'<article class="course-reference" id="ref-{escape(item["code"])}"><span class="resource-code">[{escape(item["code"])}]</span><div>{rich(item["citation"])}</div></article>' for item in data['resources'])
    values['assignments'] = markdown(data.get('assignments_markdown',''))
    values['scribe_rotation'] = '<p class="scribe-rotation"><span>Scribe rotation</span>'+escape(data['scribe_rotation'])+'</p>' if data.get('scribe_rotation') else ''
    guide = re.split(r'\n### ',data.get('guidelines_markdown',''))
    values['guidelines'] = markdown(guide[0])
    for part in guide[1:]:
        title,_,body = part.partition('\n')
        values['guidelines'] += '<details class="course-guideline"><summary>'+escape(title)+'</summary><div class="guideline-body">'+markdown(body,4)+'</div></details>'
    return Template((ROOT/'course_site/template.html').read_text()).substitute(values)

