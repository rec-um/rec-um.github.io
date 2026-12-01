"""Makes the website match the Google Sheet, using a request that an owner approved.

    apply_sheet.py    makes the changes written in the request

The request is a GitHub issue written by sheet.py: one block for each change, under a
"## Change 1" heading. Either all of them are made, or none. The text comes from the
ISSUE_BODY environment variable.

Anyone who can edit the sheet can put text in a request, so nothing in it is trusted: file
names are cleaned, links must be https, and photos can only come from this website, GitHub
or Google Drive and must really be photos. Anything an owner couldn't see when approving
the request is refused. Hidden details in photos, such as where they were taken, are removed.
Uses only Python's standard library.
"""
import datetime
import os
import re
import shutil
import sys
import tempfile
import tomllib
import unicodedata
import urllib.request
from pathlib import Path

import cleanphoto
import tomlfile

ROOT = Path(os.environ.get("SITE_ROOT", Path(__file__).resolve().parents[2]))
ASSETS = None  # Set while trying changes on a copy, so photos are still found in the real website.
TRIAL = False  # True while checking: nothing is downloaded or deleted.
MAX_PHOTO = 25 * 1024 * 1024
EMPTY = "_empty_"  # How a request shows an empty cell.
PHOTO_LINK = re.compile(r"https://github\.com/user-attachments/assets/[0-9a-fA-F-]{36}(?![\w-])")
DRIVE_LINK = re.compile(r"https://drive\.google\.com/(?:file/d/|open\?id=|uc\?(?:export=\w+&)?id=)([\w-]{20,100})")
CHANGE = re.compile(r"^## Change [0-9]+$", re.M)

# The tabs that have one row for each thing on the website.
#   names: the columns that say which entry a row is about -> its setting
#   columns: the other columns -> setting
LISTS = {
    "Events": {
        "folder": "events", "kind": "event",
        "names": {"Event name": "name"},
        "columns": {"First day": "date", "Last day": "end_date", "Series": "series", "Description": "description",
                    "Link": "link", "Photo": "photo"},
        "required": ["Description"],
    },
    "People": {
        "folder": "people", "kind": "person",
        "names": {"Person's name": "name", "Committee year": "year"},
        "columns": {"Role": "role", "Group": "group", "Place in the list": "order",
                    "Instagram link": "instagram", "LinkedIn link": "linkedin", "Photo": "photo"},
        "required": ["Role", "Group", "Place in the list"],
    },
    "Results": {
        "folder": "results", "kind": "result",
        "names": {"Competition": "competition"},
        "columns": {"Result": "result", "Year": "year", "Is this ROBOCON?": "robocon",
                    "Description": "description", "Photo": "photo"},
        "required": ["Result", "Year", "Is this ROBOCON?", "Photo"],
    },
}

# The rows of the Words tab: what it says -> (file, setting).
WORDS = {
    "Home: line under the title": ("content/_index.md", "tagline"),
    "Home: introduction heading": ("content/_index.md", "intro_heading"),
    "Home: introduction": ("content/_index.md", "intro_text"),
    "Home: Robocon": ("content/_index.md", "robocon_text"),
    "Home: Our Team": ("content/_index.md", "team_text"),
    "Home: contact heading": ("content/_index.md", "contact_heading"),
    "Home: contact text": ("content/_index.md", "contact_text"),
    "About: line under the title": ("content/about.md", "subheading"),
    "About: who we are": ("content/about.md", "who_text"),
    "About: mission (one point per line)": ("content/about.md", "mission_text"),
    "About: vision": ("content/about.md", "vision_text"),
    "About: founder": ("content/about.md", "founder_text"),
    "About: Workshops": ("content/about.md", "workshops_text"),
    "About: Industrial Visits": ("content/about.md", "visits_text"),
    "About: Robocon": ("content/about.md", "robocon_text"),
    "About: Mobility Programme": ("content/about.md", "mobility_text"),
    "About: REC Team": ("content/about.md", "team_text"),
    "Team: line under the title": ("content/organization.md", "subheading"),
    "Activities: line under the title": ("content/activities.md", "subheading"),
    "Activities: message when nothing is coming up": ("content/activities.md", "no_upcoming_text"),
    "Robocon: line under the title": ("content/robocon.md", "subheading"),
    "Robocon: introduction": ("content/robocon.md", "about_text"),
    "Robocon: how to join (one step per line, like this: Name: What happens)": ("content/robocon.md", "steps_text"),
    "Robocon: Mechanical": ("content/robocon.md", "mechanical_text"),
    "Robocon: Electronics": ("content/robocon.md", "electronics_text"),
    "Robocon: Programming": ("content/robocon.md", "programming_text"),
    "Whole site: committee year (like 2026/2027)": ("data/site.toml", "committee_year"),
    "Whole site: email": ("data/site.toml", "email"),
    "Whole site: Discord link": ("data/site.toml", "discord"),
    "Whole site: Instagram link": ("data/site.toml", "instagram"),
    "Whole site: Facebook link": ("data/site.toml", "facebook"),
    "Whole site: LinkedIn link": ("data/site.toml", "linkedin"),
}

# The rows of the Page photos tab: what it says -> (file, setting).
PAGE_PHOTOS = {
    "Home: introduction": ("content/_index.md", "intro_photo"),
    "Home: Robocon": ("content/_index.md", "robocon_photo"),
    "About: top of the page": ("content/about.md", "banner_photo"),
    "About: founder": ("content/about.md", "founder_photo"),
    "About: Workshops": ("content/about.md", "workshops_photo"),
    "About: Industrial Visits": ("content/about.md", "visits_photo"),
    "About: Robocon": ("content/about.md", "robocon_photo"),
    "About: Mobility Programme": ("content/about.md", "mobility_photo"),
    "About: REC Team": ("content/about.md", "team_photo"),
    "Activities: top of the page": ("content/activities.md", "banner_photo"),
    "Robocon: top of the page": ("content/robocon.md", "banner_photo"),
    "Robocon: Mechanical": ("content/robocon.md", "mechanical_photo"),
    "Robocon: Electronics": ("content/robocon.md", "electronics_photo"),
    "Robocon: Programming": ("content/robocon.md", "programming_photo"),
}

# Tabs with a fixed set of rows: tab -> (column that names the row, column with the value, rows).
SETTINGS = {
    "Words": ("Which words?", "Words", WORDS),
    "Page photos": ("Which photo?", "Photo", PAGE_PHOTOS),
}


class SheetProblem(Exception):
    """A problem that whoever edits the sheet can fix."""


# ---------- Reading text ----------

def tidy(text):
    """Removes invisible control characters, including ones that change the direction of text."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    hidden = "‪‫‬‭‮⁦⁧⁨⁩"
    return "".join(c for c in text if c in "\n\t" or (unicodedata.category(c) != "Cc" and c not in hidden)).strip()


def refuse_hidden_text(body):
    """GitHub doesn't show HTML and some other code, so an owner couldn't check it."""
    if re.search(r"<[a-zA-Z/!?]", body):
        raise SheetProblem('Please remove any code that starts with "<". Owners need to see everything before it\'s published.')
    if re.search(r"\]:", body):
        raise SheetProblem('Please remove "]:". GitHub can hide text after it, and owners need to see everything.')


def parse(block):
    """Returns {column: value} for one change. Columns are the "###" headings."""
    answers = {}
    parts = re.split(r"^### (.+)$", block, flags=re.M)
    for question, answer in zip(parts[1::2], parts[2::2]):
        question, answer = question.strip(), answer.strip()
        if question in answers:
            raise SheetProblem(f'"{question}" is there more than once.')
        answers[question] = "" if answer == EMPTY else answer
    return answers


def split(body):
    """Returns the changes in a request."""
    body = tidy(body)
    refuse_hidden_text(body)
    parts = CHANGE.split(body)
    if len(parts) == 1 or re.search(r"^### ", parts[0], re.M):
        raise SheetProblem("This isn't a request from the Google Sheet.")
    return [parse(part) for part in parts[1:]]


def line(text):
    return " ".join(str(text).split())


def date(text, column):
    text = line(text)
    if not text:
        return None
    for style in ("%d %B %Y", "%d %b %Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.datetime.strptime(text, style).date()
        except ValueError:
            pass
    if re.fullmatch(r"20[0-9]{2}", text):
        return text  # Only the year is known.
    raise SheetProblem(f'"{column}" says "{text}", which isn\'t a date I understand. Write it like this: 5 June 2027')


def number(text, column, low, high):
    text = line(text)
    if not re.fullmatch(r"[0-9]{1,4}", text) or not low <= int(text) <= high:
        raise SheetProblem(f'"{column}" needs to be a number from {low} to {high}.')
    return int(text)


def committee_year(text):
    match = re.fullmatch(r"(20\d\d)/(20\d\d)", line(text))
    if not match or int(match[2]) != int(match[1]) + 1:
        raise SheetProblem("The committee year needs to look like this: 2026/2027")
    return match[0]


def link(text, column):
    text = line(text)
    if text and not re.fullmatch(r"https://[^\s\"'<>]+\.[^\s\"'<>]+", text):
        raise SheetProblem(f'"{column}" needs to be a full link that starts with https://')
    return text


def choice(text, column, choices):
    for option in choices:
        if line(text).casefold() == option.casefold():
            return option
    raise SheetProblem(f'"{column}" needs to be {" or ".join(choices)}.')


def value(column, key, text):
    """Turns a cell into what the website's files keep."""
    if not text:
        return None
    if key in ("date", "end_date"):
        return date(text, column)
    if key == "order":
        return number(text, column, 1, 99)
    if key == "year":  # Results only: a person's committee year is one of its names.
        return number(text, column, 2019, 2100)
    if key == "robocon":
        return choice(text, column, ("Yes", "No")) == "Yes"
    if key == "group":
        return choice(text, column, ("Committee", "Robocon"))
    if key in ("link", "instagram", "linkedin"):
        return link(text, column)
    if key == "description":
        return tidy(text)
    return line(text)


def slug(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:60].strip("-")
    if not text:
        raise SheetProblem("The name needs at least one letter (A to Z) or number.")
    return text


# ---------- Photos ----------

def photo_address():
    """Where this website's photos can be seen. The sheet shows each photo with this address."""
    return tomllib.loads((Path(__file__).resolve().parents[1] / "sheet.toml").read_text(encoding="utf-8"))["files"]


def assets():
    return ASSETS or ROOT / "assets"


def read_photo(cell, old, old_source):
    """Returns (photo on the website, where it came from, address to download or None).

    The cell holds the address of a photo already on the website, or a link to a new one."""
    cell = line(cell)
    if not cell:
        return None, None, None
    path = cell.removeprefix(photo_address())
    if path.startswith("photos/"):
        file = (assets() / path).resolve()
        if not file.is_relative_to((assets() / "photos").resolve()) or not file.is_file():
            raise SheetProblem("The photo address in this row isn't on the website. Paste a Google Drive link to the photo instead.")
        return path, old_source if path == old else None, None
    drive, github = set(DRIVE_LINK.findall(cell)), set(PHOTO_LINK.findall(cell))
    if len(drive) + len(github) != 1:
        raise SheetProblem("The Photo cell needs one Google Drive link to a photo.")
    if drive:
        file = drive.pop()
        # Drive makes a JPG or PNG copy of most photos, including HEIC ones from iPhones.
        source, url = f"drive:{file}", f"https://drive.google.com/thumbnail?id={file}&sz=w2400"
    else:
        source = url = github.pop()
    if old and source == old_source:
        return old, source, None  # Already on the website.
    return None, source, url


def photo_type(data):
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    raise SheetProblem("The photo needs to be a JPG, PNG or WebP file. iPhone photos are often HEIC: take a screenshot "
                       "and use that instead. If it's in Google Drive, set its sharing to \"Anyone with the link\".")


def download(url):
    try:
        with urllib.request.urlopen(url, timeout=60) as reply:
            data = reply.read(MAX_PHOTO + 1)
    except OSError as error:
        raise SheetProblem("I couldn't download the photo. Set its sharing in Google Drive to \"Anyone with the link\".") from error
    if len(data) > MAX_PHOTO:
        raise SheetProblem("The photo is too big. It needs to be smaller than 25 MB.")
    return data


def store(url, folder, name):
    """Downloads a photo, removes its hidden details and saves it. Returns its place in assets."""
    data = download(url)
    kind = photo_type(data)
    try:
        data = cleanphoto.clean(data, kind)
    except ValueError as error:
        raise SheetProblem("The photo looks damaged. Take a screenshot of it and upload that instead.") from error
    # A new file name each time, so browsers never keep showing the old photo.
    count = 1
    while list((ROOT / "assets/photos" / folder).glob(f"{name}-{count}.*")):
        count += 1
    photo = f"photos/{folder}/{name}-{count}.{kind}"
    target = ROOT / "assets" / photo
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return photo


def delete_unused_photo(photo):
    """Deletes a photo, unless another part of the website still uses it."""
    if not photo or TRIAL:
        return
    path = (ROOT / "assets" / photo).resolve()
    if not path.is_relative_to((ROOT / "assets/photos").resolve()):
        return
    files = [*(ROOT / "data").rglob("*.toml"), *(ROOT / "content").rglob("*.md")]
    if not any(f'"{photo}"' in file.read_text(encoding="utf-8") for file in files):
        path.unlink(missing_ok=True)


# ---------- The website's files ----------

def entries(folder):
    return [(path, tomlfile.read(path)) for path in sorted((ROOT / "data" / folder).glob("*.toml"))]


def key(values):
    return " | ".join(line(v).casefold() for v in values)


def find(tab, values):
    rules = LISTS[tab]
    for path, entry in entries(rules["folder"]):
        if key(entry.get(k, "") for k in rules["names"].values()) == key(values):
            return path, entry
    return None, {}


def same(a, b):
    def plain(x):
        if isinstance(x, str):
            return tidy(x) or None
        return x
    return type(plain(a)) is type(plain(b)) and plain(a) == plain(b)


def desired(tab, row):
    """Works out what a row means.

    Returns (file or None, entry now, entry wanted, photo address to download or None,
    columns that differ)."""
    rules = LISTS[tab]
    names = []
    for column, setting in rules["names"].items():
        text = line(row.get(column, ""))
        if not text:
            raise SheetProblem(f'"{column}" is empty.')
        names.append(committee_year(text) if setting == "year" else text)
    for column in rules["required"]:
        if not row.get(column):
            raise SheetProblem(f'"{column}" is empty.')
    path, old = find(tab, names)
    new = {**old, **dict(zip(rules["names"].values(), names))}
    url = None
    changed = [column for column, setting in rules["names"].items() if old and not same(old.get(setting), new[setting])]
    for column, setting in rules["columns"].items():
        if setting == "photo":
            photo, source, url = read_photo(row.get(column, ""), old.get("photo"), old.get("photo_from"))
            new["photo"], new["photo_from"] = photo, source
            if url or photo != old.get("photo"):
                changed.append(column)
        else:
            new[setting] = value(column, setting, row.get(column, ""))
            if not same(new[setting], old.get(setting)):
                changed.append(column)
    first, last = new.get("date"), new.get("end_date")
    if last and (isinstance(last, str) or isinstance(first, str)):
        raise SheetProblem("If you only know the year, leave the last day empty.")
    if last and (not first or last < first):
        raise SheetProblem("The last day can't be before the first day. Please check both dates.")
    return path, old, new, url, changed


def free_file(folder, name):
    path, count = ROOT / "data" / folder / f"{name}.toml", 1
    while path.exists():
        count += 1
        path = path.with_name(f"{name}-{count}.toml")
    return path


def save_row(tab, row):
    rules = LISTS[tab]
    path, old, new, url, _ = desired(tab, row)
    names = [new[k] for k in rules["names"].values()]
    if not path:
        if tab == "Events":
            start = new.get("date")
            name = f"{str(start)[:7]}-{slug(names[0])}" if start else slug(names[0])
        elif tab == "People":
            name = f"{names[1].replace('/', '-')}-{slug(names[0])}"
        else:
            name = slug(names[0])
        path = free_file(rules["folder"], name)
    if url and not TRIAL:
        new["photo"] = store(url, rules["folder"], path.stem)
    tomlfile.write(path, {k: v for k, v in new.items() if v not in (None, "")})
    if old.get("photo") != new.get("photo"):
        delete_unused_photo(old.get("photo"))
    return f"{'Update' if old else 'Add'} {rules['kind']}: {', '.join(names)}"


def remove_row(tab, row):
    rules = LISTS[tab]
    names = [line(row.get(column, "")) for column in rules["names"]]
    path, old = find(tab, names)
    if not path:
        raise SheetProblem(f'I can\'t find "{names[0]}" on the website.')
    path.unlink()
    if row.get("Keep the photo") != "Yes":  # A hidden row may be shown again.
        delete_unused_photo(old.get("photo"))
    return f"Remove {rules['kind']}: {', '.join(names)}"


def setting(tab, row):
    """Works out what a row of Words or Page photos means.

    Returns (file, setting, fields now, new value, photo address to download or None, differs)."""
    name_column, column, choices = SETTINGS[tab]
    name = row.get(name_column, "")
    if name not in choices:
        raise SheetProblem(f'"{name_column}" needs to be one of the choices in the list.')
    file, field = choices[name]
    fields = tomlfile.read(ROOT / file)
    text = row.get(column, "")
    if not text:
        if fields.get(field):
            raise SheetProblem(f'"{column}" is empty. This one can\'t be empty.')
        return file, field, fields, "", None, False
    if tab == "Page photos":
        photo, source, url = read_photo(text, fields.get(field), fields.get(f"{field}_from"))
        return file, field, fields, (photo, source), url, bool(url) or photo != fields.get(field)
    if field == "committee_year":
        text = committee_year(text)
    elif field in ("discord", "instagram", "facebook", "linkedin"):
        text = link(text, column)
    elif field == "email":
        text = line(text)
        if not re.fullmatch(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", text):
            raise SheetProblem("That doesn't look like an email address.")
    else:
        text = tidy(text)
    return file, field, fields, text, None, not same(text, fields.get(field))


def save_setting(tab, row):
    file, field, fields, new, url, differs = setting(tab, row)
    name = row[SETTINGS[tab][0]]
    if not differs:
        return f"Nothing to change: {name}"
    if tab == "Page photos":
        old, (photo, source) = fields.get(field), new
        if url:
            photo = old if TRIAL else store(url, "pages", slug(name))
        fields[field] = photo
        fields.pop(f"{field}_from", None)
        if source:
            fields[f"{field}_from"] = source
        tomlfile.write(ROOT / file, fields)
        delete_unused_photo(old if old != photo else None)
        return f"Change photo: {name}"
    if field == "committee_year" and not any(e.get("year") == new for _, e in entries("people")):
        raise SheetProblem(f"Nobody is listed for {new} yet. Add the new committee in People first.")
    fields[field] = new
    tomlfile.write(ROOT / file, fields)
    return f"Change words: {name}"


def make(change):
    tab = change.get("Tab")
    if tab in LISTS:
        return (remove_row if change.get("Remove") == "Yes" else save_row)(tab, change)
    if tab in SETTINGS:
        return save_setting(tab, change)
    raise SheetProblem("This isn't a request from the Google Sheet.")


def trial(changes):
    """Tries the changes, in order, on a copy of the website. Returns [(worked, message)]."""
    global ROOT, ASSETS, TRIAL
    real, results = ROOT, []
    with tempfile.TemporaryDirectory() as copy:
        for folder in ("data", "content"):
            shutil.copytree(real / folder, Path(copy) / folder)
        ROOT, ASSETS, TRIAL = Path(copy), real / "assets", True
        try:
            for change in changes:
                try:
                    results.append((True, make(change)))
                except SheetProblem as error:
                    results.append((False, str(error)))
        finally:
            ROOT, ASSETS, TRIAL = real, None, False
    return results


def apply(body):
    changes = split(body)
    results = trial(changes)
    for count, (worked, message) in enumerate(results, 1):
        if not worked:
            raise SheetProblem(f"Change {count}: {message}")
    for change in changes:
        make(change)
    return results[0][1] if len(changes) == 1 else f"Update {len(changes)} things from the Google Sheet"


def main():
    try:
        ok, message = True, apply(os.environ.get("ISSUE_BODY", ""))
    except SheetProblem as error:
        ok, message = False, str(error)
    Path(os.environ["RESULT_FILE"]).write_text(message, encoding="utf-8")
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
