"""Build a Taiwan-local snapshot from cultural, zoo and retail event calendars."""
import argparse
import hashlib
import html
import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.client import HTTPException
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote, urljoin, urlsplit
from zoneinfo import ZoneInfo

from opentix import fetch_details
from outdoors import zoo_events
from dept import dept_events
from malls import mall_events
from shang import shang_events
from shopping import shopping_events
from stores import store_events
from validate import check_row

RETAIL_FEEDS = {
    "bigcity": dept_events, "taimall": mall_events, "shang": shang_events,
    "skm": shopping_events, "ikea": store_events,
}

OUTPUT = Path(__file__).resolve().parents[1] / "site" / "data" / "events.json"
TZ = ZoneInfo("Asia/Taipei")
API = "https://cloud.culture.tw/frontsite/trans/SearchShowAction.do?method=doFindTypeJ&category="
DETAIL = "https://cloud.culture.tw/frontsite/inquiry/eventInquiryAction.do?method=showEventDetail&uid="
# Family, exhibitions, lectures, workshops, music, theater, other activities.
FEEDS = (4, 6, 7, 19, 1, 2, 15)
# iCulture splits this single exhibition on New Year's Eve and assigns the
# main museum's address to both records. The organizer lists the Taipei branch.
STAMP_EXHIBIT = "6a28645126b3243414ccd0af"
STAMP_IDS = {STAMP_EXHIBIT, "6a28645126b3243414ccd0b0"}
POSTAL_MUSEUM = "https://museum.post.gov.tw/post/Postal_Museum/museum/"
OPENTIX = re.compile(r"https://www\.opentix\.life/(?:program|event)/[0-9]{1,24}/?")
CITY = re.compile(r"^(?:台灣\s*)?(?:\d{3,6}\s*)?(台北市|桃園市|新竹[縣市]|苗栗縣|台中市)")
FAMILY_TITLE = re.compile(
    r"親子|兒童|幼兒|寶寶|幼童|童話|繪本|小朋友|童樂|學童|小學生|少兒|故事樹|說故事|"
    r"故事屋|故事時間|故事劇|夏令營|冬令營|孩子們|小小探索|小小職人|小小科學|小小藝術"
)
FAMILY_CONTENT = re.compile(
    r"親子互動|親子共讀|親子藝文|小朋友一起|兒童館|兒童互動|兒童遊戲|兒童戲劇|兒童劇|"
    r"學童體驗|親子同樂|適合親子|親子共遊|讓兒童|全齡共融|小朋友參加|適合兒童"
)


def download(feed):
    req = Request(API + str(feed), headers={"User-Agent": "KidsExplorer/1.0 (Taiwan family calendar)"})
    for attempt in range(2):
        try:
            with urlopen(req, timeout=25) as response:
                data = json.loads(response.read(24_000_000))
            if isinstance(data, list) and (not data or any(
                isinstance(row, dict) and row.get("UID") and row.get("showInfo") for row in data
            )):
                return data
            raise ValueError("not an event feed")
        except (OSError, HTTPException, ValueError) as exc:
            if attempt:
                print(f"iCulture category {feed} unavailable: {exc}", file=sys.stderr)
                return None
            time.sleep(2)


def clean(value):
    if not isinstance(value, str):
        return ""
    value = re.sub(r"<[^>]*>", " ", html.unescape(value))
    return " ".join(value.replace("\u200b", "").split())


def city_of(address):
    address = address.replace("臺", "台")
    if match := CITY.match(address):
        return match[1][:2]
    # Some local publishers omit county names. Avoid ambiguous names such as 東區.
    if address.startswith(("竹南鎮", "頭份市", "銅鑼鄉", "苗栗市")):
        return "苗栗"
    if address.startswith(("竹北市", "竹東鎮", "新埔鎮")):
        return "新竹"
    if address.startswith(("信義區松", "松山區", "大安區和平東路", "文山區", "內湖區", "士林區")):
        return "台北"
    return ""


def setting_of(venue, title):
    if re.search("室內外|室內及戶外|室內與戶外", venue + title):
        return "室內外", False
    if re.search("戶外|露天|室外", venue):
        return "戶外", False
    if re.search("音樂廳|演奏廳|歌劇院|中山堂|劇場|劇院|表演廳|演藝廳|展演廳|"
                 "演出廳|視聽室|多功能廳|影城|電影院|教室|圖書館|展覽室|博物館|"
                 "文化館|美術館|藝文中心|排練室|室內樂集|文化廳|閱覽室|書店|書房|社區活動中心", venue):
        return "室內", True
    if re.search("戶外|露天|室外|健行|賞螢", title) or re.search("草坪|公園$|森林步道|廣場$|農場$", venue):
        return "戶外", True
    return "待確認", False


def category_of(kind, title):
    if re.search("科博館|科學|太空|天文|實驗課", title):
        return "科學探索"
    if re.search("生態|自然觀察|昆蟲|賞鳥|賞螢|森林探索", title):
        return "自然探索"
    if re.search("書展|說故事|故事時間|故事屋|故事樹|讀書會|共讀", title):
        return "故事閱讀"
    if kind == "6" or re.search("特展|展覽|常設展", title):
        return "親子展覽"
    if kind == "19" or re.search("手作|DIY|親子共創|工作坊|體驗課|手工|工藝", title, re.I):
        return "手作體驗"
    if re.search("戶外|健行|踏青|路跑|野餐", title):
        return "戶外遊玩"
    if kind in {"1", "2", "3"} or re.search("劇|演出|音樂會|表演|布袋戲|交響樂", title):
        return "劇場表演"
    if "繪本" in title:
        return "故事閱讀"
    return "其他活動"


def session_of(show, now):
    start = datetime.fromisoformat(show["time"].replace("/", "-"))
    end = datetime.fromisoformat((show.get("endTime") or show["time"]).replace("/", "-"))
    # These are local civil times in Taiwan, without an offset in iCulture.
    if end < start or end.date() < now.date():
        return None
    if end.date() == now.date() and end > start and end.time() != datetime.min.time() and end.time() <= now.time():
        return None
    begin, finish = start.strftime("%H:%M"), end.strftime("%H:%M")
    clock = begin if begin != "00:00" else "時段待確認"
    if begin != finish and "00:00" not in (begin, finish):
        clock += "–" + finish
    return {"start": start.date().isoformat(), "end": end.date().isoformat(),
            "time": clock, "range": start.date() != end.date()}


def pricing(show, info, is_opentix):
    if info.get("price"):
        return info["price"], info["cost"]
    text = re.split(r"https?://", clean(show.get("price")))[0].rstrip("：:， ")
    if re.fullmatch(r"\d+(、\d+)+", text):
        return "付費", "NT$ " + text
    amount = re.search(r"(?:NT\$|\$)\s*[1-9]|[1-9][\d,]*\s*元", text)
    if amount:
        return "付費", text[:100]
    if "免費" in text or show.get("onSales") == "N":
        return "免費", text[:100] or "免費"
    # onSales=Y also covers free tickets. An OPENTIX link alone cannot prove a fee.
    if not is_opentix and show.get("onSales") == "Y":
        return "付費", text[:100] or "費用依主辦單位公告"
    return "待確認", text[:100] or "票價請查詢活動頁面"


def excerpt(description):
    description = re.split("故事大綱[：:]|展覽亮點", description, maxsplit=1)[-1]
    text = re.split(r"https?://|報名網址|聯絡電話", description)[0].strip()
    text = re.split(r"-{3,}|｜招生班別｜", text)[0].strip()
    if len(text) <= 80:
        return text
    cut = max(text.rfind(mark, 30, 79) for mark in "。！？")
    if cut != -1:
        return text[:cut+1]
    comma = text.rfind("，", 36, 79)
    return text[:comma if comma > 0 else 79].rstrip("、 ") + "…"


def culture_image(value):
    """Only accept first-party program uploads. Exclude default iCulture artwork."""
    if not isinstance(value, str) or len(value) > 2048:
        return ""
    try:
        parsed = urlsplit(urljoin("https://cloud.culture.tw/", html.unescape(value.strip())))
    except ValueError:
        return ""
    if parsed.netloc != "cloud.culture.tw" or parsed.scheme != "https":
        return ""
    if not re.fullmatch(r"/e_new_upload/(?:cms/image|task|signinImage)/[\w ./()%-]+\.(?:jpe?g|png|webp)", parsed.path, re.I):
        return ""
    if ".." in parsed.path or re.search(r"%2[eEfF]", parsed.path):
        return ""
    return "https://cloud.culture.tw" + quote(parsed.path, safe="/%")


def page_image(page):
    for tag in re.findall(r"<meta\b[^>]*>", page, re.I):
        if not re.search(r"""property\s*=\s*["']og:image["']""", tag, re.I):
            continue
        match = re.search(r"""content\s*=\s*["']([^"']+)["']""", tag, re.I)
        if match:
            return culture_image(match[1])
    return ""


def detail_for(uid):
    """Occasionally iCulture leaves the summary empty in JSON but not in HTML."""
    try:
        with urlopen(DETAIL + uid, timeout=12) as response:
            page = response.read(1_500_000).decode("utf-8")
        found = re.search(r'class="about-show">([\s\S]*?)</div>', page)
        return {"description": excerpt(clean(found[1])) if found else "", "image":page_image(page)}
    except (OSError, HTTPException, ValueError):
        pass
    return {}


def collect(feeds, now):
    groups = {}
    for feed, rows in feeds.items():
        for row in rows or []:
            if not isinstance(row, dict) or not isinstance(row.get("showInfo"), list):
                continue
            uid, title = clean(row.get("UID")), clean(row.get("title"))
            kind = str(row.get("category") or "")
            description = clean(row.get("descriptionFilterHtml"))
            if not title or not re.fullmatch("[a-zA-Z0-9_-]{1,80}", uid):
                continue
            # The parenting endpoint also includes submissions for general audiences.
            if not (kind == "4" or FAMILY_TITLE.search(title) or FAMILY_CONTENT.search(description)
                    or (feed == 4 and "科博館" in title)):
                continue
            for show in row["showInfo"]:
                if not isinstance(show, dict):
                    continue
                address = clean(show.get("location"))
                city = city_of(address)
                if not city:
                    continue
                try:
                    slot = session_of(show, now)
                except (KeyError, ValueError, AttributeError, TypeError):
                    continue
                if not slot:
                    continue
                venue = clean(show.get("locationName"))
                if venue.endswith("=") or not venue:
                    unit = clean(row.get("showUnit")).removeprefix("(中華民國)")
                    venue = unit if unit and unit in title else address
                    if room := re.search(r"在([\u4e00-\u9fff]{2,4}社區活動中心\d樓)", description):
                        venue = room[1]
                if "陶瓷博物館" in description and "陶瓷農創園區" in venue:
                    venue += " 苗栗陶瓷博物館"
                if title.startswith("科博館") and "科學博物館" not in venue:
                    venue = "國立自然科學博物館 " + venue
                    address = re.sub(r"^臺中市\d+\s*臺中市", "臺中市", address)
                if uid in STAMP_IDS:
                    uid = STAMP_EXHIBIT
                    venue = "郵政博物館臺北館特展室"
                    address = "臺北市中正區忠孝西路1段114號2樓"
                key = (uid, city, address, venue)
                link = next((v for v in (row.get("sourceWebPromote"), row.get("webSales"))
                             if isinstance(v, str) and OPENTIX.fullmatch(v)), "")
                group = groups.setdefault(key, {
                    "feed": feed, "title": title, "description": description,
                    "kind": kind, "link": link, "slots": {},
                    "image": culture_image(row.get("imageUrl")),
                })
                group["slots"][(slot["start"], slot["time"], slot["end"])] = (slot, show)
    return groups


def build(groups, details):
    events = []
    for key, group in groups.items():
        uid, city, address, venue = key
        info = details.get(group["link"] or uid, {})
        title, kind = group["title"], group["kind"]
        slots = group["slots"]
        sessions = [slots[k][0] for k in sorted(slots)]
        if uid == STAMP_EXHIBIT:
            sessions = [dict(sessions[0], end=sessions[-1]["end"])]
        first = sessions[0]
        category = category_of(kind, title)
        if category == "其他活動" and kind == "4" and (
                group["link"] or re.search("演藝廳|劇場|音樂廳", venue)):
            category = "劇場表演"
        price, cost = pricing(slots[min(slots)][1], info, bool(group["link"]))
        setting, inferred = setting_of(venue, title)
        description = excerpt(group["description"])
        if group["link"] or not description:
            description = info.get("description") or description
        notes = [info["notes"]] if info.get("notes") else []
        sold = [slot for slot in sessions
                if slot["start"] + "T" + slot["time"][:5] in info.get("soldOut", ())]
        if sold:
            status = "此場館的場次" if len(sold) == len(sessions) else "部分場次"
            notes.append(status + "在更新時已售完，請留意釋票。")
        if first["range"]:
            if kind == "6":
                notes.append("展期內可能有休館日，出發前請確認開館時間。")
            else:
                notes.append("日期為活動期間，非每日舉辦，請先確認場次與預約方式。")
        elif group["link"]:
            notes.append("請先確認剩餘票券及兒童入場規定。")
        else:
            notes.append("請先確認報名方式與名額。")
        if setting in ("戶外", "室內外"):
            notes.append("遇雨請留意主辦單位公告。")
        if "凡持好客劇場入場券" in group["description"]:
            notes.append("VR 體驗需出示好客劇場入場券。")
        extra = {}
        if uid in {"65eaa9c931bef923aa07d72e", "5b3dd544aaa378d7ca9a2e9a"}:
            # The long-running museum listings predate a tariff change.
            cost = "需展示場門票或有效入館憑證，優待資格依科博館最新公告。"
            notes = ["週一通常休館，遇國定假日或補假請查開館公告。"]
            extra.update(days=[0, 2, 3, 4, 5, 6], references=["https://www.nmns.edu.tw/ch/visit/ticket/"])
        if uid == STAMP_EXHIBIT:
            price = cost = "免費"
            description = "跟著格林童話和安徒生的故事走進郵票世界，從繪本、立體書和各國郵票找出熟悉的童話角色。"
            notes = ["週一休館，16:30 停止入場。展場在臺北車站附近的臺北館。"]
            extra.update(days=[0, 2, 3, 4, 5, 6], source="郵政博物館臺北館",
                         url=POSTAL_MUSEUM + "index.jsp?ID=131&control_type=page&MA_Id=563F2F50-33AC-49B6-B34E-A93E019D3932",
                         references=[POSTAL_MUSEUM + "north/map.jsp"])
        if fee := re.search(r"個人班 [^元]{1,18}元.{1,12}團體班 [^元]{1,18}元", group["description"]):
            cost = re.sub(r"\s*❷\s*", "，", fee[0]) + "，單堂費用請另洽主辦。"
        events.append({
            "id": "moc-" + hashlib.sha256("|".join(key).encode()).hexdigest()[:20],
            "feed": group["feed"], "title": title, "city": city, "venue": venue, "address": address,
            "start": first["start"], "end": max(s["end"] for s in sessions), "time": first["time"],
            "range": first["range"], "sessions": sessions, "price": price, "cost": cost,
            "setting": setting, "inferredSetting": inferred, "category": category,
            "description": description or f"{title}在{venue}舉辦，詳細內容請參閱活動頁面。",
            "age": info.get("age", "依主辦單位公告"), "notes": "".join(notes),
            "url": group["link"] or DETAIL + uid,
            "source": "OPENTIX 兩廳院文化生活" if group["link"] else "文化部 iCulture",
            "image": info.get("image") or group.get("image", ""),
            **extra,
        })
    return events


def retail_events(name, loader, now):
    """Isolate failures in an individual retailer's publication format."""
    try:
        rows = loader(now)
        if rows is None:
            return None
        for row in rows:
            check_row(row, scheduled=True)
            if row["feed"] != name or city_of(row["address"]) != row["city"]:
                raise ValueError("inconsistent source or address")
            row["retail"] = True
        print(f"{name}: {len(rows)} retail events")
        return rows
    except (OSError, HTTPException, LookupError, ValueError, TypeError, AttributeError) as exc:
        print(f"{name} unavailable: {exc}", file=sys.stderr)
        return None


def recover(events, missing, checked, backups, now):
    """Use the most recently verified copy of each missing feed, including empty results."""
    known = {e["id"] for e in events}
    today = now.date().isoformat()
    stale = []
    for feed in missing:
        def stamp(snapshot):
            default = "" if feed in snapshot.get("unavailableFeeds", ()) else snapshot.get("updatedAt", "")
            return snapshot.get("retailCheckedAt", {}).get(feed, default)
        backup = max(backups, key=stamp, default={})
        last = stamp(backup)
        if feed in RETAIL_FEEDS and last:
            checked[feed] = last
        if feed not in RETAIL_FEEDS or not last.startswith(today + "T"):
            stale.append(feed)
        for event in backup.get("events", ()):
            if event.get("feed") == feed and event["id"] not in known and event["end"] >= today:
                events.append(event)
                known.add(event["id"])
    return stale


def refresh(output=OUTPUT, previous=None):
    now = datetime.now(TZ).replace(microsecond=0)
    with ThreadPoolExecutor(max_workers=3) as pool:
        feeds = dict(zip(FEEDS, pool.map(download, FEEDS)))
    missing = [feed for feed, rows in feeds.items() if rows is None]
    groups = collect(feeds, now)
    if not groups:
        raise SystemExit("No valid events returned. Keeping the last snapshot.")
    links = sorted({group["link"] for group in groups.values() if group["link"]})
    with ThreadPoolExecutor(max_workers=6) as sources, ThreadPoolExecutor(max_workers=3) as pool:
        zoo_future = sources.submit(zoo_events, now)
        retail = {name: sources.submit(retail_events, name, fn, now) for name, fn in RETAIL_FEEDS.items()}
        details = dict(zip(links, pool.map(fetch_details, links)))
        lookups = sorted({key[0] for key, g in groups.items()
                          if not g["link"] and (not g["image"] or not g["description"])})
        details.update(zip(lookups, pool.map(detail_for, lookups)))
    events = build(groups, details)
    checked = {}
    for source, future in {"zoo": zoo_future, **retail}.items():
        rows = future.result()
        if rows is None:
            missing.append(source)
        else:
            events.extend(rows)
            if source in RETAIL_FEEDS:
                checked[source] = now.isoformat()
    if missing:
        backups = [json.loads(path.read_text(encoding="utf-8"))
                   for path in (previous, output) if path and path.exists()]
        missing = recover(events, missing, checked, backups, now)
    save(output, events, now, missing, checked)
    print(f'OPENTIX details received for {sum(bool(details[url]) for url in links)}/{len(links)} programs.')


def save(output, events, now, missing, checked):
    events.sort(key=lambda event: (event["start"], event["time"], event["id"]))
    snapshot = {"updatedAt": now.isoformat(), "unavailableFeeds": missing,
                "retailCheckedAt": dict(sorted(checked.items())), "events": events}
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(".tmp")
    tmp.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(output)
    print(f'{len(events)} events. {dict(Counter(e["city"] for e in events))}')


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--previous", type=Path, help="last successfully published feed")
    refresh(previous=parser.parse_args().previous)
