"""Removes hidden details from photos, such as where they were taken.

The picture itself isn't changed. Colour profiles are kept, and so is the setting that says
which way up a JPG goes. Anything hidden after the picture is removed, such as the video in
a phone's motion photo. Uses only Python's standard library.
"""
import struct


def clean(data, kind):
    """Returns the photo without hidden details. Raises ValueError if the photo is damaged."""
    try:
        return {"jpg": _jpg, "png": _png, "webp": _webp}[kind](data)
    except (IndexError, struct.error) as error:
        raise ValueError("damaged photo") from error


def _orientation(exif):
    """Reads which way up the photo goes (1 to 8) from its EXIF details."""
    try:
        order = {b"II": "<", b"MM": ">"}[exif[:2]]
        start = struct.unpack_from(order + "I", exif, 4)[0]
        for n in range(struct.unpack_from(order + "H", exif, start)[0]):
            tag, kind, _, value = struct.unpack_from(order + "HHIH", exif, start + 2 + n * 12)
            if tag == 0x0112 and kind == 3 and 1 <= value <= 8:
                return value
    except (KeyError, struct.error):
        pass
    return 1


def _jpg(data):
    parts, orientation, at = [], 1, 2
    while True:
        if data[at] != 0xFF:
            raise ValueError("damaged photo")
        while data[at] == 0xFF:
            at += 1
        marker = data[at]
        at += 1
        if marker == 0xD9:  # The end of the picture. Anything after this is dropped.
            break
        size = struct.unpack_from(">H", data, at)[0]
        if size < 2 or at + size > len(data):
            raise ValueError("damaged photo")
        body = data[at + 2:at + size]
        at += size
        if marker == 0xE1 and body.startswith(b"Exif\0\0"):
            orientation = _orientation(body[6:])
        # Keep only what's needed to show the picture: not comments, and of the
        # "APP" parts only JFIF, the colour profile and Adobe's colour setting.
        app = 0xE0 <= marker <= 0xEF
        wanted = ((marker == 0xE0 and body.startswith(b"JFIF\0")) or
                  (marker == 0xE2 and body.startswith(b"ICC_PROFILE\0")) or
                  (marker == 0xEE and body.startswith(b"Adobe")))
        if marker != 0xFE and (not app or wanted):
            if marker == 0xE0:
                body = body[:12] + b"\0\0"  # Without the small preview picture.
            parts.append((marker, struct.pack(">BBH", 0xFF, marker, len(body) + 2) + body))
        if marker == 0xDA:  # The picture itself, up to the next marker.
            start = at
            while not (data[at] == 0xFF and data[at + 1] != 0 and not 0xD0 <= data[at + 1] <= 0xD7):
                at += 1
            parts.append((None, data[start:at]))
    if not any(marker == 0xDA for marker, _ in parts):
        raise ValueError("damaged photo")
    if orientation != 1:
        exif = b"Exif\0\0MM\0*" + struct.pack(">IHHHIHHI", 8, 1, 0x0112, 3, 1, orientation, 0, 0)
        place = 1 if parts[0][0] == 0xE0 else 0
        parts.insert(place, (0xE1, struct.pack(">BBH", 0xFF, 0xE1, len(exif) + 2) + exif))
    return b"\xff\xd8" + b"".join(part for _, part in parts) + b"\xff\xd9"


def _png(data):
    keep = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"cHRM", b"gAMA", b"iCCP", b"sBIT", b"sRGB", b"cICP", b"bKGD", b"pHYs"}
    result, at = data[:8], 8
    while True:
        size, name = struct.unpack_from(">I4s", data, at)
        end = at + size + 12
        if end > len(data):
            raise ValueError("damaged photo")
        if name in keep:
            result += data[at:end]
        at = end
        if name == b"IEND":
            return result


def _webp(data):
    keep = {b"VP8 ", b"VP8L", b"VP8X", b"ALPH", b"ICCP", b"ANIM", b"ANMF"}
    end = struct.unpack_from("<I", data, 4)[0] + 8
    if end > len(data):
        raise ValueError("damaged photo")
    result, at = b"WEBP", 12
    while at < end:
        name, size = struct.unpack_from("<4sI", data, at)
        body = data[at + 8:at + 8 + size]
        if len(body) != size:
            raise ValueError("damaged photo")
        at += 8 + size + size % 2
        if name == b"VP8X":
            body = bytes([body[0] & ~0x0C]) + body[1:]  # Say there are no EXIF or XMP details.
        if name in keep:
            result += struct.pack("<4sI", name, size) + body + b"\0" * (size % 2)
    return b"RIFF" + struct.pack("<I", len(result)) + result
