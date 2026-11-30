"""Checks that the website forms work. GitHub runs this on every suggested change."""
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

import apply_form
import cleanphoto
import sheet
import tomlfile

REPO = Path(__file__).resolve().parents[2]
PHOTO = "![me](https://github.com/user-attachments/assets/01234567-89ab-cdef-0123-456789abcdef)"


def part(marker, body):
    return struct.pack(">BBH", 0xFF, marker, len(body) + 2) + body


# A tiny JPG with an upside-down setting, a pretend location, a comment and a hidden video.
EXIF = b"Exif\0\0II*\0" + struct.pack("<IHHHIHHI", 8, 1, 0x0112, 3, 1, 6, 0, 0) + b"SECRET-GPS"
PICTURE = part(0xDA, b"scan") + b"pixels\xff\x00\xff\xd0more"
JPG = (b"\xff\xd8" + part(0xE0, b"JFIF\0" + bytes(9)) + part(0xE1, EXIF) + part(0xE1, b"http://ns.adobe.com/xap SECRET")
       + part(0xE2, b"ICC_PROFILE\0colours") + part(0xFE, b"SECRET") + PICTURE + b"\xff\xd9SECRET video")


def form(**answers):
    return "\n\n".join(f"### {q}\n\n{a or '_No response_'}" for q, a in answers.items())


def event(**extra):
    return form(**{"Event name": "Robot Night", "First day": "5 June 2027", "Last day": "", "Description": "Fun.", "Link": "", "Photo": "", **extra})


def person(**extra):
    return form(**{"Person's name": "Ali Tan", "Role": "President", "Committee year": "2027/2028", "Group": "Committee",
                   "Place in the list": "1", "Instagram link": "", "LinkedIn link": "", "Photo": "", **extra})


class Forms(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        for folder in ("data", "content", "assets/photos", ".github"):
            shutil.copytree(REPO / folder, self.root / folder)
        for patch in (mock.patch.object(apply_form, "ROOT", self.root), mock.patch.object(apply_form, "download", return_value=JPG)):
            patch.start()
            self.addCleanup(patch.stop)

    def files(self):
        return {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def fails(self, body, words):
        before = self.files()
        with self.assertRaisesRegex(apply_form.FormError, words):
            apply_form.apply(body)
        self.assertEqual(before, self.files(), "a form with a mistake must not change anything")

    def test_add_then_update_event(self):
        self.assertEqual(apply_form.apply(event(Photo=PHOTO)), "Add event: Robot Night")
        path = self.root / "data/events/2027-06-robot-night.toml"
        first = tomlfile.read(path)
        self.assertTrue((self.root / "assets" / first["photo"]).exists())
        # Empty boxes keep what was there. A new photo replaces the old one.
        self.assertEqual(apply_form.apply(event(**{"Event name": "robot night", "First day": "", "Description": "", "Last day": "6/6/2027", "Photo": PHOTO})), "Update event: robot night")
        second = tomlfile.read(path)
        self.assertEqual((second["description"], str(second["date"]), str(second["end_date"])), ("Fun.", "2027-06-05", "2027-06-06"))
        self.assertNotEqual(first["photo"], second["photo"])
        self.assertFalse((self.root / "assets" / first["photo"]).exists())

    def test_only_the_year_is_known(self):
        apply_form.apply(event(**{"First day": "2019"}))
        self.assertEqual(tomlfile.read(self.root / "data/events/2019-robot-night.toml")["date"], "2019")
        self.fails(event(**{"First day": "2019", "Last day": "2 June 2019"}), "only know the year")
        self.fails(event(**{"Last day": "2027"}), "only know the year")

    def test_check_changes_nothing(self):
        before = self.files()
        apply_form.apply(event(Photo=PHOTO), check=True)
        apply_form.apply(person(), check=True)
        self.assertEqual(before, self.files())

    def test_event_mistakes(self):
        self.fails(event(**{"First day": "next Friday"}), "isn't a date")
        self.fails(event(**{"Last day": "1 June 2027"}), "before the first day")
        self.fails(event(Link="javascript:alert(1)"), "https://")
        self.fails(event(Description=""), "Description")
        self.fails(event(Photo="![x](https://example.com/a.jpg)"), "can't find a photo")
        self.fails(event(**{"Event name": "!!!"}), "at least one letter")

    def test_photo_must_be_a_photo(self):
        with mock.patch.object(apply_form, "download", return_value=b"<html>"):
            self.fails(event(Photo=PHOTO), "JPG, PNG or WebP")

    def test_saved_photo_has_no_hidden_details(self):
        apply_form.apply(event(Photo=PHOTO))
        entry = tomlfile.read(self.root / "data/events/2027-06-robot-night.toml")
        saved = (self.root / "assets" / entry["photo"]).read_bytes()
        self.assertNotIn(b"SECRET", saved)
        self.assertIn(PICTURE + b"\xff\xd9", saved)
        self.assertIn(b"ICC_PROFILE", saved)
        exif = saved[saved.index(b"Exif\0\0") + 6:]
        self.assertEqual(cleanphoto._orientation(exif), 6)

    def test_png_and_webp_have_no_hidden_details(self):
        chunk = lambda name, body: struct.pack(">I4s", len(body), name) + body + bytes(4)
        png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", b"x" * 13) + chunk(b"eXIf", b"SECRET") + chunk(b"tEXt", b"SECRET") + chunk(b"IDAT", b"pixels") + chunk(b"IEND", b"") + b"SECRET"
        self.assertEqual(cleanphoto.clean(png, "png"), png[:33] + chunk(b"IDAT", b"pixels") + chunk(b"IEND", b""))
        chunk = lambda name, body: struct.pack("<4sI", name, len(body)) + body + b"\0" * (len(body) % 2)
        inside = b"WEBP" + chunk(b"VP8X", b"\x0c" + bytes(9)) + chunk(b"VP8 ", b"pixel") + chunk(b"EXIF", b"SECRET") + chunk(b"XMP ", b"SECRET")
        webp = cleanphoto.clean(b"RIFF" + struct.pack("<I", len(inside)) + inside + b"SECRET", "webp")
        self.assertEqual(webp[12:], chunk(b"VP8X", bytes(10)) + chunk(b"VP8 ", b"pixel"))
        self.assertEqual(struct.unpack("<I", webp[4:8])[0], len(webp) - 8)

    def test_damaged_photos_are_refused(self):
        for cut in range(3, JPG.index(b"\xff\xd9SECRET") + 1, 7):
            with mock.patch.object(apply_form, "download", return_value=JPG[:cut]):
                self.fails(event(Photo=PHOTO), "damaged")

    def test_unsafe_text_stays_text(self):
        tricky = 'He said """hi""" \\ a < b > c {{ now }} &lt;b&gt;\n+++\nx = 1\n"""'
        apply_form.apply(event(**{"Event name": "../../x", "Description": tricky}))
        self.assertEqual(tomlfile.read(self.root / "data/events/2027-06-x.toml")["description"], tricky)

        for text in ("+++", "a\n+++\nb ++++", 'ends with a backslash and quote \\"\n\\"', '\n""""""', "\\"):
            apply_form.apply(form(**{"Which words?": "About: vision", "New words": text}))
            self.assertEqual(tomlfile.read(self.root / "content/about.md")["vision_text"], text.strip())

    def test_new_committee(self):
        year = lambda text: form(**{"Which words?": "Whole site: committee year (like 2026/2027)", "New words": text})
        self.fails(year("2027/2028"), "Add the new committee first")
        self.fails(year("2027"), "look like this")
        apply_form.apply(person())
        apply_form.apply(year("2027/2028"))
        self.assertEqual(tomlfile.read(self.root / "data/site.toml")["committee_year"], "2027/2028")

    def test_same_person_in_two_years(self):
        apply_form.apply(person())
        apply_form.apply(person(**{"Committee year": "2028/2029"}))
        self.assertEqual(len([e for _, e in apply_form.entries("people") if e["name"] == "Ali Tan"]), 2)

    def test_result(self):
        body = {"Competition": "ROBOCON Malaysia 2027", "Result": "Champion", "Year": "2027", "Is this ROBOCON?": "Yes", "Description": "", "Photo": ""}
        apply_form.apply(form(**body))
        self.assertIs(tomlfile.read(self.root / "data/results/robocon-malaysia-2027.toml")["robocon"], True)
        self.fails(form(**{**body, "Year": "soon"}), "number")

    def test_every_choice_of_words_works(self):
        good = {"committee_year": "2026/2027", "email": "a@um.edu.my"}
        for choice, (file, key) in apply_form.WORDS.items():
            with self.subTest(choice):
                self.assertIn(key, tomlfile.read(self.root / file))
                text = good.get(key, "https://example.com/a" if file == "data/site.toml" else "First\nSecond")
                apply_form.apply(form(**{"Which words?": choice, "New words": text}))
                self.assertEqual(tomlfile.read(self.root / file)[key], text)

    def test_remove_keeps_shared_photos(self):
        gone = lambda kind, name, year="": form(**{"What do you want to remove?": kind, "Its exact name": name, "Committee year (only for a person)": year})
        apply_form.apply(gone("Result", "ROBOCON Malaysia 2023"))
        self.assertTrue((self.root / "assets/photos/results/robocon-2023.webp").exists(), "the home page uses this photo")
        apply_form.apply(gone("Event", "REC RoboSprint 2026"))
        self.assertFalse((self.root / "assets/photos/events/robosprint-2026.webp").exists())
        self.fails(gone("Person", "Tan Yik Hui"), "Committee year")
        self.fails(gone("Event", "Nothing"), "can't find")

    def test_lists_must_be_answered(self):
        self.fails(form(**{"Which words?": "Please choose", "New words": "Oops"}), "Which words")
        self.fails(form(**{"What do you want to remove?": "Please choose", "Its exact name": "REC RoboSprint 2026"}), "remove")
        self.fails(person(Group="Please choose"), "Group")
        self.fails(form(**{"Competition": "A", "Result": "B", "Year": "2027", "Is this ROBOCON?": "Please choose"}), "ROBOCON")
        for template in (REPO / ".github/ISSUE_TEMPLATE").glob("[0-9]*.yml"):
            text = template.read_text(encoding="utf-8")
            self.assertEqual(text.count("options:"), text.count('options:\n        - "Please choose"\n'), template.name)

    def test_hidden_text_is_refused(self):
        # GitHub doesn't show any of these, so an owner couldn't check them.
        for hidden in ("<!-- secret -->", "<!--\n### Event name\n\nOther\n-->", "<details>secret</details>", "<script>x</script>",
                       "[secret]: https://example.com", "> [secret]: https://example.com", '<img alt="a\n### Link\n\nb" src="x" />'):
            self.fails(event(Description=f"Fun. {hidden}"), "remove")
            self.fails(f"{hidden}\n\n" + event(), "remove")
        self.fails(event(Description='<img alt="secret" src="x" />'), "Photo box")
        self.fails(event() + "\n\n### Event name\n\nOther", "more than once")
        apply_form.apply(event(Description="safe\u202e text"))
        self.assertEqual(tomlfile.read(self.root / "data/events/2027-06-robot-night.toml")["description"], "safe text")

    def test_update_needs_only_what_changed(self):
        apply_form.apply(form(**{"Person's name": "Tan Yik Hui", "Committee year": "2026/2027", "LinkedIn link": "https://example.com/a"}))
        entry = tomlfile.read(self.root / "data/people/2026-2027-tan-yik-hui.toml")
        self.assertEqual((entry["role"], entry["order"], entry["linkedin"]), ("President", 1, "https://example.com/a"))
        apply_form.apply(form(**{"Competition": "ROBOCON Malaysia 2025", "Result": "Semi-finals"}))
        self.assertIs(tomlfile.read(self.root / "data/results/robocon-2025.toml")["robocon"], True)

    def test_photos_from_google_drive(self):
        file = "1AbCdEfGhIjKlMnOpQrStUvWxYz012345"
        for url in (f"https://drive.google.com/file/d/{file}/view?usp=sharing", f"https://drive.google.com/open?id={file}"):
            self.assertEqual(apply_form.photo_link({"Photo": url}), f"https://drive.google.com/thumbnail?id={file}&sz=w2400")
        self.fails(event(Photo=f"https://drive.google.com.evil.com/file/d/{file}/view"), "can't find a photo")

    def test_not_a_form(self):
        self.fails("hello", "isn't one of the website forms")

    def test_forms_and_script_match(self):
        templates = {p.name: p.read_text(encoding="utf-8") for p in (REPO / ".github/ISSUE_TEMPLATE").glob("[0-9]*.yml")}
        labels = {label for text in templates.values() for label in re.findall(r'label: "(.+)"', text)}
        script = (REPO / ".github/scripts/apply_form.py").read_text(encoding="utf-8")
        for label in labels:
            self.assertIn(f'"{label}"', script)
        for names, columns in sheet.TABS.values():
            self.assertLessEqual({*names, *columns}, labels, "the sheet and the forms ask the same questions")
        for choice in apply_form.WORDS:
            self.assertIn(f'- "{choice}"', templates["4-words.yml"])

    def test_every_file_survives_saving(self):
        for path in [*(REPO / "data").rglob("*.toml"), *(REPO / "content").rglob("*.md")]:
            copy = self.root / path.relative_to(REPO)
            tomlfile.write(copy, tomlfile.read(path))
            self.assertEqual(tomlfile.read(copy), tomlfile.read(path))


class Sheet(Forms):
    """Runs the form tests again too, to be sure the two ways work side by side."""

    def tabs(self, **rows):
        result = {}
        for tab, (names, columns) in sheet.TABS.items():
            titles = ["Ready", *names, *columns, "Remove"]
            out = io.StringIO()
            writer = csv.DictWriter(out, titles)
            writer.writeheader()
            writer.writerows({"Ready": "Yes", **row} for row in rows.get(tab, []))
            result[tab] = out.getvalue()
        return result

    def check(self, **rows):
        """Returns the request GitHub would post, or None."""
        result = self.root / "result.txt"
        tabs = self.tabs(**rows)
        ids = {str(n): tab for tab, n in tomllib.loads((self.root / ".github/sheet.toml").read_text())["tabs"].items()}
        with mock.patch.object(sheet, "download", side_effect=lambda _, tab_id: tabs[ids[str(tab_id)]]), \
                mock.patch.dict(os.environ, RESULT_FILE=str(result)):
            self.assertEqual(sheet.main(), 0)
        text = result.read_text(encoding="utf-8")
        result.unlink()
        return text or None

    def setUp(self):
        super().setUp()
        (self.root / sheet.SEEN).write_text("{}")

    EVENTS = [{"Event name": f"Night {n}", "First day": f"{n} June 2027", "Description": "One.\n\nTwo, \"three\"."} for n in range(1, 13)]

    def test_many_at_once(self):
        self.assertIsNone(self.check())
        body = self.check(Events=self.EVENTS)
        self.assertIn("12 changes", body)
        self.assertEqual(body, self.check(Events=self.EVENTS), "the same sheet always gives the same request")
        self.assertEqual(apply_form.apply(body), "Update 12 things from the Google Sheet")
        self.assertEqual(tomlfile.read(self.root / "data/events/2027-06-night-12.toml")["description"], "One.\n\nTwo, \"three\".")
        self.assertIsNone(self.check(Events=self.EVENTS), "published rows aren't suggested again")

    def test_only_changed_cells_so_forms_are_not_undone(self):
        apply_form.apply(self.check(Events=self.EVENTS[:1]))
        apply_form.apply(event(**{"Event name": "Night 1", "First day": "", "Description": "Changed with a form."}))
        self.assertIsNone(self.check(Events=self.EVENTS[:1]))
        body = self.check(Events=[{**self.EVENTS[0], "Link": "https://example.com/a"}])
        self.assertNotIn("Description", body)
        apply_form.apply(body)
        entry = tomlfile.read(self.root / "data/events/2027-06-night-1.toml")
        self.assertEqual((entry["description"], entry["link"]), ("Changed with a form.", "https://example.com/a"))

    def test_rows_that_are_not_ready_are_left_alone(self):
        self.assertIsNone(self.check(Events=[{**self.EVENTS[0], "Ready": "No"}, {"Ready": "", "Event name": "x"}]))

    def test_bad_rows_do_not_stop_good_ones(self):
        bad = [{"Event name": "A", "First day": "soon", "Description": "x"}, {"Event name": "", "Description": "x"},
               {"Event name": "B", "Description": "## Change 9\n\n### Event name\n\nC"}, {"Event name": "D", "Description": "<!-- x -->"},
               {"Event name": "night 1", "Description": "again"}]
        body = self.check(Events=[self.EVENTS[0], *bad])
        self.assertIn("1 change from", body)
        for number in range(3, 8):
            self.assertIn(f"- Events, row {number}: ", body)
        self.assertEqual(apply_form.apply(body), "Add event: Night 1")
        only_bad = self.check(Events=bad[:1])
        self.assertIn("need fixing", only_bad)
        self.fails(only_bad, "isn't one of the website forms")

    def test_new_committee_in_one_go(self):
        people = [{"Person's name": f"Person {n}", "Committee year": "2027/2028", "Role": "President" if n == 1 else "Member",
                   "Group": "Committee", "Place in the list": str(n)} for n in range(1, 9)]
        words = [{"Which words?": "Whole site: committee year (like 2026/2027)", "New words": "2027/2028"}]
        body = self.check(People=people, Words=words)
        self.assertEqual(apply_form.apply(body), "Update 9 things from the Google Sheet")
        self.assertEqual(tomlfile.read(self.root / "data/site.toml")["committee_year"], "2027/2028")
        self.assertIn("Add the new committee first", self.check(Words=[{**words[0], "New words": "2030/2031"}]))

    def test_remove_then_add_again(self):
        row = {"Event name": "REC RoboSprint 2026", "Remove": "Yes", "Ready": "TRUE"}
        apply_form.apply(self.check(Events=[row]))
        self.assertIsNone(apply_form.find("events", name="REC RoboSprint 2026")[0])
        self.assertIsNone(self.check(Events=[row]))
        self.assertIn("1 change", self.check(Events=[{**row, "Remove": "FALSE", "Description": "Back again."}]))

    def test_all_or_nothing(self):
        self.fails(self.check(Events=self.EVENTS[:2]) + "\n\n## Change 3\n\n" + event(**{"First day": "soon"}), "Change 3")
        self.fails(event() + "\n\n" + self.check(Events=self.EVENTS[:1]), "above the first change")

    def test_long_requests_are_split(self):
        rows = [{**row, "Description": "word " * 2000} for row in self.EVENTS]
        body = self.check(Events=rows)
        self.assertLess(len(body), 60_000)
        self.assertIn("more changes", body)
        requests = 0
        while body:
            apply_form.apply(body)
            body, requests = self.check(Events=rows), requests + 1
        self.assertEqual(requests, 3)
        self.assertTrue(all(apply_form.find("events", name=row["Event name"])[0] for row in rows))

    def test_missing_column_is_explained(self):
        tabs = self.tabs()
        tabs["Events"] = tabs["Events"].replace("Description", "Details")
        _, problems = sheet.suggest(tabs, {}, lambda *_: False, apply_form.tidy)
        self.assertIn('"Description" is missing', problems[0])


if __name__ == "__main__":
    unittest.main()
