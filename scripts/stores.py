"""Discover public IKEA Taiwan branch announcements with explicit family sessions."""
import hashlib
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from html.parser import HTMLParser
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urljoin
from urllib.request import Request, urlopen


BASE = "https://www.ikea.com.tw/zh/store/"
# Each branch's /info page publishes its address. The pickup point uses /index.
BRANCHES = {
    "nei-hu": ("IKEA 內湖店", "台北市內湖區舊宗路一段128號"),
    "taipeicityshop-arena": ("IKEA 台北城市店小巨蛋", "台北市松山區敦化北路100號B1"),
    "tao-yuan": ("IKEA 桃園店", "桃園市中壢區青埔里高鐵站前東路一段1號"),
    "puop/xin-chu": ("IKEA 新竹訂購取貨中心", "新竹縣竹北市三民路149號"),
    "tai-chung": ("IKEA 台中店", "台中市南屯區向上路二段168號"),
}
STATIC = {"index", "info", "facility", "map", "storeguide", "store-feature",
          "ikea-for-business", "ikea-food-and-beverage", "kitchenplan", "HFC", "asis",
          "socialhousing", "sustainability", "methodkitchen"}
IMAGE = re.compile(r"https://www\.ikea\.com\.tw/dairyfarm/tw/(outstandingImages|pageImages)/[\w-]+\.(png|jpe?g|webp)", re.I)
SIGNUP = re.compile(r"https://www\.accupass\.com/event/\d{10,26}")
FAMILY = re.compile(r"親子|兒童|小朋友|孩童|小小店長|幼兒")
CLOCK = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)\s*[–—至~～-]\s*([01]?\d|2[0-3]):([0-5]\d)")


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.links, self.rows, self.title, self.text = {}, {}, "", []
        self.tag = ""
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            attrs = dict(attrs)
            url = attrs.get("href") or ""
            self.links[url] = attrs.get("data-bgimage") or self.links.get(url, "")
        if tag == "tr":
            self.cells = []
        if tag in ("td", "th", "h1"):
            self.tag = tag
            self.values = []

    def handle_data(self, data):
        if self.tag:
            self.values.append(data)
        if 0 < len(data.strip()) < 800:
            self.text.append(data.strip())

    def handle_endtag(self, tag):
        if tag == self.tag:
            value = " ".join("".join(self.values).split())
            if tag == "h1":
                self.title = value
            elif hasattr(self, "cells"):
                self.cells.append(value)
            self.tag = ""
        if tag == "tr" and len(getattr(self, "cells", [])) == 2:
            self.rows[self.cells[0].rstrip("：:")] = self.cells[1]


def discover(page, branch):
    base = BASE + branch + "/"
    found = {}
    for href, poster in page.links.items():
        url = urljoin(base + "index", href).replace("http://www.ikea.com.tw/", "https://www.ikea.com.tw/")
        if not url.startswith(base):
            continue
        slug = url[len(base):]
        if slug in STATIC or not re.fullmatch("[A-Za-z0-9_-]{1,92}", slug):
            continue
        if poster or re.search("activity|event|party|workshop|kids|child|family|xmas|challenge", slug, re.I):
            found[url] = poster if IMAGE.fullmatch(poster) else found.get(url, "")
    return found


def dates_for(text, url):
    # A sale window isn't a set of sessions. Don't recycle undated promotions next year.
    if re.search("[~～至–—-]", text):
        return []
    years = re.findall(r"20\d{2}", text) or re.findall(r"20\d{2}", url.rsplit("/", 1)[1])
    if len(set(years)) != 1:
        return []
    days = []
    for part in re.split("[、,，]", text.strip()):
        match = re.fullmatch(r"\s*(?:20\d\d[/年])?(\d{1,2})[/月](\d{1,2})日?\s*(?:[（(](?:週|周|星期)?([一二三四五六日天])[）)])?\s*", part)
        if not match:
            return []
        try:
            day = date(int(years[0]), int(match[1]), int(match[2]))
        except ValueError:
            return []
        if match[3] and '一二三四五六日'[day.weekday()] != match[3].replace("天", "日"):
            return []
        days.append(day.isoformat())
    return sorted(set(days))


def parse_event(page, branch, url, poster, now):
    rows = page.rows
    if not page.title or not FAMILY.search(page.title + " ".join(rows.values())):
        return None
    days = dates_for(rows.get("活動日期", ""), url)
    slots = [v for k,v in rows.items() if re.fullmatch(r"第[一二三四五六七八九十\d]+(?:梯次|場次|場)", k)]
    periods = set()
    for value in slots or [rows.get("活動時間", "")]:
        if m := CLOCK.match(value):
            begin, finish = f"{int(m[1]):02d}:{m[2]}", f"{int(m[3]):02d}:{m[4]}"
            if begin < finish:
                periods.add((begin, finish))
    sessions = [{"start": d, "end": d, "time": f"{a}–{b}", "range": False}
                for d in days for a, b in sorted(periods)
                if (d, b) > (now.date().isoformat(), now.strftime("%H:%M"))]
    if not sessions:
        return None
    cost = (rows.get("報名費用") or rows.get("活動費用") or rows.get("費用") or "費用請洽門市")[:96]
    price = "待確認"
    if re.search(r"\$\s*[1-9]|[1-9][\d,]*\s*元", cost):
        price = "付費"
    elif re.fullmatch(r"(?:免費(?:參加|報名)?|免收費|免報名費|\$?0元?)", cost):
        price = "免費"
    venue, address = BRANCHES[branch]
    age = rows.get("參加年齡") or rows.get("年齡限制") or "年齡限制請查活動頁"
    notes = "請先向門市確認場次、報名資格及剩餘名額。"
    description = rows.get("活動內容") or rows.get("挑戰內容") or page.title
    if "親子組" in rows.get("組隊方式", "") and "體能大作戰" in page.title:
        age = "親子組年齡限制請先向主辦確認"
        if any("兒童限6歲以上12歲以下" in t for t in page.text) and "18歲以下" in rows["組隊方式"]:
            notes = "官網場次表寫 6–18 歲，注意事項寫 6–12 歲。每隊 6 人，請先確認年齡和集合地點。活動包含負重搬運及折返跑，請留意孩子的體力。"
        description = "和孩子組隊完成跑步與趣味闖關，帶著玩偶隊友一起挑戰跳繩接力、推車補貨等任務。"
    refs = [BASE + branch + ("/index" if branch.startswith("puop") else "/info")]
    refs.extend(u for u in page.links if SIGNUP.fullmatch(u))
    outside = bool(re.search("戶外|室外|露天|屋頂", page.title + rows.get("活動地點", "")))
    return {
        "id": "ikea-" + hashlib.sha256((url + days[0]).encode()).hexdigest()[:20], "feed": "ikea",
        "title": page.title[:95], "city": address[:2], "venue": venue, "address": address,
        "start": sessions[0]["start"], "end": sessions[-1]["end"], "time": sessions[0]["time"],
        "range": False, "sessions": sessions, "price": price, "cost": cost, "references": refs,
        "setting": "戶外" if outside else "室內", "inferredSetting": True,
        "category": "手作體驗" if re.search("手作|DIY|工作坊", page.title) else "其他活動",
        "description": description[:124], "age": age[:70], "notes": notes, "url": url,
        "source": "IKEA 台灣", "image": poster if IMAGE.fullmatch(poster) else "",
    }


def read(url):
    req = Request(url, headers={"User-Agent": "KidsExplorer/1.0 (Taiwan family calendar)"})
    with urlopen(req, timeout=12) as response:
        return Page(response.read(2_000_000).decode("utf8", errors="replace"))


def store_events(now):
    """One failed branch must not erase previously discovered events."""
    def branch_events(branch):
        url = BASE + branch + "/index"
        page = read(url)
        if not page.links or not page.title:
            raise ValueError("Missing IKEA store page")
        events = []
        for link, image in list(discover(page, branch).items())[:10]:
            try:
                event = parse_event(read(link), branch, link, image, now)
            except HTTPError as exc:
                # Branch home pages occasionally retain archived promotional URLs.
                if exc.code in (404, 410):
                    continue
                raise
            if event:
                events.append(event)
        return events
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            return [event for batch in pool.map(branch_events, BRANCHES) for event in batch]
    except (HTTPException, OSError, ValueError) as exc:
        print(f"IKEA announcements unavailable: {exc}", file=sys.stderr)
        return None
