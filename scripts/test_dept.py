import unittest
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import dept

NOW = datetime(2027, 1, 5, 8, tzinfo=ZoneInfo("Asia/Taipei"))
ITEM = '/bigcity/event/特別企劃/abc12345-1234-1234-abcd-123456789abc'
INDEX = f"""<ul class="eventInsideList jscroll">
    <h4><a href="{ITEM}">親子手作課程</a></h4>
    <h4><a href="https://example.org/external">兒童體驗</a></h4>
    <h4><a href="{ITEM.replace('abc1','abc2')}">百貨會員贈品抽獎</a></h4>
    <h4><a href="{ITEM.replace('abc1','abc3')}">兒童餐特價</a></h4>
</ul>"""
DETAIL = """<article class="article "><h1>親子手作課程</h1>
<figure><img src="https://bc-game.febigcity.com/official/ImgUpload/event/範例.jpg"></figure>
<section><ul class="eventInfoList">
<li><span>活動地點：</span><p>B1F 多功能教室</p></li>
<li><span>活動費用：</span><p>$150</p></li>
<li><span>活動日期：</span><time>2027/01/06 ~ 2027/01/06</time></li>
<li><span>活動時間：</span><time>13:00 ~ 14:00</time></li>
</ul></section><section class="eventDetail">
<div class="bbsArticle"><p>親子一起體驗手作。參賽資格：出生日期2025/10/1～2026/2/28</p>
</div></section></article>"""


class TestDept(unittest.TestCase):
    def fetch(self, body):
        with patch.object(dept, "_read", side_effect=[INDEX, body]):
            return dept.dept_events(NOW)

    def test_mall_filters_and_fields(self):
        event, = self.fetch(DETAIL)
        self.assertEqual(event["time"], "13:00–14:00")
        self.assertEqual(event["start"], "2027-01-06")
        self.assertEqual(event["cost"], "NT$ 150")
        self.assertEqual(event["age"], "2025/10/1 至 2026/2/28 出生")
        self.assertEqual(event["category"], "手作體驗")
        self.assertTrue(event["image"].startswith("https://bc-game.febigcity.com/"))
        self.assertTrue(event["url"].startswith("https://www.febigcity.com/"))

    def test_no_misleading_dates(self):
        self.assertEqual(self.fetch(DETAIL.replace("01/06", "01/04")), [])
        self.assertEqual(self.fetch(DETAIL.replace("01/06", "01/05", 1)), [])
        self.assertEqual(self.fetch(DETAIL.replace("13:00 ~ 14:00", "")), [])

    def test_fees_ignore_prize_values(self):
        self.assertEqual(dept._fee("", "前三名各得 1000 元")[0], "待確認")
        self.assertEqual(dept._fee("", "免費入場")[0], "免費")
        self.assertEqual(dept._fee("", "報名費：每人120元")[1], "每人 NT$ 120")

    def test_network_outage_preserves_old_snapshot(self):
        with patch.object(dept, "_read", side_effect=OSError("offline")):
            self.assertIsNone(dept.dept_events(NOW))
