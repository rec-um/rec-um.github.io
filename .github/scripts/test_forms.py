"""Checks that the website forms work. GitHub runs this on every suggested change."""
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import apply_form
import tomlfile

REPO = Path(__file__).resolve().parents[2]
PHOTO = "![me](https://github.com/user-attachments/assets/01234567-89ab-cdef-0123-456789abcdef)"
JPG = b"\xff\xd8\xff\xe0 pretend photo"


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
        for folder in ("data", "content", "assets/photos"):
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

    def test_unsafe_text_stays_text(self):
        tricky = 'He said """hi""" \\ <script>alert(1)</script> {{ now }}\n+++\nx = 1\n"""'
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

    def test_not_a_form(self):
        self.fails("hello", "isn't one of the website forms")

    def test_forms_and_script_match(self):
        templates = {p.name: p.read_text(encoding="utf-8") for p in (REPO / ".github/ISSUE_TEMPLATE").glob("[0-9]*.yml")}
        labels = {label for text in templates.values() for label in re.findall(r'label: "(.+)"', text)}
        script = (REPO / ".github/scripts/apply_form.py").read_text(encoding="utf-8")
        for label in labels:
            self.assertIn(f'"{label}"', script)
        for choice in apply_form.WORDS:
            self.assertIn(f'- "{choice}"', templates["4-words.yml"])

    def test_every_file_survives_saving(self):
        for path in [*(REPO / "data").rglob("*.toml"), *(REPO / "content").rglob("*.md")]:
            copy = self.root / path.relative_to(REPO)
            tomlfile.write(copy, tomlfile.read(path))
            self.assertEqual(tomlfile.read(copy), tomlfile.read(path))


if __name__ == "__main__":
    unittest.main()
