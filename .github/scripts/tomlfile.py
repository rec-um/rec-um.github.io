"""Reads and writes the website's content files. Uses only Python's standard library."""
import datetime
import json
import re
import tomllib


def _value(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, datetime.date)):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(_value(v) for v in value) + "]"
    if "\n" in value or len(value) > 90:
        # Escape quotes that could end the text early.
        safe = re.sub(r'""+|"\Z', lambda quotes: '\\"' * len(quotes[0]), value.replace("\\", "\\\\"))
        text = '"""\n' + safe + '"""'
    else:
        text = json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")
    # "+++" marks the end of the settings in a page, so it can't appear as it is.
    return re.sub(r"\+(?=\+\+)", r"\\u002B", text)


def dumps(fields):
    return "".join(f"{key} = {_value(value)}\n" for key, value in fields.items() if value not in (None, ""))


def read(path):
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".md":
        text = text.split("+++")[1]
    return tomllib.loads(text)


def write(path, fields):
    text = dumps(fields)
    tomllib.loads(text)  # Never save a file the website can't read.
    if path.suffix == ".md":
        text = f"+++\n{text}+++\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
