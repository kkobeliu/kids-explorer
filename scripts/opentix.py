"""Read public OPENTIX event metadata. Enrichment is optional for the feed."""

import html
import json
import re
from http.client import HTTPException
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _excerpt(text):
    """Limit the quotation to one short program excerpt without sales metadata."""
    text = html.unescape(html.unescape(text))
    # Some pages preface the story with a starred promotional banner.
    if text.count("★") >= 2:
        story = text.rsplit("★", 1)[-1].strip()
        if len(story) >= 40 and not story.startswith("【"):
            text = story
    text = re.sub(r"[\U0001f000-\U0001faff\ufe0f★☆✨♫♪▌❄]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^[＊*]?提醒您[：:].{1,90}?[！。](?=.{20})", "", text)
    text = re.sub(r"^\d{4}.{0,24}全新創作《[^》]+》\s*", "", text)
    text = re.sub(r"^(?:故事大綱|節目介紹|劇情簡介|演出介紹)[：: ]*", "", text)
    text = re.sub(r"^.{0,20}必看[^！]{0,40}！(?=.{25})", "", text)
    if "課程說明：" in text:
        text = text.split("課程說明：", 1)[1]
    text = re.split(r"※|https?://|早鳥優惠|演出團隊|購票方式|折扣方案", text, 1)[0].strip()
    if len(text) < 10:
        return ""
    # End at a sentence or clause boundary when possible.
    for boundary in re.finditer("[。！？；](?!》)」?", text[:70]):
        if boundary.end() >= 20:
            return text[:boundary.end()].replace("；", "…")
    if len(text) <= 70:
        return re.sub(r"[，、；]$", "…", text)
    comma = text.rfind("，", 30, 69)
    return text[:comma if comma > 0 else 69].rstrip() + "…"


def _details(page):
    # The server provides one JSON-LD Event per session. Some descriptions
    # contain literal line breaks inside JSON strings, hence strict=False.
    sessions = []
    for block in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S):
        try:
            data = json.loads(block, strict=False)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "Event":
            sessions.append(data)
    if not sessions:
        return {}
    result = {}
    body = page.partition("<body")[2].partition("<script")[0]
    body = " ".join(html.unescape(re.sub(r"<[^>]*>", "", body)).split())
    # Prefer a marked story summary over advertising in the short preview.
    text = sessions[0].get("description") or ""
    intro = re.search(r"(?:【故事大綱】|故事大綱[：:]?|◆\s*演\s*出\s*介\s*紹\s*◆|"
                      r"✦\s*給孩子們的第一場音樂會\s*✦)\s*(.{30,300})", body)
    if intro and re.search(r"LINE|故事大綱|演出介紹|好友優惠", text, re.I):
        text = intro[1]
    description = _excerpt(text)
    if re.search(r"優惠碼|LINE好友|早鳥|請到LINE|好友優惠", description, re.I):
        description = ""
    if description:
        result["description"] = description
    image = sessions[0].get("image") or ""
    if re.fullmatch(r"https://s3\.resource\.opentix\.life/upload/program/[A-Za-z0-9._/-]+", image):
        result["image"] = image

    age = re.search(r"分級：\s*([^<>]{1,60}?)\s+主辦：", body)
    if age:
        result["age"] = age[1].removeprefix("建議年齡").strip()
    if result.get("age", "普遍級") == "普遍級":
        recommended = re.search(r"本節目建議\s*(\d{1,2}\s*歲以上)", body)
        if recommended:
            result["age"] = recommended[1].replace(" ", "")

    notes = []
    if re.search(r"一人一[票券]", body):
        notes.append("一人一票")
    doors = re.search(r"(?:演出|開演)前\s*(\d{1,3})\s*分鐘開放入場", body)
    if doors:
        notes.append(f"開演前 {doors[1]} 分鐘開放入場")
    if notes:
        result["notes"] = "，".join(notes) + "。"
    result["soldOut"] = [s["startDate"][:16] for s in sessions if s.get("startDate")
                         and (s.get("offers") or {}).get("availability") == "SoldOut"]

    # Never interpret the Ministry's onSales flag as proof of a ticket fee.
    offers = [session.get("offers") or {} for session in sessions]
    if all(offer.get("priceCurrency") == "TWD"
           and isinstance(offer.get("lowPrice"), int)
           and isinstance(offer.get("highPrice"), int)
           and 0 <= offer["lowPrice"] <= offer["highPrice"] for offer in offers):
        low = min(offer["lowPrice"] for offer in offers)
        high = max(offer["highPrice"] for offer in offers)
        if low > 0:
            prices = str(low) if low == high else f"{low}～{high}"
            result.update(price="付費", cost=f"NT$ {prices}（依場次與票種而定）")
        elif high > 0:
            result.update(price="付費", cost=f"含付費票種，最高 NT$ {high}，票價與資格依場次而定")
        elif "免費索票" in body:
            result.update(price="免費", cost="免費，需事先索票")
    return result


def fetch_details(url: str) -> dict:
    """Use only an exact program ID on the canonical OPENTIX HTTPS host."""
    if not isinstance(url, str):
        return {}
    match = re.fullmatch(r"https://www\.opentix\.life/(?:program|event)/([0-9]{1,24})/?", url)
    if not match:
        return {}
    request = Request(f"https://www.opentix.life/event/{match[1]}",
                      headers={"User-Agent": "KidsExplorer/1.0 (+Taiwan family event directory)"})
    try:
        with build_opener(_NoRedirect()).open(request, timeout=12) as response:
            page = response.read(3_000_001)
        if len(page) <= 3_000_000:
            return _details(page.decode("utf-8"))
    except (OSError, HTTPException, ValueError, TypeError, AttributeError, RecursionError):
        pass
    return {}
