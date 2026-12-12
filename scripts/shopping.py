"""Public 新光三越 parenting cards. Campaign dates alone are not event dates."""
import hashlib
import html
from datetime import date
from http.client import HTTPException
import re
import sys
from urllib.request import Request, urlopen

BASE = "https://www.skm.com.tw"
INDEX = BASE + "/page_list/0/course?category_id=11&page=1"
CITY = r"台北|桃園|新竹|苗栗|台中"
SKIP = re.compile("展覽|美術館|特展|博物館|故事展|卡友禮|集點|折扣|旅遊|贈品|特賣|預購|購票|滿額|優惠|搶購")
FAMILY = re.compile("故事|手作|兒童劇|繪本|見面會|爬行|小小|工作坊|體驗|派對|DIY", re.I)


def get(url):
    with urlopen(Request(url, headers={"User-Agent": "KidsExplorer/1.0 (Taiwan family calendar)"}),
                 timeout=12) as response:
        return response.read(2_000_000).decode("utf-8")


def cards(page):
    for link in re.findall(r'<a\s[^>]*>.*?</a>', page, re.S):
        if not re.search(r'class="promotion-category[^"]*">\s*親子\s*</', link):
            continue
        url = re.search(r' href="(https://www\.skm\.com\.tw/page/\d+/[\w-]+)(?:\?[^"]*)?"', link)
        spans = re.findall(r'<span[^>]*>([^<]+)</span>', link)
        text = re.findall(r'<(?:h3|p)\b[^>]*>([^<]+)</(?:h3|p)>', link)
        if not url or len(spans) != 3 or len(text) != 2:
            continue
        shop = spans[0].strip().replace("臺", "台")
        title, desc = [html.unescape(s).strip() for s in text]
        if not re.match(CITY, shop) or SKIP.search(title) or not FAMILY.search(title):
            continue
        yield url[1], shop, title, desc, spans[2].strip()


def parse(card, detail, address, branch, now):
    url, shop, title, desc, period = card
    poster = re.search(r'<meta property="og:image"\s+content="(https://img\.skmbuy\.com\.tw/[^"]+)"', detail)
    image = poster[1] if poster else ""
    first, last = map(date.fromisoformat, period.split("~"))
    day = last
    notes = "請先向分店確認報名、樓層、費用及年齡限制。"
    # Only the poster, not the site's generic JSON-LD offer, identifies these sessions.
    # Check dates and exact poster before using facts manually transcribed from it.
    if (url.endswith("/151/202611111001") and last == date(2026, 12, 27)
            and image.endswith("/e182598b-f58b-4e4b-9ae4-ce48b0079f05.jpg.webp")):
        clock = "14:00–15:00"
        desc = "和 Miss Kay 聽英文繪本，從故事找線索，猜猜誰偷走了蛋糕，再一起玩著色遊戲。"
    elif (url.endswith("/151/202612080049") and last == date(2026, 12, 25)
          and image.endswith("/c393a09d-e7b0-436b-b237-c52e48704325.jpg.webp")):
        clock = "16:00"
        desc = "帶孩子到遊戲愛樂園參加聖誕交換禮物派對。"
        notes = "12/24、12/25 穿著指定聖誕萌獸襪可免費入園。請先確認參加資格、禮物規格及派對費用。"
        shop += "・遊戲愛樂園"
    else:
        # Accept only clearly dated activities held in this store, not offsite partnerships.
        if not re.search(re.escape(shop) + r"|本店|館內|[AB]館\d+F", desc):
            return None
        dates = re.findall(r"(?<!\d)(\d{1,2})[/月](\d{1,2})(?!\d)", desc)
        if dates and (len(dates) != 1 or tuple(map(int, dates[0])) != (last.month, last.day)):
            return None
        if first != last and not dates:
            return None
        clocks = re.findall(r"(?<!\d)((?:[01]?\d|2[0-3]):[0-5]\d)", desc)
        if len(clocks) == 1:
            clock = clocks[0].zfill(5)
        elif len(clocks) == 2 and re.search(r"\d:\d\d\s*[-–~～至]\s*\d{1,2}:", desc):
            begin, finish = [t.zfill(5) for t in clocks]
            if finish <= begin:
                return None
            clock = begin + "–" + finish
        else:
            return None
    if day < now.date() or (day == now.date() and "–" in clock and clock[-5:] <= now.strftime("%H:%M")):
        return None
    slot = dict(start=day.isoformat(), end=day.isoformat(), time=clock, range=False)
    category = ("故事閱讀" if re.search("繪本|故事", title) else
                "手作體驗" if re.search("手作|DIY", title, re.I) else "其他活動")
    setting = "戶外" if re.search("戶外|廣場|露天", desc) else "室內"
    return dict(id="skm-" + hashlib.sha256(url.encode()).hexdigest()[:20], feed="skm",
                title=title, city=shop[:2], venue="新光三越" + shop, address=address,
                **slot, sessions=[slot], price="待確認", cost="活動費用請洽分店，入場優惠另計。",
                setting=setting, inferredSetting=True, category=category, description=desc[:120],
                notes=notes, age="依主辦單位公告", url=url, source="新光三越", image=image,
                references=[branch])


def shopping_events(now):
    try:
        page = get(INDEX)
        if "promotion-category" not in page:
            raise ValueError("SKM cards not found")
        branches, events = {}, {}
        for card in list(cards(page))[:15]:
            url, shop, *_ = card
            detail = get(url)
            link = re.search(r'href="(https://www\.skm\.com\.tw/branch/\d+/\d+)">分店資訊', detail)
            if not link or shop not in detail:
                continue
            branch = link[1]
            if branch not in branches:
                info = get(branch).replace("臺", "台")
                address = re.search(r'icon-location"></i>\s*<p>\d*(' + shop[:2] + r'[縣市][^<]{2,65}號)', info)
                branches[branch] = address[1] if address and shop in info else ""
            if branches[branch]:
                event = parse(card, detail, branches[branch], branch, now)
                if event:
                    events[event["id"]] = event
        return list(events.values())
    except (OSError, HTTPException, ValueError) as exc:
        print(f"SKM unavailable: {exc}", file=sys.stderr)
        return None
