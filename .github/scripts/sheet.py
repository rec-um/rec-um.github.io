"""Turns changes in the Google Sheet into one request that an owner can approve.

It never changes the website. It writes the request to RESULT_FILE, and GitHub posts it as
an issue. When an owner adds the "publish" label, apply_form.py makes exactly the changes
written in that issue, even if the sheet has changed since.

.github/sheet.toml says which sheet to read. .github/sheet-seen.json remembers what was last
published from the sheet. Only cells that have changed since then are suggested, so an old
row never undoes a change made with a form.
Uses only Python's standard library.
"""
import csv
import hashlib
import io
import json
import os
import sys
import time
import tomllib
import urllib.request
from pathlib import Path

SEEN = ".github/sheet-seen.json"
MAX_LENGTH = 50_000  # GitHub allows about 65,000 characters in an issue.

# Each tab, with the columns that say which entry a row is about. They match the form questions.
# Words comes last, so that a new committee is added before the committee year changes.
TABS = {
    "Events": (["Event name"], ["First day", "Last day", "Description", "Link", "Photo"]),
    "People": (["Person's name", "Committee year"],
               ["Role", "Group", "Place in the list", "Instagram link", "LinkedIn link", "Photo"]),
    "Results": (["Competition"], ["Result", "Year", "Is this ROBOCON?", "Description", "Photo"]),
    "Words": (["Which words?"], ["New words"]),
}
KINDS = {"Events": "Event", "People": "Person", "Results": "Result"}


class SheetError(Exception):
    """The sheet can't be read."""


def yes(cell):
    """Yes, or a ticked checkbox."""
    return (cell or "").strip().casefold() in ("yes", "true")


def key(values):
    return " | ".join(" ".join(value.split()).casefold() for value in values)


def load_seen(root):
    path = root / SEEN
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def remember(root, forms):
    """Records what has just been published, so it isn't suggested again."""
    seen = load_seen(root)
    for form in forms:
        if "What do you want to remove?" in form:
            for tab, kind in KINDS.items():
                if form["What do you want to remove?"] == kind:
                    names = [form["Its exact name"]]
                    if kind == "Person":
                        names.append(form["Committee year (only for a person)"])
                    seen.get(tab, {}).pop(key(names), None)
            continue
        for tab, (names, columns) in TABS.items():
            if names[0] in form:
                row = seen.setdefault(tab, {}).setdefault(key(form[name] for name in names), {})
                row.update({column: form[column] for column in columns if form.get(column)})
    (root / SEEN).write_text(json.dumps(seen, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def download(sheet_id, tab_id):
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={tab_id}"
    for attempt in range(3):  # The connection sometimes drops, so try a few times.
        try:
            with urllib.request.urlopen(url, timeout=30) as reply:
                if "text/csv" not in reply.headers.get("Content-Type", ""):
                    raise SheetError("I can't open the Google Sheet. Set its sharing to: Anyone with the link, Viewer.")
                return reply.read(5_000_000).decode("utf-8")
        except OSError as error:
            problem = error
            time.sleep(5 * (attempt + 1))
    raise SheetError("I can't open the Google Sheet. Check its sharing and the details in .github/sheet.toml.") from problem


def form_text(form):
    return "\n\n".join(f"### {question}\n\n{answer}" for question, answer in form.items())


def suggest(tabs, seen, exists, tidy):
    """Compares the sheet with what was last published. Returns ([(place, form)], [problem])."""
    changes, problems = [], []
    for tab, (names, columns) in TABS.items():
        rows = list(csv.reader(io.StringIO(tabs[tab], newline="")))
        titles = [title.strip() for title in rows[0]] if rows else []
        missing = [title for title in ["Ready", *names, *columns] if title not in titles]
        if missing:
            problems.append(f"{tab}: the column \"{missing[0]}\" is missing. Put its title back in row 1, exactly as it was.")
            continue
        used = set()
        for number, cells in enumerate(rows[1:], 2):
            row = {title: tidy(cell) for title, cell in zip(titles, cells)}
            place = f"{tab}, row {number}"
            if not yes(row.get("Ready")):
                continue
            values = [row.get(name, "") for name in names]
            if not all(values):
                problems.append(f"{place}: \"{names[values.index('')]}\" is empty.")
                continue
            if key(values) in used:
                problems.append(f"{place}: this is in the tab more than once. Keep only one row.")
                continue
            used.add(key(values))
            if any(text.startswith("#") for cell in row.values() for text in cell.split("\n")):
                problems.append(f"{place}: a line can't start with #.")
                continue
            if tab in KINDS and yes(row.get("Remove")):
                if exists(tab, values):
                    form = {"What do you want to remove?": KINDS[tab], "Its exact name": values[0]}
                    if tab == "People":
                        form["Committee year (only for a person)"] = values[1]
                    changes.append((place, form))
                continue
            before = seen.get(tab, {}).get(key(values), {})
            changed = {column: row[column] for column in columns if row.get(column) and row[column] != before.get(column)}
            if changed:
                changes.append((place, {**dict(zip(names, values)), **changed}))
    return changes, problems


def request(changes, problems, trial, check):
    """Writes the request. Rows with a problem are listed at the top and left out."""
    good = []
    for place, form in changes:
        try:
            check(form_text(form))
            worked, message = trial([f for _, f in good] + [form])[-1]
        except ValueError as error:
            worked, message = False, str(error)
        if worked:
            good.append((place, form))
        else:
            problems.append(f"{place}: {message}")
    text, sent = "", 0
    for sent, (place, form) in enumerate(good, 1):
        change = f"## Change {sent}\n\n{place}\n\n{form_text(form)}\n\n"
        if len(text) + len(change) > MAX_LENGTH:
            sent -= 1
            if not sent:
                problems.append(f"{place}: there's too much text. Please shorten it.")
            break
        text += change
    if not text and not problems:
        return None
    intro = []
    if text:
        intro.append(f"**{sent} change{'s' if sent != 1 else ''} from the Google Sheet.** Owners: read everything below, "
                     "including any photo links. Add the **publish** label to put all of it on the website. "
                     "If you don't want these changes, close this and change the sheet.")
        if sent < len(good):
            intro.append("There are more changes in the sheet. They come next, after these are published.")
    if problems:
        shown = [problem.replace("<", "‹").replace("]:", "] :") for problem in problems[:30]]
        intro.append("**These rows need fixing in the sheet, so they aren't included:**\n\n" + "\n".join(f"- {p}" for p in shown))
    body = "\n\n".join(intro)
    version = hashlib.sha256((body + text).encode()).hexdigest()[:12]
    return f"{body}\n\nVersion {version}\n\n{text}".strip() + "\n"


def main():
    import apply_form  # Here because apply_form uses this file too.

    root = apply_form.ROOT
    settings = tomllib.loads((root / ".github/sheet.toml").read_text(encoding="utf-8"))
    result = Path(os.environ["RESULT_FILE"])
    try:
        tabs = {tab: download(settings["id"], settings["tabs"][tab]) for tab in TABS}
    except SheetError as error:
        print(error)
        return 1

    def exists(tab, values):
        wanted = {"Events": ["name"], "People": ["name", "year"], "Results": ["competition"]}[tab]
        return bool(apply_form.find(tab.lower(), **dict(zip(wanted, values)))[0])

    def check(text):
        try:
            apply_form.split(text)
        except apply_form.FormError as error:
            raise ValueError(str(error)) from error

    changes, problems = suggest(tabs, load_seen(root), exists, apply_form.tidy)
    body = request(changes, problems, apply_form.trial, check)
    result.write_text(body or "", encoding="utf-8")
    print(f"{len(changes)} changed rows, {len(problems)} problems")
    return 0


if __name__ == "__main__":
    sys.exit(main())
