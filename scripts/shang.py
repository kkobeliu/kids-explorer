"""Read scheduled family activities from Shang Shun's public campaign posts."""
import hashlib
import html
import json
import re
import sys
from datetime import date, time
from http.client import HTTPException
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = "https://www.ss-plaza.com.tw/"
API = ROOT + "wp-json/wp/v2/posts"
BUILDINGS = {"育樂天地": "6-6", "購物中心": "8", "君樂飯店": "6"}
FAMILY = re.compile("親子|兒童|小朋友|寶貝|小小|抓周|爬行|陀螺|說故事|繪本|童樂|聖誕老人|聖誕甜甜圈|玩具|DIY", re.I)
DATE = re.compile(r"(?<!\d)(?:(20\d\d)/)?(\d{1,2})/(\d{1,2})(?!\d)(?:[(（]([一二三四五六日])[）)])?")
CLOCK = re.compile(r"(\d{1,2}[:：]\d\d)\s*[-~～–至]\s*(\d{1,2}[:：]\d\d)")


def sessions(text, offset, now):
    dates = list(DATE.finditer(text))
    clocks = CLOCK.findall(text)
    if not dates or len(clocks) > 1:
        return []
    times = [time.fromisoformat(v.replace("：", ":").zfill(5)) for v in clocks[0]] if clocks else []
    if times and times[0] >= times[1]:
        return []
    display = "–".join(t.strftime("%H:%M") for t in times) or "時段待確認"
    days = []
    for m in dates:
        month = int(m[2])
        year = int(m[1]) if m[1] else offset.year + (month < offset.month)
        day = date(year, month, int(m[3]))
        if (m[4] and "一二三四五六日"[day.weekday()] != m[4]) or not 0 <= (day - offset).days <= 366:
            return []
        days.append(day)
    spans = [text[a.end():b.start()].strip() for a,b in zip(dates, dates[1:])]
    if len(days) == 2 and spans[0] in {"~", "～", "-", "至", "–"} and "每" not in text:
        pairs = [(days[0], days[1])]
    elif all(span in {"、", ",", "，"} for span in spans):
        pairs = [(d, d) for d in sorted(set(days))]
    else:
        return []
    return [{"start": a.isoformat(), "end": b.isoformat(), "time": display, "range": a != b}
            for a,b in pairs if a <= b and b >= now.date()
            and not (b == now.date() and times and now.time() >= times[-1])]


def parse_post(post, now):
    link = post["link"]
    if not re.fullmatch(re.escape(ROOT) + r"[\w%-]+/", link):
        return
    raw = re.sub(r"</p>|<br\s*/?>", "\n", post["content"]["rendered"], flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", "", raw))
    # The labels in each campaign use month/day. Anchor them to the published
    # campaign's explicit year, not the year the script happens to run.
    first = DATE.search(text[:100])
    offset = date(*map(int, first.groups()[:3])) if first and first[1] else date.fromisoformat(post["date"][:10])
    poster = re.search(r'property="og:image" content="(https://www\.ss-plaza\.com\.tw/wp-content/uploads/\d{4}/\d{2}/[\w%-]+\.(?:jpe?g|png|webp))"', post.get("yoast_head", ""), re.I)
    image = quote(poster[1], safe=":/%") if poster else ""
    for block in re.finditer(r"｜([^｜\n]{1,55})｜([^｜]*)", text):
        title, content = block[1].strip(), block[2].strip()
        if not FAMILY.search(title) or re.search("滿額|扣點|住宿|抽獎|取消|停辦", title + content):
            continue
        info = re.search(r"活動(?:時間|日期)[：:]([^｜]{1,250}?)活動地點[：:]\s*(?:尚順)?(育樂天地|購物中心|君樂飯店)([^\n]{0,35})", content)
        if not info:
            continue
        schedule, hall, room = info.groups()
        try:
            slots = sessions(schedule, offset, now)
        except ValueError:
            continue
        if not slots:
            continue
        description = " ".join(content[:info.start()].split())[:90]
        if not description:
            continue
        notes = ["請先向主辦單位確認報名、費用與參加資格。"]
        if "贈券兌換地點：尚順購物中心1F服務台" in content:
            notes.append("贈券請至尚順購物中心 1F 服務台（育樂街8號）兌換。")
        if "FB粉絲專頁" in content:
            notes.append("活動細節請看尚順官方 Facebook 最新公告。")
        venue = f"尚順{hall} {room.strip()}".strip()
        indoor = bool(re.search(r"[1-9]F|樓|大廳", room, re.I)) and not re.search("廣場|戶外|露天", room)
        yield {
            "feed": "shang", "id": f"shang-{post['id']}-" + hashlib.sha256(title.encode()).hexdigest()[:12],
            "city": "苗栗", "venue": venue, "address": f"苗栗縣頭份市育樂街{BUILDINGS[hall]}號",
            "title": title, **slots[0], "end": slots[-1]["end"], "sessions": slots,
            "price": "待確認", "cost": "活動費用請洽主辦單位", "age": "依主辦單位公告",
            "setting": "室內" if indoor else "待確認", "inferredSetting": indoor,
            "category": "手作體驗" if re.search("手作|DIY", title, re.I) else "其他活動",
            "description": description, "notes": "".join(notes),
            "url": quote(link, safe=":/%"), "source": "尚順育樂世界", "image": image, "references": [ROOT],
        }


def shang_events(now):
    try:
        request = Request(API, headers={"User-Agent": "KidsExplorer/1.0 (Taiwan family calendar)"})
        with urlopen(request, timeout=15) as response:
            posts = json.loads(response.read(3_000_000))
        if not isinstance(posts, list) or not posts:
            raise ValueError("no posts")
        entries = {e["id"]: e for post in posts for e in parse_post(post, now)}
        return list(entries.values())
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"Shang Shun unavailable: {exc}", file=sys.stderr)
        return None
