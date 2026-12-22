"""Focused synchronization checks; all PDFs and outputs use temporary folders."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from build_course import BEGIN, END, build, render_readme_table, resolve_course, update_readme


class CourseBuildTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.data = {'repository': 'example/course', 'branch': 'main',
                     'notes_directory': 'lecture_notes', 'shortcuts': [], 'lectures': []}
        (self.root / 'tools').mkdir()
        (self.root / 'tools' / 'render_course.py').write_text(
            'import json\ndef render(data):\n    return json.dumps(data, ensure_ascii=False, sort_keys=True)\n',
            encoding='utf-8')
        (self.root / 'course_site' / 'assets').mkdir(parents=True)
        (self.root / 'course_site' / 'assets' / 'course.css').write_text('body { color: green; }\n')
        self.readme = '# Course\n\nOriginal prose.\n\n' + BEGIN + '\nOld table\n' + END + '\n\nReferences stay here.\n'
        (self.root / 'README.md').write_text(self.readme, encoding='utf-8')

    def pdf(self, filename):
        path = self.root / self.data['notes_directory'] / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'%PDF-1.4\n% Synthetic fixture; no document content.\n%%EOF\n')
        return path

    def save(self):
        (self.root / 'course.json').write_text(json.dumps(self.data, ensure_ascii=False) + '\n', encoding='utf-8')

    def rows(self):
        return resolve_course(self.data, self.root)['lectures']

    def test_add_attach_delete_preserves_authored_metadata(self):
        self.data['lectures'] = [
            {'iso_date': '2026-01-12', 'title': 'Authored title', 'reading': '[F, Chapter 1]',
             'scribe': 'Alex', 'recording_url': 'https://youtu.be/example', 'break': False},
            {'iso_date': '2026-01-14', 'title': 'Upcoming lecture'},
        ]
        self.save()
        original_json = (self.root / 'course.json').read_bytes()
        build(self.root)
        self.assertEqual(self.rows()[0]['notes_url'], '')
        pdf = self.pdf('01-12-2026--Filename title.pdf')
        result = build(self.root)
        self.assertEqual((result['lectures'], result['notes']), (2, 1))
        row = self.rows()[0]
        self.assertEqual((row['title'], row['reading'], row['scribe'], row['recording_url']),
                         ('Authored title', '[F, Chapter 1]', 'Alex', 'https://youtu.be/example'))
        self.assertIn('[Notes](lecture_notes/01-12-2026--Filename%20title.pdf)', (self.root / 'README.md').read_text())
        site = json.loads((self.root / '_site' / 'index.html').read_text())
        self.assertEqual(site['lectures'], self.rows())
        pdf.unlink()
        build(self.root)
        self.assertEqual(len(self.rows()), 2)
        self.assertEqual(self.rows()[0]['notes_url'], '')
        self.assertNotIn('[Notes]', (self.root / 'README.md').read_text())
        self.assertEqual((self.root / 'course.json').read_bytes(), original_json)

    def test_auto_rows_and_both_filename_formats(self):
        first = self.pdf('01-12-2026.pdf')
        self.pdf('2026-01-14--Cones and fans.pdf')
        rows = self.rows()
        self.assertEqual([row['title'] for row in rows], ['Lecture notes', 'Cones and fans'])
        first.unlink()
        self.assertEqual([row['iso_date'] for row in self.rows()], ['2026-01-14'])

    def test_dates_sort_and_number_around_breaks(self):
        self.data['lectures'] = [
            {'iso_date': '2026-01-17', 'title': 'Saturday makeup'},
            {'iso_date': '2026-01-14', 'title': 'No lecture', 'break': True},
            {'iso_date': '2026-01-12', 'title': 'First lecture'},
        ]
        rows = self.rows()
        self.assertEqual([row['iso_date'] for row in rows], ['2026-01-12', '2026-01-14', '2026-01-17'])
        self.assertEqual([row['number'] for row in rows], ['1', '', '2'])
        self.assertEqual([row['day'] for row in rows], ['Mon', 'Wed', 'Sat'])
        self.assertEqual(rows[0]['date'], 'Jan 12')

    def test_duplicate_pdf_and_metadata_dates_fail(self):
        self.pdf('01-12-2026.pdf')
        second = self.pdf('2026-01-12--Other copy.pdf')
        with self.assertRaisesRegex(ValueError, 'Duplicate PDF date 2026-01-12'):
            self.rows()
        second.unlink()
        self.data['lectures'] = [{'iso_date': '2026-01-12'}, {'iso_date': '2026-01-12'}]
        with self.assertRaisesRegex(ValueError, 'Duplicate metadata date'):
            self.rows()

    def test_invalid_names_dates_and_types_fail(self):
        for filename in ('notes.pdf', '02-30-2026.pdf', '2026-1-12.pdf', '01-12-2026--.pdf'):
            with self.subTest(filename=filename):
                path = self.pdf(filename)
                with self.assertRaises(ValueError):
                    self.rows()
                path.unlink()
        for record in ({'iso_date': '2026-02-30'}, {'iso_date': '2026-1-12'},
                       {'iso_date': '2026-01-12', 'break': 'false'},
                       {'iso_date': '2026-01-12', 'title': None}):
            with self.subTest(record=record):
                self.data['lectures'] = [record]
                with self.assertRaises(ValueError):
                    self.rows()

    def test_pdf_on_break_fails(self):
        self.data['lectures'] = [{'iso_date': '2026-01-12', 'title': 'Holiday', 'break': True}]
        self.pdf('01-12-2026.pdf')
        with self.assertRaisesRegex(ValueError, 'PDF on no-class date 2026-01-12'):
            self.rows()

    def test_url_and_markdown_special_characters(self):
        self.data['notes_directory'] = 'lecture notes #1'
        self.data['branch'] = 'term/spring'
        self.data['lectures'] = [{'iso_date': '2026-01-12', 'title': 'A | B\nC',
                                 'reading': 'Already \\| escaped',
                                 'recording_url': 'https://example.test/a(b)?x=1&y=2'}]
        self.pdf('2026-01-12--Cones & fans (I) #é.pdf')
        resolved = resolve_course(self.data, self.root)
        path = 'lecture%20notes%20%231/2026-01-12--Cones%20%26%20fans%20%28I%29%20%23%C3%A9.pdf'
        self.assertEqual(resolved['lectures'][0]['notes_url'],
                         'https://raw.githubusercontent.com/example/course/term%2Fspring/' + path)
        table = render_readme_table(resolved)
        self.assertIn('[Notes](' + path + ')', table)
        self.assertIn('A \\| B<br>C', table)
        self.assertIn('Already \\| escaped', table)
        self.assertIn('[Recording](https://example.test/a%28b%29?x=1&y=2)', table)

    def test_readme_preserves_surrounding_content_and_line_endings(self):
        source = self.readme.replace('\n', '\r\n')
        updated = update_readme(source, '| a |\n| b |')
        self.assertEqual(updated.split(BEGIN)[0], source.split(BEGIN)[0])
        self.assertEqual(updated.split(END)[1], source.split(END)[1])
        self.assertIn(BEGIN + '\r\n| a |\r\n| b |\r\n' + END, updated)

    def test_bad_markers_fail_before_writing(self):
        self.save()
        for source in ('No markers', BEGIN + '\n' + END + '\n' + END,
                       END + '\n' + BEGIN, 'Inline ' + BEGIN + '\n' + END):
            with self.subTest(source=source):
                (self.root / 'README.md').write_text(source)
                with self.assertRaisesRegex(ValueError, 'marker'):
                    build(self.root)
                self.assertEqual((self.root / 'README.md').read_text(), source)
                self.assertFalse((self.root / '_site').exists())

    def test_renderer_failure_leaves_readme_untouched(self):
        self.save()
        (self.root / 'tools' / 'render_course.py').write_text(
            "def render(data):\n    raise ValueError('Invalid template')\n")
        with self.assertRaisesRegex(ValueError, 'Invalid template'):
            build(self.root)
        self.assertEqual((self.root / 'README.md').read_text(), self.readme)
        self.assertFalse((self.root / '_site').exists())

    def test_idempotent_outputs_and_current_repository_source(self):
        self.data['shortcuts'] = [{'label': 'Typed notes', 'url': 'https://github.com/example/private'},
                                  {'label': 'Course repository', 'url': 'https://github.com/old/course'}]
        self.pdf('01-12-2026.pdf')
        before = copy.deepcopy(self.data)
        self.save()
        first = build(self.root)
        snapshot = {path.relative_to(self.root).as_posix(): path.read_bytes()
                    for path in self.root.rglob('*') if path.is_file()}
        second = build(self.root)
        self.assertTrue(first['changed_files'])
        self.assertEqual(second['changed_files'], [])
        self.assertEqual(self.data, before)
        self.assertEqual({path.relative_to(self.root).as_posix(): path.read_bytes()
                          for path in self.root.rglob('*') if path.is_file()}, snapshot)
        self.assertTrue((self.root / '_site' / '.nojekyll').exists())
        self.assertEqual((self.root / '_site' / 'assets' / 'course.css').read_bytes(),
                         (self.root / 'course_site' / 'assets' / 'course.css').read_bytes())
        self.assertEqual(resolve_course(self.data, self.root)['shortcuts'][0]['url'],
                         'https://github.com/example/course')


if __name__ == '__main__':
    unittest.main()
