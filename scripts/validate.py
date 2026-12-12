"""Check the static site and activity snapshot before uploading to GitHub Pages."""
import json
import re
from datetime import date, datetime, time
from pathlib import Path
from urllib.parse import urlsplit

SITE = Path(__file__).resolve().parents[1] / "site"
CITIES = {"台北", "桃園", "新竹", "苗栗", "台中"}
FIELDS = "id title city venue address time price cost setting category description notes age source url".split()


def require(valid, message):
    if not valid:
        raise ValueError(message)


def check_url(value):
    url = urlsplit(value)
    require(url.scheme == "https" and url.hostname and not url.username, f"invalid link {value!r}")


def check_schedule(row):
    slots = row["sessions"]
    require(isinstance(slots, list) and slots, "missing sessions")
    for slot in slots:
        start, end = slot["start"], slot["end"]
        for day in (start, end):
            require(date.fromisoformat(day).isoformat() == day, f"invalid date {day}")
        require(start <= end and slot["range"] is (start != end), "incorrect date range")
        clock = slot["time"]
        if clock != "時段待確認":
            require(re.fullmatch(r"\d\d:\d\d(?:–\d\d:\d\d)?", clock), f"invalid time {clock}")
            times = [time.fromisoformat(t) for t in clock.split("–")]
            # Multi-day exhibitions can have a closing time earlier than the first opening.
            require(start != end or times[0] <= times[-1], "same-day times run backwards")
    starts = [s["start"] for s in slots]
    require(starts == sorted(starts), "sessions out of order")
    require(all(row[key] == slots[0][key] for key in ("start", "time", "range"))
            and row["end"] == max(s["end"] for s in slots), "summary disagrees with sessions")


def check_row(row, scheduled):
    for key in FIELDS:
        require(isinstance(row.get(key), str) and row[key].strip(), f"empty or missing {key}")
    require(row["city"] in CITIES, "unexpected city")
    require(row["price"] in {"免費", "付費", "待確認"}, "unexpected price")
    require(row["setting"] in {"室內", "戶外", "室內外", "待確認"}, "unexpected setting")
    check_url(row["url"])
    for link in row.get("references", []):
        check_url(link)
    if row.get("image"):
        check_url(row["image"])
    if scheduled:
        check_schedule(row)
    else:
        require("sessions" not in row, "a permanent attraction cannot have show sessions")
    if not scheduled or "days" in row:
        days = row["days"]
        require(isinstance(days, list) and days and
                all(type(d) is int and 0 <= d <= 6 for d in days), "invalid opening days")


def main():
    require("<html" in (SITE / "index.html").read_text(encoding="utf-8"), "missing HTML entry")
    data = SITE / "data"
    snapshot = json.loads((data / "events.json").read_text(encoding="utf-8"))
    places = json.loads((data / "places.json").read_text(encoding="utf-8"))
    photos = json.loads((data / "photos.json").read_text(encoding="utf-8"))
    for group in ("animals", "events"):
        for key, item in photos[group].items():
            check_url(item["src"])
            check_url(item["page"])
            for field in ("label", "credit", "alt"):
                require(item[field].strip(), f"missing {field} for photo {key!r}")
    stamp = datetime.fromisoformat(snapshot["updatedAt"])
    require(stamp.tzinfo is not None, "updatedAt must identify a time zone")
    events = snapshot["events"]
    seen, cities = set(), set()
    for name, rows in (("events", events), ("places", places)):
        require(isinstance(rows, list) and rows, f"empty or invalid {name}")
        for i, row in enumerate(rows):
            try:
                check_row(row, name == "events")
                require(row["id"] not in seen, f"duplicate ID {row['id']}")
                seen.add(row["id"])
                cities.add(row["city"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"{name}.json row {i + 1}: {exc}") from exc
    require(cities == CITIES, f"missing cities {CITIES - cities}")
    print(f"Validated {len(events)} events and {len(places)} permanent attractions in {len(cities)} regions.")


if __name__ == "__main__":
    main()
