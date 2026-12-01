"""Checks that the website can be made to match the Google Sheet. GitHub runs this on every suggested change."""
import csv
import io
import os
import re
import shutil
import struct
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import apply_sheet as site
import cleanphoto
import sheet
import tomlfile

REPO = Path(__file__).resolve().parents[2]
DRIVE = "https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUvWxYz012345/view?usp=sharing"
YEAR = "Whole site: committee year (like 2026/2027)"


def part(marker, body):
    return struct.pack(">BBH", 0xFF, marker, len(body) + 2) + body


# A tiny JPG with an upside-down setting, a pretend location, a comment and a hidden video.
EXIF = b"Exif\0\0II*\0" + struct.pack("<IHHHIHHI", 8, 1, 0x0112, 3, 1, 6, 0, 0) + b"SECRET-GPS"
PICTURE = part(0xDA, b"scan") + b"pixels\xff\x00\xff\xd0more"
JPG = (b"\xff\xd8" + part(0xE0, b"JFIF\0" + bytes(9)) + part(0xE1, EXIF) + part(0xE1, b"http://ns.adobe.com/xap SECRET")
       + part(0xE2, b"ICC_PROFILE\0colours") + part(0xFE, b"SECRET") + PICTURE + b"\xff\xd9SECRET video")


class Sheet(unittest.TestCase):
    """Each test starts with a copy of the website and a sheet that matches it."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        for folder in ("data", "content", "assets/photos", ".github"):
            shutil.copytree(REPO / folder, self.root / folder)
        self.download = mock.Mock(return_value=JPG)
        for patch in (mock.patch.object(site, "ROOT", self.root), mock.patch.object(site, "download", self.download)):
            patch.start()
            self.addCleanup(patch.stop)
        self.sheet = {tab: [dict(zip(rows[0], row)) for row in rows[1:]] for tab, rows in sheet.export().items()}

    def files(self):
        return {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def tabs(self):
        result = {}
        for tab, rows in self.sheet.items():
            out = io.StringIO()
            writer = csv.DictWriter(out, [*sheet.columns(tab), sheet.PREVIEW])
            writer.writeheader()
            writer.writerows(rows)
            result[tab] = out.getvalue()
        return result

    def check(self):
        """Returns the request GitHub would post, or None."""
        before = self.files()
        changes, problems = sheet.compare(self.tabs())
        self.assertEqual(before, self.files(), "checking the sheet must not change anything")
        self.problems = "\n".join(problems)
        return sheet.request(changes, problems)

    def publish(self):
        body = self.check()
        self.assertEqual(self.problems, "")
        site.apply(body)
        self.assertIsNone(self.check(), "after publishing, the website matches the sheet")
        return body

    def row(self, tab, name):
        return next(row for row in self.sheet[tab] if name in (row.get(column) for column in sheet.columns(tab)[:3]))

    def entry(self, tab, *names):
        return site.find(tab, names)[1]

    def add_event(self, name="Robot Night", **extra):
        row = {"Show": "Yes", "Event name": name, "First day": "5 June 2027", "Description": "Fun.", **extra}
        self.sheet["Events"].append(row)
        return row

    def photo_of(self, entry):
        return self.root / "assets" / entry["photo"]

    def test_the_website_as_it_is_matches_its_sheet(self):
        self.assertIsNone(self.check())

    def test_add_change_and_clear(self):
        row = self.add_event(Link="https://example.com/a", Series="Nights")
        self.assertIn("1 change to make", self.publish())
        path = self.root / "data/events/2027-06-robot-night.toml"
        self.assertEqual(tomlfile.read(path)["series"], "Nights")
        row.update({"Description": "One.\n\nTwo, \"three\".", "Link": "", "Series": "", "Last day": "6/6/2027"})
        self.assertIn("Different: Last day, Series, Description, Link.", self.publish())
        saved = tomlfile.read(path)
        self.assertEqual((saved["description"], str(saved["end_date"])), ("One.\n\nTwo, \"three\".", "2027-06-06"))
        self.assertNotIn("link", saved)
        self.assertNotIn("series", saved)

    def test_a_change_made_outside_the_sheet_is_suggested_back(self):
        path, entry = site.find("Events", ["REC RoboSprint 2026"])
        tomlfile.write(path, {**entry, "description": "Changed in the files."})
        self.assertIn("Different: Description.", self.publish())
        self.assertEqual(tomlfile.read(path), entry)

    def test_only_the_year_is_known(self):
        self.add_event(**{"First day": "2019"})
        self.publish()
        self.assertEqual(self.entry("Events", "Robot Night")["date"], "2019")

    def test_deleting_a_row_removes_it_and_its_photo(self):
        photo = self.photo_of(self.entry("Events", "REC RoboSprint 2026"))
        self.sheet["Events"].remove(self.row("Events", "REC RoboSprint 2026"))
        body = self.publish()
        self.assertIn("This removes 1 thing from the website", body)
        self.assertEqual(self.entry("Events", "REC RoboSprint 2026"), {})
        self.assertFalse(photo.exists())

    def test_hiding_a_row_keeps_its_photo_for_later(self):
        photo = self.photo_of(self.entry("Events", "REC RoboSprint 2026"))
        row = self.row("Events", "REC RoboSprint 2026")
        row["Show"] = "No"
        self.publish()
        self.assertEqual(self.entry("Events", "REC RoboSprint 2026"), {})
        self.assertTrue(photo.exists())
        row["Show"] = "Yes"
        self.publish()
        self.assertEqual(self.photo_of(self.entry("Events", "REC RoboSprint 2026")), photo)

    def test_renaming_keeps_the_photo(self):
        photo = self.photo_of(self.entry("Events", "REC RoboSprint 2026"))
        self.row("Events", "REC RoboSprint 2026")["Event name"] = "REC RoboSprint 2026!"
        self.publish()
        self.assertEqual(self.photo_of(self.entry("Events", "REC RoboSprint 2026!")), photo)
        self.assertTrue(photo.exists())

    def test_names_that_make_the_same_file_name(self):
        self.add_event("Robot: Night")
        self.add_event("Robot - Night")
        self.publish()
        self.assertTrue(self.entry("Events", "Robot: Night") and self.entry("Events", "Robot - Night"))

    def test_unfinished_rows_are_left_alone(self):
        self.sheet["Events"] += [{"Event name": "Draft"}, {"Show": "No", "Event name": "Later"}, {"Show": "Yes"}]
        self.assertIsNone(self.check())

    def test_blank_show_on_a_published_row_removes_nothing(self):
        self.row("Events", "REC RoboSprint 2026")["Show"] = ""
        self.assertIn("choose Yes or No", self.check())
        self.assertNotIn("## Change", self.check())

    def test_an_empty_tab_removes_nothing(self):
        for rows in ([], [{**row, "Show": "No"} for row in self.sheet["Events"]]):
            self.sheet["Events"] = rows
            body = self.check()
            self.assertIn("looks empty", body)
            self.assertNotIn("## Change", body)

    def test_a_mistake_holds_back_removals_in_its_tab(self):
        # The row was renamed and has a mistake, so the old name mustn't disappear.
        row = self.row("Events", "REC RoboSprint 2026")
        for broken in ({"Event name": "Sprint", "First day": "soon"}, {"Event name": ""}, {"Event name": "Sprint", "Description": ""}):
            before = dict(row)
            row.update(broken)
            body = self.check()
            self.assertIn("need fixing", body)
            self.assertNotIn("**Remove**", body)
            row.clear()
            row.update(before)

    def test_event_mistakes(self):
        row = self.add_event()
        for column, text, words in (("First day", "next Friday", "isn't a date"), ("Last day", "1 June 2027", "before the first day"),
                                    ("Last day", "2027", "only know the year"), ("Link", "javascript:alert(1)", "https://"),
                                    ("Description", "", "Description"), ("Event name", "!!!", "at least one letter"),
                                    ("Photo", "https://example.com/a.jpg", "Google Drive link"),
                                    ("Photo", "photos/../../.github/sheet.toml", "isn't on the website"),
                                    ("Photo", "photos/events/nothing.webp", "isn't on the website"),
                                    ("Description", "## Change 9", "start with #"), ("Description", "<!-- x -->", "remove any code"),
                                    ("Description", "[x]: https://example.com", "GitHub can hide")):
            with self.subTest(text):
                before = dict(row)
                row[column] = text
                body = self.check()
                self.assertIn(words, self.problems)
                self.assertNotIn("## Change", body)
                row.clear()
                row.update(before)

    def test_missing_column_and_duplicate_rows_are_explained(self):
        self.sheet["Events"].append(dict(self.sheet["Events"][0]))
        self.assertIn("more than once", self.check())
        tabs = self.tabs()
        tabs["Events"] = tabs["Events"].replace("Description", "Details")
        changes, problems = sheet.compare(tabs)
        self.assertEqual(changes, [])
        self.assertIn('"Description" is missing', problems[0])

    def test_photos_from_google_drive(self):
        row = self.row("Events", "REC RoboSprint 2026")
        old = self.photo_of(self.entry("Events", "REC RoboSprint 2026"))
        row["Photo"] = DRIVE
        self.assertIn("Different: Photo.", self.publish())  # publish() also checks it isn't suggested twice.
        self.assertEqual(self.download.call_count, 1)
        new = self.photo_of(self.entry("Events", "REC RoboSprint 2026"))
        self.assertIn("thumbnail?id=1AbC", self.download.call_args.args[0])
        self.assertTrue(new.exists() and not old.exists())
        saved = new.read_bytes()
        self.assertNotIn(b"SECRET", saved)
        self.assertIn(PICTURE + b"\xff\xd9", saved)
        self.assertEqual(cleanphoto._orientation(saved[saved.index(b"Exif\0\0") + 6:]), 6)
        row["Photo"] = ""
        self.publish()
        self.assertNotIn("photo", self.entry("Events", "REC RoboSprint 2026"))
        self.assertFalse(new.exists())

    def test_bad_downloads_change_nothing(self):
        self.add_event(Photo=DRIVE)
        body = self.check()
        for data, words in ((b"<html>", "JPG, PNG or WebP"), (JPG[:40], "damaged")):
            self.download.return_value = data
            with self.assertRaisesRegex(site.SheetProblem, words):
                site.apply(body)
        self.assertFalse((self.root / "data/events/2027-06-robot-night.toml").exists())

    def test_png_and_webp_have_no_hidden_details(self):
        chunk = lambda name, body: struct.pack(">I4s", len(body), name) + body + bytes(4)
        png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", b"x" * 13) + chunk(b"eXIf", b"SECRET") + chunk(b"tEXt", b"SECRET") + chunk(b"IDAT", b"pixels") + chunk(b"IEND", b"") + b"SECRET"
        self.assertEqual(cleanphoto.clean(png, "png"), png[:33] + chunk(b"IDAT", b"pixels") + chunk(b"IEND", b""))
        chunk = lambda name, body: struct.pack("<4sI", name, len(body)) + body + b"\0" * (len(body) % 2)
        inside = b"WEBP" + chunk(b"VP8X", b"\x0c" + bytes(9)) + chunk(b"VP8 ", b"pixel") + chunk(b"EXIF", b"SECRET") + chunk(b"XMP ", b"SECRET")
        webp = cleanphoto.clean(b"RIFF" + struct.pack("<I", len(inside)) + inside + b"SECRET", "webp")
        self.assertEqual(webp[12:], chunk(b"VP8X", bytes(10)) + chunk(b"VP8 ", b"pixel"))
        self.assertEqual(struct.unpack("<I", webp[4:8])[0], len(webp) - 8)

    def test_page_photos_and_words(self):
        self.row("Page photos", "Home: introduction")["Photo"] = DRIVE
        self.publish()
        saved = tomlfile.read(self.root / "content/_index.md")["intro_photo"]
        self.assertTrue(saved.startswith("photos/pages/home-introduction-"))
        self.assertTrue((self.root / "assets/photos/results/robocon-2023.webp").exists(), "a result still uses it")
        self.row("Page photos", "Home: introduction")["Photo"] = ""
        self.assertIn("can't be empty", self.check())

    def test_every_choice_of_words_works(self):
        good = {"committee_year": "2025/2026", "email": "a@um.edu.my"}
        self.sheet["People"].append({"Show": "Yes", "Person's name": "A", "Committee year": "2025/2026", "Role": "President", "Group": "Committee", "Place in the list": "1"})
        for name, (file, key) in site.WORDS.items():
            self.row("Words", name)["Words"] = good.get(key, "https://example.com/a" if file == "data/site.toml" else "First\nSecond")
        self.publish()
        for name, (file, key) in site.WORDS.items():
            self.assertEqual(tomlfile.read(self.root / file)[key], self.row("Words", name)["Words"], name)
        self.sheet["Words"].pop()
        self.assertIn("is missing", self.check())

    def test_unsafe_text_stays_text(self):
        for number, text in enumerate(('He said """hi""" \\ a < b > c {{ now }}\n+++\nx = 1\n"""', 'ends \\"\n\\"', "_empty_ or not", "+++")):
            self.add_event(f"../../x{number}", Description=text)
            self.publish()
            self.assertEqual(self.entry("Events", f"../../x{number}")["description"], text)
        self.add_event("safe", Description="safe\u202e text")
        self.publish()
        self.assertEqual(self.entry("Events", "safe")["description"], "safe text")

    def test_new_committee_in_one_go(self):
        year = self.row("Words", YEAR)
        year["Words"] = "2027/2028"
        self.assertIn("Add the new committee in People first", self.check())
        self.sheet["People"] += [{"Show": "Yes", "Person's name": f"Person {n}", "Committee year": "2027/2028",
                                  "Role": "President" if n == 1 else "Member", "Group": "Committee", "Place in the list": str(n)} for n in range(1, 9)]
        self.assertIn("9 changes", self.publish())
        self.assertEqual(tomlfile.read(self.root / "data/site.toml")["committee_year"], "2027/2028")

    def test_all_or_nothing(self):
        self.add_event()
        body = self.check() + "\n\n## Change 2\n\n" + sheet.block({"Tab": "Events", "Event name": "B", "First day": "soon", "Description": "x"})
        before = self.files()
        with self.assertRaisesRegex(site.SheetProblem, "Change 2"):
            site.apply(body)
        self.assertEqual(before, self.files())

    def test_only_requests_are_accepted(self):
        block = sheet.block({"Tab": "Events", "Event name": "B", "Description": "x"})
        for body in ("hello", "", block, f"{block}\n\n## Change 1\n\n{block}", f"<!-- x -->\n\n## Change 1\n\n{block}"):
            with self.assertRaises(site.SheetProblem):
                site.apply(body)

    def test_long_requests_are_split(self):
        for number in range(12):
            self.add_event(f"Night {number}", Description="word " * 2000)
        body = self.check()
        self.assertLess(len(body), 60_000)
        self.assertIn("more changes", body)
        requests = 0
        while body:
            site.apply(body)
            body, requests = self.check(), requests + 1
        self.assertEqual(requests, 3)

    def test_only_the_sheet_check_can_make_requests(self):
        workflow = (REPO / ".github/workflows/publish.yml").read_text(encoding="utf-8")
        self.assertIn("github.event.issue.user.login == 'github-actions[bot]'", workflow)
        self.assertIn('"$role" != admin', workflow)

    def test_every_tab_is_set_up(self):
        settings = tomllib.loads((REPO / ".github/sheet.toml").read_text(encoding="utf-8"))
        self.assertEqual(sorted(settings["tabs"]), sorted(sheet.TABS))
        for file, key in [*site.WORDS.values(), *site.PAGE_PHOTOS.values()]:
            self.assertIn(key, tomlfile.read(REPO / file))
        shown = {value for _, value in site.PAGE_PHOTOS.values()}
        for path in (REPO / "content").glob("*.md"):
            self.assertLessEqual({k for k in tomlfile.read(path) if k.endswith("_photo")}, shown, "every page photo is in the sheet")

    def test_every_file_survives_saving(self):
        for path in [*(REPO / "data").rglob("*.toml"), *(REPO / "content").rglob("*.md")]:
            copy = self.root / path.relative_to(REPO)
            tomlfile.write(copy, tomlfile.read(path))
            self.assertEqual(tomlfile.read(copy), tomlfile.read(path))


if __name__ == "__main__":
    unittest.main()
