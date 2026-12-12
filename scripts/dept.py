"""Discover publicly listed children's events in Far Eastern Big City's 特別企劃."""
import html
import re
import sys
from datetime import date
from http.client import HTTPException
from urllib.parse import quote, unquote
from urllib.request import urlopen

HOST = "https://www.febigcity.com"
LIST = HOST + "/bigcity/Event/" + quote("特別企劃")
TRAFFIC = HOST + "/bigcity/About/Traffic"
PATH = re.compile(r"/bigcity/event/特別企劃/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})", re.I)
KIDS = re.compile("親子|兒童|寶寶|寶貝|幼兒|小小|小朋友|小童|學童|繪本|爬行賽|爬爬賽|學齡")
ACTIVITY = re.compile("比賽|競賽|爬行賽|搬運賽|爬爬賽|運動會|闖關|體驗|課程|工作坊|手作|DIY|"
                      "見面會|故事|特展|表演|遊戲|派對|音樂會|講座|劇場|冬令營|夏令營", re.I)
IMAGE = re.compile(r'https://bc-game\.febigcity\.com/official/ImgUpload/event/[^"<>?#]+', re.I)


def _read(url):
    with urlopen(url, timeout=12) as response:
        if not response.url.startswith(HOST + "/bigcity/"):
            raise ValueError("Unexpected Big City redirect")
        return response.read(2_000_000).decode("utf-8-sig")


def _text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value)).split())


def _links(page):
    # The unfiltered catalogue is mostly product listings and bonus offers.
    if "eventInsideList" not in page:
        raise ValueError("Missing Big City activity list")
    links = {}
    for href, title in re.findall(r'<h4>\s*<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', page, re.S):
        path = unquote(href)
        match = PATH.fullmatch(path)
        title = _text(title)
        if match and KIDS.search(title) and ACTIVITY.search(title):
            links[match[1]] = HOST + quote(path)
    return links


def _fee(amount, body):
    per_person = re.search(r"(?:報名費|活動費用)[:：]\s*每人\s*([\d,]+)\s*元", body)
    value = re.fullmatch(r"(?:NT)?\$?\s*([\d,]+)\s*元?", amount)
    if per_person or value:
        fee = (per_person or value)[1]
        if fee.strip("0,"):
            return "付費", ("每人 " if per_person else "") + "NT$ " + fee
        return "免費", "免費"
    if "免費" in amount or re.search(r"免費(?:入場|參加|體驗)|(?:報名費|活動費用)[:：]\s*免費", body):
        return "免費", "免費"
    return "待確認", amount or "活動頁未載明費用，請向服務台確認。"


def _parse(uid, url, page, now):
    article = page.partition('<article class="article')[2].partition("</article>")[0]
    info = re.search(r'<ul class="eventInfoList">(.*?)</section>', article, re.S)
    title = re.search(r"<h1>(.*?)</h1>", article, re.S)
    if not info or not title:
        raise ValueError("Missing Big City activity details")
    title = _text(title[1])
    if not (KIDS.search(title) and ACTIVITY.search(title)):
        return None
    fields = {field: _text(value) for field, value in re.findall(
        r"<span>活動(地點|費用|日期|時間)[:：]</span>\s*<(?:p|time)>(.*?)</(?:p|time)>", info[1], re.S
    )}
    # Count only explicitly timed, single-day activities. Promotional date
    # windows and lists with multiple sessions require individual verification.
    dates = re.findall(r"\d{4}/\d{2}/\d{2}", fields.get("日期", ""))
    clocks = re.findall(r"(?:[01]\d|2[0-3]):[0-5]\d", fields.get("時間", ""))
    room = fields.get("地點")
    if not dates or dates[0] != dates[-1] or not clocks or not room:
        return None
    day = date.fromisoformat(dates[0].replace("/", "-"))
    if day < now.date() or (day == now.date() and len(clocks) == 2 and clocks[-1] <= now.strftime("%H:%M")):
        return None
    if len(clocks) > 2 or clocks[-1] < clocks[0]:
        return None
    sessions = re.search(r"活動場次[:：]</span>\s*<ul>(.*?)</ul>", info[1], re.S)
    if sessions and sessions[1].count("<li") > 1:
        return None
    clock = "–".join(dict.fromkeys(clocks))
    slot = {"start": day.isoformat(), "end": day.isoformat(), "range": False, "time": clock}
    body = _text(article.partition('class="bbsArticle">')[2].partition("</section>")[0])
    if re.search(r"活動(?:取消|延期)|取消舉辦", body):
        return None
    price, cost = _fee(fields.get("費用", ""), body)
    age = re.search(r"出生日期[:：]?\s*(\d{4}/\d{1,2}/\d{1,2})[～~-](\d{4}/\d{1,2}/\d{1,2})", body)
    age = f"{age[1]} 至 {age[2]} 出生" if age else "依主辦單位公告"
    setting = "戶外" if re.search("戶外|露天", room) else (
        "室內" if re.search("教室|中庭|室內|展演廳|會議室", room) else "待確認"
    )
    image = IMAGE.search(article)
    notes = []
    if "請先登入後報名" in article:
        notes.append("請先登入巨城會員報名，名額以官網為準。")
    if "不開放現場報名及候補" in body:
        notes.append("現場不受理報名或候補。")
    if "寶寶健保卡或寶寶手冊" in body:
        notes.append("依簡訊指定梯次報到，請帶寶寶健保卡或寶寶手冊。"
                     if "報到簡訊" in body else "報到請帶寶寶健保卡或寶寶手冊。")
    if "每位寶寶限6名親友陪同" in body:
        notes.append("每位寶寶最多 6 位親友陪同。")
    description = body.split("▌")[0][:75].strip()
    if "爬行賽" in title and "全程須以爬行" in body:
        description = "小寶寶從起點爬向終點，挑戰限時爬行。親友可以在起點或終點加油，途中不能扶抱寶寶。"
    elif "搬運賽" in title and "獨自搬運指定物" in body:
        description = "寶寶拿著指定物品，自己從起點走到終點。親友可以加油，途中不能伸手協助。"
    category = "手作體驗" if re.search("手作|DIY", title, re.I) else "其他活動"
    return {
        "id": "bigcity-" + uid, "feed": "bigcity", "city": "新竹", "title": title,
        "venue": "遠東巨城購物中心 " + room, "address": "新竹市東區中央路229號",
        **slot, "sessions": [slot], "price": price, "cost": cost, "age": age,
        "setting": setting, "inferredSetting": setting == "室內" and "室內" not in room,
        "description": description or title + "，詳情請參閱主辦單位公告。",
        "notes": "".join(notes) or "出發前請確認名額和報名方式。",
        "category": category, "url": url, "source": "遠東巨城購物中心",
        "references": [TRAFFIC],
        "image": quote(html.unescape(image[0]), safe=":/%._-") if image else "",
    }


def dept_events(now):
    """Return [] for no matches and None when the prior snapshot should be retained."""
    try:
        rows = []
        for uid, url in _links(_read(LIST)).items():
            event = _parse(uid, url, _read(url), now)
            if event:
                rows.append(event)
        return rows
    except (ValueError, OSError, HTTPException) as exc:
        print(f"Big City feed unavailable: {exc}", file=sys.stderr)
        return None
