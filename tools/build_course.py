#!/usr/bin/env python3
"""Build the README lecture table and course site from metadata and local PDFs."""
import argparse
import copy
from datetime import date
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
BEGIN = '<!-- BEGIN LECTURE TABLE -->'
END = '<!-- END LECTURE TABLE -->'
PDF_NAME = re.compile(r'(?P<date>\d{2}-\d{2}-\d{4}|\d{4}-\d{2}-\d{2})(?:--(?P<title>.+))?\.pdf', re.I)
MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')
DAYS = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')


def iso_date(value, context):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError(f'{context}: expected an ISO date YYYY-MM-DD.')
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f'{context}: invalid date {value!r}.') from error


def string_field(record, key, context, default=''):
    value = record.get(key, default)
    if not isinstance(value, str):
        raise ValueError(f'{context}: {key} must be a string.')
    return value


def discover_notes(root, directory):
    """Return date-keyed (repository-relative path, optional title) pairs."""
    if not isinstance(directory, str) or not directory.strip() or '\\' in directory:
        raise ValueError('notes_directory must be a nonempty repository-relative directory.')
    relative = PurePosixPath(directory)
    if relative.is_absolute() or '..' in relative.parts or relative == PurePosixPath('.'):
        raise ValueError('notes_directory must stay inside the repository.')
    folder = root / relative
    if not folder.resolve().is_relative_to(root.resolve()):
        raise ValueError('notes_directory must stay inside the repository.')
    if not folder.exists():
        return {}  # A new course may not have uploaded any notes yet.
    if not folder.is_dir():
        raise ValueError(f'notes_directory is not a directory: {directory}')
    notes = {}
    for path in sorted(folder.rglob('*')):
        if path.suffix.lower() != '.pdf':
            continue
        relative_path = path.relative_to(root).as_posix()
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'Expected a regular PDF file: {relative_path}')
        match = PDF_NAME.fullmatch(path.name)
        if not match or (match['title'] is not None and not match['title'].strip()):
            raise ValueError(f'Invalid notes filename {relative_path!r}; use MM-DD-YYYY.pdf or YYYY-MM-DD.pdf, optionally followed by --Topic before .pdf.')
        raw_date = match['date']
        if len(raw_date.split('-')[0]) == 2:
            month, day, year = raw_date.split('-')
            raw_date = f'{year}-{month}-{day}'
        parsed = iso_date(raw_date, relative_path)
        if parsed in notes:
            raise ValueError(f'Duplicate PDF date {parsed}: {notes[parsed][0]} and {relative_path}. Keep one PDF per date.')
        notes[parsed] = (relative_path, (match['title'] or '').strip())
    return notes


def resolve_course(data, root):
    """Compile metadata and discovered PDFs without modifying the input data."""
    root = Path(root).resolve()
    if not isinstance(data, dict):
        raise ValueError('course.json must contain an object.')
    repository = string_field(data, 'repository', 'course.json')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+', repository):
        raise ValueError('repository must have the form GitHub-owner/repository-name.')
    branch = string_field(data, 'branch', 'course.json', 'main')
    if not branch.strip() or any(ord(char) < 32 for char in branch):
        raise ValueError('branch must be a nonempty Git reference without control characters.')
    notes = discover_notes(root, data.get('notes_directory', 'lecture_notes'))
    authored = data.get('lectures', [])
    if not isinstance(authored, list):
        raise ValueError('lectures must be an array.')
    by_date = {}
    for position, record in enumerate(authored, 1):
        context = f'lectures entry {position}'
        if not isinstance(record, dict):
            raise ValueError(f'{context} must be an object.')
        parsed = iso_date(record.get('iso_date'), context)
        if parsed in by_date:
            raise ValueError(f'Duplicate metadata date {parsed}. Keep one schedule entry per date.')
        if not isinstance(record.get('break', False), bool):
            raise ValueError(f'{context}: break must be true or false.')
        for key in ('title', 'reading', 'scribe', 'recording_url'):
            string_field(record, key, context)
        recording = record.get('recording_url', '')
        if recording and (urlsplit(recording).scheme not in ('https', 'http') or not urlsplit(recording).netloc):
            raise ValueError(f'{context}: recording_url must be an absolute HTTP(S) URL.')
        if record.get('break') and parsed in notes:
            raise ValueError(f'PDF on no-class date {parsed}: {notes[parsed][0]}. Update the break entry or the filename.')
        by_date[parsed] = record

    resolved = copy.deepcopy(data)
    rows = []
    number = 0
    raw_base = f'https://raw.githubusercontent.com/{repository}/{quote(branch, safe="")}/'
    for parsed in sorted(set(by_date) | set(notes)):
        row = copy.deepcopy(by_date.get(parsed, {}))
        is_break = row.get('break', False)
        path, filename_title = notes.get(parsed, ('', ''))
        title = row.get('title', '').strip() or filename_title
        title = title or ('No lecture' if is_break else 'Lecture notes' if path else 'Topic to be announced')
        if not is_break:
            number += 1
        row.update({
            'iso_date': parsed.isoformat(),
            'day': DAYS[parsed.weekday()],
            'date': f'{MONTHS[parsed.month - 1]} {parsed.day}',
            'number': '' if is_break else str(number),
            'title': title,
            'reading': row.get('reading', ''),
            'scribe': row.get('scribe', ''),
            'recording_url': row.get('recording_url', ''),
            'break': is_break,
            'notes_path': path,
            'notes_url': raw_base + quote(path, safe='/') if path else '',
        })
        rows.append(row)
    resolved['lectures'] = rows
    # The renderer uses the first GitHub shortcut for its source footer.
    shortcuts = resolved.get('shortcuts', [])
    if not isinstance(shortcuts, list) or any(not isinstance(item, dict) for item in shortcuts):
        raise ValueError('shortcuts must be an array of objects.')
    resolved['shortcuts'] = [{'label': 'Course repository', 'url': f'https://github.com/{repository}'}] + [
        item for item in shortcuts if item.get('label', '').lower() != 'course repository'
    ]
    return resolved


def table_cell(value):
    """Preserve authored Markdown while protecting table delimiters."""
    text = str(value).replace('\r\n', '\n').replace('\r', '\n').replace('\n', '<br>')
    return re.sub(r'(\\*)\|', lambda m: m[1] + ('\\' if len(m[1]) % 2 == 0 else '') + '|', text)


def markdown_url(value):
    return quote(value, safe='/:#?&=@!$+,;~%[]')


def render_readme_table(data):
    output = ['| No. | Day | Date | Lecture title | References | Scribe |',
              '| --- | --- | --- | --- | --- | --- |']
    for row in data['lectures']:
        title = table_cell(row['title'])
        materials = []
        if row['notes_path']:
            materials.append(f'[Notes]({quote(row["notes_path"], safe="/")})')
        if row['recording_url']:
            materials.append(f'[Recording]({markdown_url(row["recording_url"])})')
        if materials:
            title += '<br>' + ', '.join(materials)
        cells = [table_cell(row[key]) for key in ('number', 'day', 'date')]
        cells += [title, table_cell(row['reading']), table_cell(row['scribe'])]
        output.append('| ' + ' | '.join(cells) + ' |')
    return '\n'.join(output)


def update_readme(source, table):
    for marker in (BEGIN, END):
        if source.count(marker) != 1:
            raise ValueError(f'README.md must contain exactly one {marker} marker.')
        if not re.search(r'^' + re.escape(marker) + r'[ \t]*\r?$', source, re.M):
            raise ValueError(f'README.md marker must be on its own line: {marker}')
    first = source.index(BEGIN) + len(BEGIN)
    last = source.index(END)
    if first > last:
        raise ValueError('README.md lecture-table markers are reversed.')
    newline = '\r\n' if '\r\n' in source else '\n'
    return source[:first] + newline + table.replace('\n', newline) + newline + source[last:]


def render_site(root, data):
    path = root / 'tools' / 'render_course.py'
    spec = importlib.util.spec_from_file_location('course_renderer', path)
    if spec is None or spec.loader is None:
        raise ValueError(f'Cannot load the course renderer: {path}')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.render(data)
    if not isinstance(result, str):
        raise ValueError('The course renderer must return HTML as a string.')
    return result


def write_if_changed(path, content):
    if path.is_file() and not path.is_symlink() and path.read_bytes() == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.' + path.name + '.', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    return True


def build(root=ROOT):
    root = Path(root).resolve()
    data = json.loads((root / 'course.json').read_bytes().decode('utf-8'))
    resolved = resolve_course(data, root)
    original = (root / 'README.md').read_bytes().decode('utf-8')
    readme = update_readme(original, render_readme_table(resolved)).encode('utf-8')
    outputs = {'index.html': render_site(root, resolved).encode('utf-8'), '.nojekyll': b''}
    assets = root / 'course_site' / 'assets'
    if not assets.is_dir():
        raise ValueError('Missing course_site/assets directory.')
    for path in sorted(assets.rglob('*')):
        if path.is_symlink():
            raise ValueError(f'Course assets must not be symlinks: {path.relative_to(root)}')
        if path.is_file():
            outputs['assets/' + path.relative_to(assets).as_posix()] = path.read_bytes()

    # All source validation, rendering, and asset reads precede any output writes.
    destination = root / '_site'
    if destination.is_symlink() or any(path.is_symlink() for path in destination.rglob('*')):
        raise ValueError('_site must not contain symlinks.')
    changed = []
    for relative, content in sorted(outputs.items()):
        if write_if_changed(destination / relative, content):
            changed.append('_site/' + relative)
    # _site is generated output; remove obsolete assets after successful rendering.
    asset_destination = destination / 'assets'
    for path in sorted(asset_destination.rglob('*')):
        if path.is_file() and path.relative_to(destination).as_posix() not in outputs:
            path.unlink()
            changed.append(path.relative_to(root).as_posix())
    if write_if_changed(root / 'README.md', readme):
        changed.append('README.md')
    return {'lectures': sum(not row['break'] for row in resolved['lectures']),
            'breaks': sum(row['break'] for row in resolved['lectures']),
            'notes': sum(bool(row['notes_path']) for row in resolved['lectures']),
            'changed_files': changed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT, help='Course repository root (default: parent of tools/).')
    args = parser.parse_args()
    try:
        result = build(args.root)
    except (ValueError, OSError) as error:
        parser.exit(1, f'Course build failed: {error}\n')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
