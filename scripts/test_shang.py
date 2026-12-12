import unittest
from datetime import datetime, date
from shang import ROOT, parse_post, sessions

NOW = datetime(2026, 12, 12, 16, 0)
ANCHOR = date(2026, 11, 27)


class ShangTest(unittest.TestCase):
    def test_expired_and_gaps(self):
        slots = sessions("12月份每週六下午14:00-16:00\n12/5(六)、12/12(六)、12/19(六)、12/26(六)", ANCHOR, NOW)
        self.assertEqual([s["start"] for s in slots], ["2026-12-19", "2026-12-26"])
        self.assertEqual(slots[0]["time"], "14:00–16:00")
        self.assertFalse(slots[0]["range"])

    def test_range(self):
        slots = sessions("12/1(二)~12/27(日)", ANCHOR, NOW)
        self.assertEqual(slots, [{"start":"2026-12-01", "end":"2026-12-27", "range": True, "time":"時段待確認"}])
        self.assertFalse(sessions("12/1(二)~12/27(日)", ANCHOR, datetime(2027,1,1)))
        self.assertFalse(sessions("12/12(四)", ANCHOR, NOW))

    def test_new_year(self):
        self.assertEqual(sessions("12/31~1/1", ANCHOR, NOW)[0]["end"], "2027-01-01")

    def test_building(self):
        post = {"id":3, "link": ROOT + "news/", "content": {"rendered":
            "<p>2026/11/27~2026/12/27</p>｜滿額禮｜兌換活動｜親子樂｜<p>一起玩</p>活動時間：12/19(六)<br>活動地點：購物中心1F"}}
        entries = list(parse_post(post, NOW))
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["address"], "苗栗縣頭份市育樂街8號")
        self.assertEqual(entries[0]["price"], "待確認")
        self.assertFalse(list(parse_post(dict(post, link="https://example.com/"), NOW)))
