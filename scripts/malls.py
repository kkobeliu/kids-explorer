"""Upcoming family events from TaiMall's official news and booking pages."""
from datetime import date
import hashlib
import html
from http.client import HTTPException
import json
import re
import sys
from urllib.request import Request, urlopen

HOME = "https://www.taimall.com.tw/"
BOOK = "https://www2.taimall.com.tw/TMEvent/"
INDEX = HOME + "news.php?cid=4"
ADDRESS = "桃園市蘆竹區南崁路一段112號"
DAYS = "一二三四五六日"
FAMILY = re.compile(r"親子|兒童|小朋友|小寶貝|小小職人|幼兒|寶寶|童樂|波力安寶|小英雄|小孩")
DAY = re.compile(r"(?:(20\d{2})/)?(\d{1,2})/(\d{1,2})\s*[（(]\s*([一二三四五六日])\s*[)）]")
TIME = re.compile(r"([012]\d:[0-5]\d)\s*[-~～–]\s*([012]\d:[0-5]\d)")


def read(url, guid=None):
    # The booking page uses its read-only List operation to render event information.
    headers = {"User-Agent": "KidsExplorer/1.0 (Taiwan family calendar)"}
    data = None
    if guid:
        data = json.dumps({"_guid": guid}).encode()
        headers["Content-Type"] = "application/json; charset=utf-8"
    with urlopen(Request(url, data=data, headers=headers), timeout=12) as res:
        return res.read(2_000_000).decode("utf-8-sig")


def plain(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text or "")).split())


def event_date(text, now):
    found = list(DAY.finditer(text))
    if len(found) != 1:
        return None
    year, month, day, weekday = found[0].groups()
    for y in ([int(year)] if year else [now.year, now.year + 1]):
        try:
            result = date(y, int(month), int(day))
        except ValueError:
            continue
        # If no year is given, insist on both a matching weekday and a near-term date.
        if DAYS[result.weekday()] == weekday and 0 <= (result - now.date()).days <= (366 if year else 120):
            return result.isoformat()
    return None


def listings(document):
    if ADDRESS not in plain(document) or "報名活動" not in document:
        raise ValueError("Unrecognized TaiMall event index")
    found = {}
    for card in document.split('class="c-news news__body__box__item')[1:]:
        link = re.search(r'href="(news\.php\?act=view&no=\d+&cid=4)"', html.unescape(card))
        image = re.search(r'<img\s+src="(data/news/[A-Za-z0-9_-]+\.(?:png|jpe?g|webp))"', card, re.I)
        if link:
            found[HOME + link[1]] = HOME + image[1] if image else ""
    if not found:
        raise ValueError("TaiMall index has no announcements")
    return found


def booking(document):
    match = re.search(r'href="https://www2\.taimall\.com\.tw/TMEvent/'
                      r'(EventParkingFree|EventContent)\.aspx\?guid=([A-Fa-f0-9-]{36})"', document)
    if not match:
        return None
    endpoint = BOOK + match[1] + ".aspx"
    reply = json.loads(json.loads(read(endpoint + "/List", match[2]))["d"])
    return endpoint + "?guid=" + match[2], reply["Table"][0], reply.get("Table1") or []


def entry(url, image, doc, now):
    result = booking(doc)
    if not result:
        return []
    registration, event, details = result
    workshop = "EventContent.aspx" in registration
    rows = []
    for course in (details if workshop else [{}]):
        name = plain(course.get("session_name") or event.get("event_title"))
        title = DAY.sub("", name).strip(" ・-")
        body = plain(course.get("event_content") if workshop else event.get("event_content"))
        # Only use the booking title and content. Nearby links and the blanket
        # infant registration rule are not evidence that a show is for children.
        if not title or not FAMILY.search(title + body):
            continue
        when = name if workshop else plain(event.get("event_at"))
        day = event_date(when, now)
        hours = TIME.findall(body if workshop else when)
        if not day or len(hours) != 1:
            continue
        start, end = hours[0]
        if end < start or end >= "24:00" or (day == now.date().isoformat() and end <= now.strftime("%H:%M")):
            continue
        venue = plain(event.get("event_place"))
        if not venue or ("台茂公園" not in venue and not re.match(r"^(?:B?\d+F|\d+樓)", venue)):
            continue
        outdoor = "台茂公園" in venue
        age = "依主辦單位公告"
        price, cost = "待確認", "費用請確認官方報名頁。"
        notes = []
        if workshop:
            if match := re.search(r"(\d+)歲以上", body):
                age = match[1] + " 歲以上"
            if re.search(r"(?:1|一)位家長陪同", body):
                notes.append("每位小朋友可由一位家長陪同。")
            if match := re.search(r"教學內容[：:]\s*([^●★。]{2,65})", body):
                description = f"和孩子一起製作「{title}」，{match[1].strip()}。"
            else:
                description = f"台茂購物中心的兒童手作活動，主題為「{title}」。"
            amount = str(course.get("session_fee", ""))
            if amount.isdigit() and int(amount) > 0:
                price = "付費"
                cost = ("材料費" if "材料費" in body else "課程費") + f" {amount} 元" + ("／人" if "元/人" in body else "")
            if match := re.search(r"報名時間[：:]\s*([^★]{1,50})", plain(course.get("more_info"))):
                notes.append("報名時間 " + match[1].strip() + "。")
            if match := re.search(r"人數未滿(\d+)人即不開課", body):
                notes.append(f"未滿 {match[1]} 人不開課。")
            if course.get("RemainingCount") in (0, "0"):
                notes.append("更新時名額已滿，請確認候補或釋出名額。")
        else:
            description = f"和孩子到{venue}參加「{title}」，一起欣賞舞台演出。"
            fee = plain(event.get("event_fee"))
            if "免費預約入場" in fee:
                price, cost = "免費", "近距離觀賞區免費預約入場。"
            elif re.search(r"[1-9]\d*元", fee):
                price, cost = "付費", fee[:60]
            if "合拍" in body:
                if match := re.search(r"商品滿([\d,]+)元", body):
                    cost += f"合拍需另購指定商品滿 {match[1]} 元。"
                elif "兒童卡會員" in body:
                    notes.append("合拍券限兒童卡會員，須出示台茂 App 查驗資格。")
            deadline = plain(event.get("event_bookingdate"))
            if deadline and len(deadline) <= 45:
                notes.append(f"預約時間 {deadline}。")
            notices = plain(event.get("event_notice"))
            if "含嬰幼童" in notices and "皆須報名" in notices:
                notes.append("每人都須報名，含嬰幼兒。")
            if "席地而坐" in notices and "推車" in notices:
                notes.append("觀賞區席地而坐，禁止推車入場。")
            if "5分鐘" in notices and "完成報到" in notices:
                notes.append("請在開演前 5 分鐘完成報到。")
            if "遇雨取消" in body:
                notes.append("遇雨取消。")
        slot = {"start": day, "end": day, "range": False, "time": f"{start}–{end}"}
        key = "|".join((registration, title, day, start))
        rows.append({
            "id": "taimall-" + hashlib.sha256(key.encode()).hexdigest()[:20], "feed": "taimall",
            "title": title, "city": "桃園", "address": ADDRESS,
            "venue": "台茂購物中心・" + venue, **slot, "sessions": [slot],
            "price": price, "cost": cost, "setting": "戶外" if outdoor else "室內",
            "inferredSetting": True, "category": "手作體驗" if workshop else "劇場表演",
            "age": age, "description": description, "notes": "".join(notes) or "出發前請查詢報名資格和名額。",
            "source": "台茂購物中心", "image": image, "url": url, "references": [registration],
        })
    return rows


def mall_events(now):
    try:
        cards = listings(read(INDEX))
        found = {}
        for url, image in list(cards.items())[:12]:
            for row in entry(url, image, read(url), now):
                found[row["id"]] = row
        return sorted(found.values(), key=lambda row: (row["start"], row["time"]))
    except (OSError, HTTPException, LookupError, ValueError, TypeError, AttributeError) as exc:
        print(f"TaiMall events unavailable: {exc}", file=sys.stderr)
        return None
