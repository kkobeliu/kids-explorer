"""Independently refresh shopping calendars that may be unavailable from GitHub Actions."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from refresh import RETAIL_FEEDS, TZ, OUTPUT, retail_events, save


def refresh_retail(output=OUTPUT):
    data = json.loads(output.read_text(encoding="utf-8"))
    now = datetime.now(TZ).replace(microsecond=0)
    feeds = ("bigcity", "taimall", "skm")
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {feed: pool.submit(retail_events, feed, RETAIL_FEEDS[feed], now) for feed in feeds}
    events = data["events"]
    checked = data.get("retailCheckedAt", {})
    missing = list(data.get("unavailableFeeds", []))
    for name, job in jobs.items():
        rows = job.result()
        if rows is None:
            if name not in missing:
                missing.append(name)
            continue
        if name in missing:
            missing.remove(name)
        checked[name] = now.isoformat()
        events = [row for row in events if row["feed"] != name] + rows
    # The primary collection time must not advance for sources we did not visit.
    save(output, events, datetime.fromisoformat(data["updatedAt"]), missing, checked)


if __name__ == "__main__":
    refresh_retail()
