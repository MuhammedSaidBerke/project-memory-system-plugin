"""The local time with its offset (4.2.0).

Before, the time came from the shell, and Git Bash on Windows prints UTC for any `TZ=<zone>`
without saying so: a lock line could be three hours off and look right. Here the time is taken
from `_settings.md` → `time_zone` when this computer has data for that zone; otherwise from the
computer's own offset, and the note says so. The offset is always written (`+03:00`), so a line
says what time it means wherever it is read.
"""
from datetime import datetime, timezone


def zone(name):
    """The tzinfo of an IANA zone name, or None when this computer has no data for it (Windows has
    none unless the tzdata package is installed) or the name is no zone name."""
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:   # ImportError, ZoneInfoNotFoundError, ValueError (a path), OSError
        return None


def stamp(at):
    return at.isoformat(timespec="minutes")


def offset(time):
    """`+03:00` of `2026-12-21T16:11+03:00`."""
    return time[16:]


def now(time_zone, at=None):
    """(the time as YYYY-MM-DDTHH:MM+HH:MM, a note or None). ``at``: an aware datetime (tests).
    The note names the zone of the settings and the offset that was used, so the user can check them."""
    at = at or datetime.now(timezone.utc)
    name = (time_zone or "").strip()
    if not name or name.lower() == "none":
        time = stamp(at.astimezone())
        return time, f"no time_zone setting: the computer's own offset {offset(time)} is used"
    tz = zone(name)
    if tz is None:
        time = stamp(at.astimezone())
        return time, (f"time_zone {name}: this computer has no time zone data for it; its own offset "
                      f"{offset(time)} is used: check that it is the offset of {name}")
    return stamp(at.astimezone(tz)), None
