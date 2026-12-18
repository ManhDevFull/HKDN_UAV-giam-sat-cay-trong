"""Record actual camera metadata without inferring a timezone or filling gaps."""
from datetime import datetime
from math import isfinite
from PIL import Image


def coordinate(values, ref, directions, limit):
    degree, minute, second = map(float, values)
    value = degree + minute/60 + second/3600
    if ref not in directions or not 0 <= degree or not 0 <= minute < 60 or not 0 <= second < 60 or not 0 < value <= limit:
        raise ValueError("missing or suspicious GPS")
    return -value if ref == directions[1] else value


def audit(folder):
    records = []
    for path in sorted(folder.rglob("*")):
        if path.suffix.lower() not in (".jpg", ".jpeg"):
            continue
        issues = []
        row = dict(file=path.relative_to(folder).as_posix(), issues=issues)
        records.append(row)
        try:
            with Image.open(path) as image:
                exif = image.getexif()
                info = exif.get_ifd(34665)
                gps = exif.get_ifd(34853)
                row["model"] = exif.get(272)
        except (OSError, ValueError, SyntaxError, TypeError):
            issues.append("unreadable EXIF")
            continue
        try:
            row["datetime_original"] = datetime.strptime(info[36867], "%Y:%m:%d %H:%M:%S").isoformat()
        except (KeyError, TypeError, ValueError):
            issues.append("missing or invalid DateTimeOriginal")
        for name, tag in (("exposure_seconds", 33434), ("iso", 34855)):
            try:
                value = float(info[tag])
                if not isfinite(value) or value <= 0:
                    raise ValueError()
                row[name] = value
            except (KeyError, TypeError, ValueError, ZeroDivisionError):
                issues.append("missing or invalid " + name)
        try:
            row["latitude"] = coordinate(gps[2], gps[1], ("N","S"), 90)
            row["longitude"] = coordinate(gps[4], gps[3], ("E","W"), 180)
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            issues.append("missing or suspicious GPS")
    return records
