# Updating the course website

Upload handwritten notes to `lecture_notes/` on GitHub. The automation updates the lecture table in `README.md` and publishes the course page using the same lecture list.

The course page is published at <https://peterjhaine.github.io/math_614-spring_2026/> after the one-time setup below. The ChatGPT prototype is a separate preview; GitHub updates the page on your own website.

## Uploading notes

1. Open `lecture_notes/` in GitHub.
2. Choose **Add file → Upload files**, select your PDFs, and commit the upload to `main`.
3. The **Update course website** workflow runs in the Actions tab. When it finishes, both the README table and course page reflect the upload.

Your existing filenames work without changes:

```text
lecture_notes/01-21-2026.pdf
```

For future courses you can also use year-first dates, optionally followed by the topic:

```text
lecture_notes/2027-01-19.pdf
lecture_notes/2027-01-21--Toric geometry.pdf
```

If the date is already in the schedule, the PDF is linked to that lecture and its topic, reading, scribe, and recording are preserved. A new date creates a new row automatically. Its topic comes from the filename after `--`, or appears as “Lecture notes” if the filename contains only a date. The automation does not attempt to read handwriting or guess a topic.

To replace notes, upload a new PDF with the same filename. A different filename for the same date should replace the old file in the same commit; two PDFs for one date produce a clear error instead of choosing arbitrarily. Files should be placed directly inside `lecture_notes/`.

## Topics, readings, recordings, and the schedule

`course.json` contains the course information and optional lecture metadata. Editing a topic or adding a recording there updates both the README table and website on the next commit. You do not need to edit this file for ordinary PDF uploads.

Each entry in `lectures` uses its date to identify the lecture:

```json
{
  "iso_date": "2027-01-21",
  "title": "Toric geometry",
  "reading": "[F, Chapter 1]",
  "scribe": "",
  "recording_url": "",
  "break": false
}
```

Dates, weekdays, and lecture numbers are generated in chronological order. A planned lecture can be listed before its notes are uploaded. To list a holiday or cancellation, use `"break": true` and put the explanation in `title`; it receives no lecture number. Uploading a PDF on a listed no-class date requires correcting that schedule entry first.

Deleting a PDF removes its notes link. An authored schedule entry remains; a row created solely from a PDF disappears when that PDF is removed. A filename topic is used only when no authored topic exists for that date.

Edit the README freely outside `<!-- BEGIN LECTURE TABLE -->` and `<!-- END LECTURE TABLE -->`. The automation replaces only the table between those markers. General course text on the website comes from `course.json`; general prose elsewhere in the README remains manually maintained.

## One-time activation

1. In this repository, open **Settings → Pages** and set **Source** to **GitHub Actions**.
2. Merge the automation pull request into `main`.
3. Check **Actions → Update course website**. If you enabled Pages after merging, choose **Run workflow** on `main` once.

The workflow uses GitHub's built-in repository token. No API keys, personal access tokens, paid services, or installed software are needed for uploads through GitHub. It commits only the generated README table and publishes the page directly in the same run; its own commit does not cause a loop. Pull requests are checked without modifying the repository or publishing a page.

If a repository rule blocks automated pushes to `main`, the README update will fail visibly in Actions. Review the rule for this repository before enabling automatic updates; the workflow does not bypass branch protection or force-push. If an upload arrives during a build, the older run stops if its source has become stale, and the newer run rebuilds the current files.

## Reusing the template for another course

Copy these files into the new course repository:

- `.github/workflows/course.yml`
- `course.json`
- `course_site/`
- `tools/build_course.py` and `tools/render_course.py`
- `tests/test_build_course.py`
- `AUTOMATION.md`

Create a `lecture_notes/` folder and a README containing the two table markers. Update `course.json`: title, term, course number, description, logistics, topics, assignment information, references, resource links, and the `repository` value (`owner/repository-name`). Clear old lecture entries or replace them with the new schedule. Keep `branch` set to `main`, or update both it and the workflow's branch references if the repository uses another branch name. Update the course website link in the README and this document for the new repository.

Enable Pages as above. The new page will use the same design, with its own course content, at `https://OWNER.github.io/REPOSITORY/`.

## Local checks (optional)

The builder uses only Python's standard library:

```sh
python3 -m unittest discover -s tests -v
python3 tools/build_course.py
python3 -m http.server 8000 --directory _site
```

The build writes `_site/index.html` and updates the README's generated table. `_site/` is a build output and should be ignored by Git. The deployed page needs no Python or server-side application; JavaScript adds lecture search and print behavior.

The initial course content and design were migrated from the reviewed Math 614 prototype, retaining all 30 lectures, five no-class dates, recordings, readings, scribes, and references. The HTML renderer supports the Markdown and mathematical notation used in this course; unfamiliar LaTeX may require extending `math_inline()` in `tools/render_course.py` or using Unicode notation.
