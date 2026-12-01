"""Compares the website with the Google Sheet, which says what the website should show.

    sheet.py                   writes the differences to RESULT_FILE, as a request for an owner
    sheet.py --export FILE     writes the website as sheet rows (JSON), to fill a new sheet

It never changes the website. GitHub posts the request as an issue. When an owner adds the
"publish" label, apply_sheet.py makes exactly the changes written in that issue, even if the
sheet has changed since.

.github/sheet.toml says which sheet to read.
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

import apply_sheet as site

MAX_LENGTH = 50_000  # GitHub allows about 65,000 characters in an issue.
SHOW = "Show"
PREVIEW = "Preview"  # A column with a formula that shows the photo. It isn't read.
# People comes before Words, so that a new committee is added before the committee year changes.
TABS = [*site.LISTS, *site.SETTINGS]


class SheetError(Exception):
    """The sheet can't be read."""


def columns(tab):
    """The column titles of a tab, in the order a new sheet has them."""
    if tab in site.LISTS:
        rules = site.LISTS[tab]
        return [SHOW, *rules["names"], *rules["columns"]]
    return list(site.SETTINGS[tab][:2])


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


def block(change):
    return "\n\n".join(f"### {column}\n\n{text or site.EMPTY}" for column, text in change.items())


def read(tab, text, problems):
    """Returns [(row number, {column: value})] for a tab, or None if a column is missing."""
    rows = list(csv.reader(io.StringIO(text, newline="")))
    titles = [title.strip() for title in rows[0]] if rows else []
    missing = [title for title in columns(tab) if title not in titles]
    if missing:
        problems.append(f"{tab}: the column \"{missing[0]}\" is missing. Put its title back in row 1, exactly as it was.")
        return None
    return [(number, {title: site.tidy(cell) for title, cell in zip(titles, cells) if title in columns(tab)})
            for number, cells in enumerate(rows[1:], 2)]


def unsafe(row):
    return any(part.startswith("#") for cell in row.values() for part in cell.split("\n"))


def compare_list(tab, rows, problems):
    """Returns ([(tab, note, change)] to add or update, [(tab, note, change)] to remove)."""
    rules = site.LISTS[tab]
    saves, removals, listed, shown, before = [], [], set(), 0, len(problems)
    for number, row in rows:
        if not any(row.get(column) for column in [*rules["names"], *rules["columns"]]):
            continue
        place = f"{tab}, row {number}"
        names = [row.get(column, "") for column in rules["names"]]
        if not all(names):
            problems.append(f"{place}: \"{list(rules['names'])[names.index('')]}\" is empty.")
            continue
        if site.key(names) in listed:
            problems.append(f"{place}: this is in the tab more than once. Keep only one row.")
            continue
        listed.add(site.key(names))
        _, old = site.find(tab, names)
        answer = row.get(SHOW, "").casefold()
        if answer in ("no", "false"):
            if old:
                change = {"Tab": tab, "Remove": "Yes", "Keep the photo": "Yes", **dict(zip(rules["names"], names))}
                removals.append((tab, f"**Remove** from the website: {', '.join(names)} (row {number} says No under Show)", change))
            continue
        if answer not in ("yes", "true"):
            if old:
                problems.append(f"{place}: choose Yes or No under Show.")
            continue  # A new row that isn't finished.
        shown += 1
        if unsafe(row):
            problems.append(f"{place}: a line can't start with #.")
            continue
        try:
            _, old, _, _, changed = site.desired(tab, row)
        except site.SheetProblem as error:
            problems.append(f"{place}: {error}")
            continue
        if old and not changed:
            continue
        change = {"Tab": tab, **{column: row.get(column, "") for column in [*rules["names"], *rules["columns"]]}}
        note = f"**Change** (row {number}). Different: {', '.join(changed)}." if old else f"**Add** (row {number})."
        saves.append((tab, note, change))
    on_website = [[str(entry.get(k, "")) for k in rules["names"].values()] for _, entry in site.entries(rules["folder"])]
    for names in on_website:
        if site.key(names) not in listed:
            change = {"Tab": tab, "Remove": "Yes", **dict(zip(rules["names"], names))}
            removals.append((tab, f"**Remove** from the website: {', '.join(names)} (it has no row in {tab})", change))
    if on_website and not shown:
        problems.append(f"{tab}: no row says Yes under Show, so the tab looks empty. Nothing is removed. "
                        "If the sheet lost its rows, use File, then Version history, to get them back.")
    return saves, removals if len(problems) == before else []


def compare_settings(tab, rows, problems):
    name_column, column, choices = site.SETTINGS[tab]
    saves, listed = [], set()
    for number, row in rows:
        name = row.get(name_column, "")
        if not name and not row.get(column):
            continue
        place = f"{tab}, row {number}"
        if name in listed:
            problems.append(f"{place}: this is in the tab more than once. Keep only one row.")
            continue
        listed.add(name)
        if unsafe(row):
            problems.append(f"{place}: a line can't start with #.")
            continue
        try:
            differs = site.setting(tab, row)[-1]
        except site.SheetProblem as error:
            problems.append(f"{place}: {error}")
            continue
        if differs:
            saves.append((tab, f"**Change** (row {number}).", {"Tab": tab, name_column: name, column: row[column]}))
    for name in choices:
        if name not in listed:
            problems.append(f"{tab}: the row \"{name}\" is missing. Add it back.")
    return saves


def compare(tabs):
    """Returns ([(note, change)], [problem]) to make the website match the sheet."""
    saves, removals, problems = [], [], []
    for tab in TABS:
        rows = read(tab, tabs[tab], problems)
        if rows is None:
            continue
        if tab in site.LISTS:
            added, removed = compare_list(tab, rows, problems)
            saves += added
            removals += removed
        else:
            saves += compare_settings(tab, rows, problems)

    # Try everything on a copy. A change that fails doesn't touch the copy. If a row can't be
    # saved, nothing is removed from its tab, because the row may be the new name of
    # something that would be removed.
    failed = set()

    def readable(items):
        for tab, note, change in items:
            try:
                site.split(f"## Change 1\n\n{block(change)}")
            except site.SheetProblem as error:
                failed.add(tab)
                problems.append(f"{note} {error}")
            else:
                yield tab, note, change

    def tried(items, before=()):
        results = site.trial([change for _, _, change in [*before, *items]])[len(before):]
        for (tab, note, change), (worked, message) in zip(items, results):
            if worked:
                yield tab, note, change
            else:
                failed.add(tab)
                problems.append(f"{note} {message}")

    saved = list(tried(list(readable(saves))))
    wanted = [item for item in removals if item[0] not in failed]
    removed = list(tried(list(readable(wanted)), saved))
    return [(note, change) for _, note, change in [*saved, *removed]], problems


def shown(text):
    """Makes a problem safe to show in a request."""
    return text.replace("<", "‹").replace("]:", "] :")


def request(changes, problems):
    """Writes the request, or returns None if the website already matches the sheet."""
    text, sent = "", 0
    for sent, (note, change) in enumerate(changes, 1):
        part = f"## Change {sent}\n\n{note}\n\n{block(change)}\n\n"
        if len(text) + len(part) > MAX_LENGTH:
            sent -= 1
            if not sent:
                problems.append(f"{note} There's too much text. Please shorten it.")
            break
        text += part
    if not text and not problems:
        return None
    intro = []
    if text:
        intro.append(f"**{sent} change{'s' if sent != 1 else ''} to make the website match the Google Sheet.** "
                     "Owners: read everything below, including any photo links. Add the **publish** label to make all "
                     "of these changes. If something is wrong, change the sheet instead.")
        removed = [change for _, change in changes[:sent] if change.get("Remove") == "Yes"]
        if removed:
            names = [", ".join(change[c] for c in site.LISTS[change["Tab"]]["names"]) for change in removed]
            listed = "\n".join(f"- {shown(name)}" for name in names[:40])
            more = f"\n- and {len(names) - 40} more" if len(names) > 40 else ""
            intro.append(f"⚠️ **This removes {len(removed)} thing{'s' if len(removed) != 1 else ''} from the website:**\n\n{listed}{more}")
        if sent < len(changes):
            intro.append("There are more changes in the sheet. They come next, after these are published.")
    if problems:
        listed = "\n".join(f"- {shown(p)}" for p in problems[:30])
        intro.append(f"**These need fixing in the sheet, so they aren't included:**\n\n{listed}")
    body = "\n\n".join(intro)
    version = hashlib.sha256((body + text).encode()).hexdigest()[:12]
    return f"{body}\n\nVersion {version}\n\n{text}".strip() + "\n"


def cell(setting, found):
    if found is None:
        return ""
    if setting in ("date", "end_date") and not isinstance(found, str):
        return f"{found.day} {found:%B %Y}"
    if setting == "robocon":
        return "Yes" if found else "No"
    if setting == "photo":
        return site.photo_address() + found
    return site.tidy(str(found))


def export():
    """Returns {tab: [column titles, row, ...]} for everything on the website."""
    tabs = {}
    for tab, rules in site.LISTS.items():
        settings = {**{c: s for c, s in rules["names"].items()}, **rules["columns"]}
        found = [entry for _, entry in site.entries(rules["folder"])]
        if tab == "Events":  # Newest first.
            found.sort(key=lambda e: (str(e.get("date", "")), e["name"]), reverse=True)
        elif tab == "People":
            found.sort(key=lambda e: (-int(e["year"][:4]), e.get("group", ""), e.get("order", 99), e["name"]))
        else:
            found.sort(key=lambda e: (-e.get("year", 0), e["competition"]))
        tabs[tab] = [columns(tab)] + [["Yes", *(cell(s, e.get(s)) for s in settings.values())] for e in found]
    for tab, (_, _, choices) in site.SETTINGS.items():
        rows = []
        for name, (file, field) in choices.items():
            found = site.tomlfile.read(site.ROOT / file).get(field)
            rows.append([name, cell("photo" if tab == "Page photos" else field, found)])
        tabs[tab] = [columns(tab)] + rows
    return tabs


def main():
    if sys.argv[1:2] == ["--export"]:
        Path(sys.argv[2]).write_text(json.dumps(export(), ensure_ascii=False, indent=1), encoding="utf-8")
        return 0
    settings = tomllib.loads((site.ROOT / ".github/sheet.toml").read_text(encoding="utf-8"))
    result = Path(os.environ["RESULT_FILE"])
    try:
        tabs = {tab: download(settings["id"], settings["tabs"][tab]) for tab in TABS}
    except (SheetError, KeyError) as error:
        print(error)
        return 1
    changes, problems = compare(tabs)
    result.write_text(request(changes, problems) or "", encoding="utf-8")
    print(f"{len(changes)} differences, {len(problems)} problems")
    for problem in problems:
        print(" ", problem)
    return 0


if __name__ == "__main__":
    sys.exit(main())
