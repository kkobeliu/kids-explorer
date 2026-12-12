"""Taipei Zoo monthly education timetable. Ignore unsupported dates and table layouts."""
import calendar
from datetime import date
import hashlib
import html
from http.client import HTTPException
import json
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen

ROOT = "https://www.zoo.gov.taipei/"
QUERY = "n=FF99E6A67512AD9B&sms=9D72E82EC16F3E64"
INDEX = ROOT + "News.aspx?" + QUERY
PLACES = Path(__file__).resolve().parents[1] / "site" / "data" / "places.json"
WEEK = "一二三四五六日"


def read(url):
    req = Request(url, headers={"User-Agent": "KidsExplorer/1.0 (Taiwan family calendar)"})
    with urlopen(req, timeout=15) as res:
        return res.read(2_000_000).decode("utf-8-sig")


def timetable_url(index):
    for tag in re.findall(r"<a\b[^>]+>", index, re.I):
        if re.search(r"\d+月\s*Keeper.?s\s*Talk", html.unescape(tag), re.I):
            link = re.search(r'href="(?:https://www\.zoo\.gov\.taipei/|/)?(News_Content\.aspx\?'
                             + re.escape(QUERY) + r'&s=[A-Fa-f0-9]+)"', html.unescape(tag))
            if link:
                return ROOT + link[1]
    raise ValueError("Zoo monthly timetable not found")


def plain(markup):
    return re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]*>", "", markup)))


def dates(rule, year, month, excluded):
    """Only accept known weekday expressions, never approximate unfamiliar rules."""
    m = re.fullmatch(r"(?:每|第([1-5])個?)週([一二三四五六日])(?:至週([一二三四五六日]))?", rule)
    if not m:
        return
    for n in range(1, calendar.monthrange(year, month)[1] + 1):
        day = date(year, month, n)
        if n in excluded or (m[1] and (n - 1) // 7 + 1 != int(m[1])):
            continue
        if WEEK.index(m[2]) <= day.weekday() <= WEEK.index(m[3] or m[2]):
            yield day


def rows(table):
    # The station timetable uses rowspans for a second time on the same day.
    carried = {}
    for raw in re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.I | re.S):
        row = {i: value for i, (count, value) in carried.items()}
        carried = {i: (count - 1, value) for i, (count, value) in carried.items() if count > 1}
        for attrs, body in re.findall(r"<td\b([^>]*)>(.*?)</td>", raw, re.I | re.S):
            i = len(row)
            if i in row:
                raise ValueError("Unrecognized Zoo education columns")
            row[i] = plain(body)
            span = re.search(r'rowspan=["\x27](\d+)', attrs)
            if span and int(span[1]) > 1:
                carried[i] = (int(span[1]) - 1, row[i])
        yield list(row.values())


def zoo_schedule(page, url, now, admission):
    updated = re.search(r"資料更新[：:]\s*(\d{3,4})-(\d{1,2})-(\d{1,2})", page)
    month_tag = re.search(r"(\d{1,2})月\s*Keeper.?s\s*Talk", html.unescape(page), re.I)
    if not updated or not month_tag:
        raise ValueError("Zoo timetable lacks date")
    year, published, _ = map(int, updated.groups())
    month = int(month_tag[1])
    year += (1911 if year < 1911 else 0) + int(published == 12 and month == 1)
    if month not in (published, published % 12 + 1) or (year, month) < (now.year, now.month):
        return []

    groups = {}
    # Some pages also contain a table-shaped plain text copy in a script element.
    document = re.sub(r"<script\b.*?</script>", "", page, flags=re.I | re.S)
    previous = 0
    recognized = False
    for table in re.finditer(r"<table\b.*?<caption>(.*?)</caption>\s*<tbody>(.*?)</tbody>\s*</table>", document, re.S | re.I):
        intro = plain(document[previous:table.start()])[-270:]
        previous = table.end()
        caption = plain(table[1])
        keeper = "保母講古" in caption
        if not keeper and "主題教育駐站" not in caption:
            continue
        excluded = {int(n) for n in re.findall(rf"(?<!\d)0?{month}[/月](\d{{1,2}})", intro)}
        for values in rows(table[2]):
            if len(values) != (5 if keeper else 4):
                continue
            title, venue, rule, clock = values[0], *values[-3:]
            if not title or not venue or not re.fullmatch(r"\d\d:\d\d[-~～–]\d\d:\d\d", clock):
                continue
            recognized = True
            for day in dates(rule, year, month, excluded):
                if day < now.date() or (day == now.date() and clock[-5:] <= now.strftime("%H:%M")):
                    continue
                tag = "保母講古" if keeper else "教育駐站"
                items = groups.setdefault((tag, title, venue), [])
                items.append({"start": day.isoformat(), "end": day.isoformat(), "range": False,
                              "time": clock[:5] + "–" + clock[-5:]})
    if not recognized:
        raise ValueError("Zoo timetable layout changed")

    events = []
    for (tag, title, venue), sessions in groups.items():
        sessions.sort(key=lambda item: (item["start"], item["time"]))
        key = f"{year}-{month}-{tag}-{title}-{venue}"
        setting = "戶外" if re.search(r"廣場|中心前|雨林區|動物區|戶外", venue) else (
            "室內" if venue.endswith("館") else "待確認")
        events.append({
            "id": "zoo-" + hashlib.sha256(key.encode()).hexdigest()[:20], "feed": "zoo",
            "title": f"{tag}・{title}", "city": "台北", "venue": "臺北市立動物園・" + venue,
            "address": admission["address"], "start": sessions[0]["start"], "end": sessions[-1]["end"],
            "time": sessions[0]["time"], "range": False, "sessions": sessions, "price": "付費",
            "cost": "需入園，活動如有其他費用以現場為準。入園" + admission["cost"],
            "references": admission.get("references", []),
            "setting": setting, "inferredSetting": setting != "待確認", "category": "自然探索",
            "description": (f"帶孩子到{venue}聽動物保育員介紹「{title}」，從照養工作認識動物。"
                            if tag == "保母講古" else f"到{venue}參加本月的「{title}」解說，和孩子一起認識動物生態。"),
            "age": "親子共遊", "notes": "16:00 停止入園。遇休園、動物狀況不佳或天候不佳可能調整或暫停，請先查閱園方公告。"
                                  + ("活動禁止錄音、錄影及直播。" if tag == "保母講古" else ""),
            "url": url, "source": "臺北市立動物園", "image": "",
        })
    return events


def zoo_events(now):
    """Return None on network or format errors so other feeds can still publish."""
    try:
        admission = next(p for p in json.loads(PLACES.read_text(encoding="utf-8")) if p["id"] == "taipei-zoo")
        url = timetable_url(read(INDEX))
        return zoo_schedule(read(url), url, now, admission)
    except (OSError, HTTPException, ValueError, KeyError, StopIteration) as exc:
        print(f"Zoo schedule unavailable: {exc}", file=sys.stderr)
        return None
