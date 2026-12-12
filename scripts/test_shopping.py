from datetime import datetime
from unittest import TestCase

from shopping import cards, parse


class ShoppingTests(TestCase):
    def event(self, desc, hour=8):
        card = ("https://www.skm.com.tw/page/151/demo", "台北天母店", "親子手作",
                desc, "2026-11-01~2026-12-27")
        return parse(card, "", "台北市士林區天母東路68號",
                     "https://www.skm.com.tw/branch/4/1151", datetime(2026, 12, 27, hour))

    def test_single_session_not_campaign(self):
        item = self.event("12/27 本店親子手作 9:00–11:00")
        self.assertEqual(item["start"], "2026-12-27")
        self.assertEqual(item["time"], "09:00–11:00")
        self.assertEqual(item["price"], "待確認")
        self.assertIsNone(self.event("12/27 本店親子手作 9:00–11:00", 12))

    def test_unverified(self):
        self.assertEqual(self.event("12/27 本店親子手作 10:30", 12)["time"], "10:30")
        self.assertIsNone(self.event("12/27 外縣市合作課程 10:30"))
        self.assertIsNone(self.event("本店參加體驗 10:30"))
        self.assertIsNone(self.event("12/27 館內手作，時間另行公告"))

    def test_no_offsite_promotion(self):
        promo = ('<a href="https://www.skm.com.tw/page/151/123"><span>台北天母店</span>'
                 '<span class="promotion-category">親子</span><span>2026-12-26~2026-12-27</span>'
                 '<h3>親子美術館手作之旅</h3><p>週末行程</p></a>')
        self.assertEqual(list(cards(promo)), [])
        self.assertEqual(len(list(cards(promo.replace("美術館", "")))), 1)
