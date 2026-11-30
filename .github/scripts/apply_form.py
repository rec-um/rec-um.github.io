"""Turns a filled-in website form (a GitHub issue) into a change to the website's files.

    apply_form.py --check    only checks the form
    apply_form.py            makes the change

A request from the Google Sheet (see sheet.py) is several forms in one issue, each under
a "## Change 1" heading. Either all of them are made, or none.

The form's text comes from the ISSUE_BODY environment variable. Anyone can submit a form,
so nothing in it is trusted: file names are cleaned, links must be https, and photos can
only come from GitHub or Google Drive and must really be photos. Anything an owner couldn't
see when approving the form is refused. Hidden details in photos, such as where
they were taken, are removed.
Uses only Python's standard library.
"""
import datetime
import os
import re
import shutil
import sys
import tempfile
import unicodedata
import urllib.request
from pathlib import Path

import cleanphoto
import sheet
import tomlfile

ROOT = Path(os.environ.get("SITE_ROOT", Path(__file__).resolve().parents[2]))
SKIP_PHOTOS = False  # Only True while checking.
MAX_PHOTO = 25 * 1024 * 1024
# GitHub picks the first choice in a list by itself, so every list starts with "Please choose".
EMPTY = ("_No response_", "None", "Please choose")
PHOTO_LINK = re.compile(r"https://github\.com/user-attachments/assets/[0-9a-fA-F-]{36}(?![\w-])")
DRIVE_LINK = re.compile(r"https://drive\.google\.com/(?:file/d/|open\?id=|uc\?(?:export=\w+&)?id=)([\w-]{20,100})")
# The code GitHub adds when someone uploads a photo. It has to be on one line.
PHOTO_TAG = re.compile(r'<img(?: (?:width|height|alt|src)="[^"<>\n]*")+ ?/?>')
CHANGE = re.compile(r"^## Change [0-9]+$", re.M)

# The choices in the "Change words" form: what it says -> (file, setting).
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


class FormError(Exception):
    """A problem the person filling in the form can fix."""


# ---------- Reading the form ----------

def tidy(text):
    """Removes invisible control characters, including ones that change the direction of text."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    hidden = "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
    return "".join(c for c in text if c in "\n\t" or (unicodedata.category(c) != "Cc" and c not in hidden)).strip()


def refuse_hidden_text(body):
    """GitHub doesn't show HTML comments and some other code, so an owner can't check them."""
    if re.search(r"<[a-zA-Z/!?]", PHOTO_TAG.sub("", body)):
        raise FormError('Please remove any code that starts with "<". Owners need to see everything before it\'s published.')
    if re.search(r"\]:", body):
        raise FormError('Please remove "]:". GitHub can hide text after it, and owners need to see everything.')


def parse(body):
    """Returns {question: answer}. Questions are the "###" headings GitHub adds."""
    answers = {}
    parts = re.split(r"^### (.+)$", tidy(body), flags=re.M)
    for question, answer in zip(parts[1::2], parts[2::2]):
        question, answer = question.strip(), answer.strip()
        if question in answers:
            raise FormError(f'"{question}" is there more than once. Please keep only one.')
        if question != "Photo" and PHOTO_TAG.search(answer):
            raise FormError("Photos can only go in the Photo box.")
        answers[question] = "" if answer in EMPTY else answer
    return answers


def split(body):
    """Returns the forms in an issue: one, or several if it came from the Google Sheet."""
    body = tidy(body)
    refuse_hidden_text(body)
    parts = CHANGE.split(body)
    if len(parts) == 1:
        return [parse(body)]
    if re.search(r"^### ", parts[0], re.M):
        raise FormError("This has a form above the first change. Please start again.")
    return [parse(part) for part in parts[1:]]


def need(form, question):
    if not form.get(question):
        raise FormError(f'"{question}" is empty. Please answer it.')
    return form[question]


def line(text):
    return " ".join(text.split())


def date(text, question):
    text = line(text)
    if not text:
        return None
    for style in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%d/%m/%Y"):
        try:
            return datetime.datetime.strptime(text, style).date()
        except ValueError:
            pass
    if re.fullmatch(r"20[0-9]{2}", text):
        return text  # Only the year is known.
    raise FormError(f'"{question}" says "{text}", which isn\'t a date I understand. Write it like this: 5 June 2027')


def number(text, question, low, high):
    text = line(text)
    if not re.fullmatch(r"[0-9]{1,4}", text) or not low <= int(text) <= high:
        raise FormError(f'"{question}" needs to be a number from {low} to {high}.')
    return int(text)


def committee_year(text):
    match = re.fullmatch(r"(20\d\d)/(20\d\d)", line(text))
    if not match or int(match[2]) != int(match[1]) + 1:
        raise FormError("The committee year needs to look like this: 2026/2027")
    return match[0]


def link(text, question):
    text = line(text)
    if text and not re.fullmatch(r"https://[^\s\"'<>]+\.[^\s\"'<>]+", text):
        raise FormError(f'"{question}" needs to be a full link that starts with https://')
    return text


def slug(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:60].strip("-")
    if not text:
        raise FormError("The name needs at least one letter (A to Z) or number.")
    return text


# ---------- Photos ----------

def photo_type(data):
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    raise FormError("The photo needs to be a JPG, PNG or WebP file. iPhone photos are often HEIC: take a screenshot "
                    "and use that instead. If it's in Google Drive, set its sharing to \"Anyone with the link\".")


def download(url):
    try:
        with urllib.request.urlopen(url, timeout=60) as reply:
            data = reply.read(MAX_PHOTO + 1)
    except OSError as error:
        raise FormError("I couldn't download the photo. If it's in Google Drive, set its sharing to \"Anyone with the link\". Otherwise, upload it again.") from error
    if len(data) > MAX_PHOTO:
        raise FormError("The photo is too big. It needs to be smaller than 25 MB.")
    return data


def photo_link(form):
    answer = form.get("Photo", "")
    links = set(PHOTO_LINK.findall(answer))
    # Drive makes a JPG or PNG copy of most photos, including HEIC ones from iPhones.
    links |= {f"https://drive.google.com/thumbnail?id={file}&sz=w2400" for file in DRIVE_LINK.findall(answer)}
    if answer and not links:
        raise FormError("I can't find a photo in the Photo box. Use one uploaded photo or one Google Drive link to a photo.")
    if len(links) > 1:
        raise FormError("Please add only one photo.")
    return links.pop() if links else None


# ---------- Making the change ----------

def entries(folder):
    return [(path, tomlfile.read(path)) for path in sorted((ROOT / "data" / folder).glob("*.toml"))]


def find(folder, **wanted):
    def same(a, b):
        return line(str(a)).casefold() == line(str(b)).casefold()
    for path, entry in entries(folder):
        if all(same(entry.get(key, ""), value) for key, value in wanted.items()):
            return path, entry
    return None, {}


def delete_unused_photo(photo):
    """Deletes a photo, unless another part of the website still uses it."""
    if not photo:
        return
    path = (ROOT / "assets" / photo).resolve()
    if not path.is_relative_to((ROOT / "assets/photos").resolve()):
        return
    files = [*(ROOT / "data").rglob("*.toml"), *(ROOT / "content").rglob("*.md")]
    if not any(f'"{photo}"' in file.read_text(encoding="utf-8") for file in files):
        path.unlink(missing_ok=True)


def save(folder, name, wanted, fields, form):
    """Adds an entry, or updates the one that matches. Empty boxes keep what's already there."""
    path, old = find(folder, **wanted)
    new = {**old, **{key: value for key, value in fields.items() if value not in (None, "")}}
    if new.get("end_date") and (isinstance(new["end_date"], str) or isinstance(new.get("date"), str)):
        raise FormError("If you only know the year, leave the last day empty.")
    if new.get("end_date") and (not new.get("date") or new["end_date"] < new["date"]):
        raise FormError("The last day can't be before the first day. Please check both dates.")
    url = photo_link(form)
    path = path or ROOT / "data" / folder / f"{name}.toml"
    if url and not SKIP_PHOTOS:
        data = download(url)
        kind = photo_type(data)
        try:
            data = cleanphoto.clean(data, kind)
        except ValueError as error:
            raise FormError("The photo looks damaged. Take a screenshot of it and upload that instead.") from error
        # A new file name each time, so browsers never keep showing the old photo.
        number = 1
        while list((ROOT / "assets/photos" / folder).glob(f"{name}-{number}.*")):
            number += 1
        new["photo"] = f"photos/{folder}/{name}-{number}.{kind}"
        target = ROOT / "assets" / new["photo"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    tomlfile.write(path, new)
    if url and not SKIP_PHOTOS:
        delete_unused_photo(old.get("photo"))
    return "Update" if old else "Add"


def save_event(form):
    name = line(need(form, "Event name"))
    start = date(form.get("First day", ""), "First day")
    _, old = find("events", name=name)
    if not old:
        need(form, "Description")
    when = start or old.get("date")
    fields = {
        "name": name, "date": start, "end_date": date(form.get("Last day", ""), "Last day"),
        "description": form.get("Description"), "link": link(form.get("Link", ""), "Link"),
    }
    file = f"{str(when)[:7]}-{slug(name)}" if when else slug(name)
    return f"{save('events', file, {'name': name}, fields, form)} event: {name}"


def save_person(form):
    name = line(need(form, "Person's name"))
    year = committee_year(need(form, "Committee year"))
    if not find("people", name=name, year=year)[0]:
        for question in ("Role", "Group", "Place in the list"):
            need(form, question)
    group, place = form.get("Group"), form.get("Place in the list")
    if group and group not in ("Committee", "Robocon"):
        raise FormError("The group needs to be Committee or Robocon.")
    fields = {
        "name": name, "role": line(form.get("Role", "")), "year": year, "group": group,
        "order": number(place, "Place in the list", 1, 99) if place else None,
        "instagram": link(form.get("Instagram link", ""), "Instagram link"),
        "linkedin": link(form.get("LinkedIn link", ""), "LinkedIn link"),
    }
    file = f"{year.replace('/', '-')}-{slug(name)}"
    return f"{save('people', file, {'name': name, 'year': year}, fields, form)} person: {name}, {year}"


def save_result(form):
    name = line(need(form, "Competition"))
    if not find("results", competition=name)[0]:
        for question in ("Result", "Year", "Is this ROBOCON?"):
            need(form, question)
    year, robocon = form.get("Year"), form.get("Is this ROBOCON?")
    if robocon and robocon not in ("Yes", "No"):
        raise FormError('"Is this ROBOCON?" needs to be Yes or No.')
    fields = {
        "competition": name, "result": line(form.get("Result", "")),
        "year": number(year, "Year", 2019, 2100) if year else None,
        "robocon": robocon == "Yes" if robocon else None, "description": form.get("Description"),
    }
    return f"{save('results', slug(name), {'competition': name}, fields, form)} result: {name}"


def change_words(form):
    choice = need(form, "Which words?")
    text = need(form, "New words")
    if choice not in WORDS:
        raise FormError("Please choose which words to change from the list.")
    file, key = WORDS[choice]
    if key == "committee_year":
        text = committee_year(text)
        if not find("people", year=text)[0]:
            raise FormError(f"Nobody is listed for {text} yet. Add the new committee first, then change the year.")
    elif key in ("discord", "instagram", "facebook", "linkedin"):
        text = link(text, "New words")
    elif key == "email":
        text = line(text)
        if not re.fullmatch(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", text):
            raise FormError("That doesn't look like an email address.")
    fields = tomlfile.read(ROOT / file)
    fields[key] = text
    tomlfile.write(ROOT / file, fields)
    return f"Change words: {choice}"


def remove(form):
    kind = need(form, "What do you want to remove?")
    name = line(need(form, "Its exact name"))
    if kind == "Event":
        folder, wanted = "events", {"name": name}
    elif kind == "Result":
        folder, wanted = "results", {"competition": name}
    elif kind == "Person":
        year = committee_year(need(form, "Committee year (only for a person)"))
        folder, wanted = "people", {"name": name, "year": year}
    else:
        raise FormError("Please choose what you want to remove from the list.")
    path, old = find(folder, **wanted)
    if not path:
        raise FormError(f'I can\'t find "{name}". Copy the name exactly as the website shows it.')
    path.unlink()
    delete_unused_photo(old.get("photo"))
    return f"Remove {kind.lower()}: {name}"


# Each form is recognised by a question only it asks.
FORMS = {
    "Event name": save_event,
    "Person's name": save_person,
    "Competition": save_result,
    "Which words?": change_words,
    "What do you want to remove?": remove,
}


def make(form):
    for question, action in FORMS.items():
        if question in form:
            return action(form)
    raise FormError("This isn't one of the website forms. Please start again from the Issues page with New issue.")


def trial(forms):
    """Tries the forms, in order, on a copy of the website. Returns [(worked, message)]."""
    global ROOT, SKIP_PHOTOS
    real, results = ROOT, []
    with tempfile.TemporaryDirectory() as copy:
        for folder in ("data", "content"):
            shutil.copytree(real / folder, Path(copy) / folder)
        ROOT, SKIP_PHOTOS = Path(copy), True
        try:
            for form in forms:
                try:
                    results.append((True, make(form)))
                except FormError as error:
                    results.append((False, str(error)))
        finally:
            ROOT, SKIP_PHOTOS = real, False
    return results


def apply(body, check=False):
    forms = split(body)
    results = trial(forms)
    for n, (worked, message) in enumerate(results, 1):
        if not worked:
            raise FormError(message if len(forms) == 1 else f"Change {n}: {message}")
    if not check:
        for form in forms:
            make(form)
        if CHANGE.search(tidy(body)):
            sheet.remember(ROOT, forms)
    return results[0][1] if len(forms) == 1 else f"Update {len(forms)} things from the Google Sheet"


def main():
    try:
        ok, message = True, apply(os.environ.get("ISSUE_BODY", ""), "--check" in sys.argv)
    except FormError as error:
        ok, message = False, str(error)
    Path(os.environ["RESULT_FILE"]).write_text(message, encoding="utf-8")
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
