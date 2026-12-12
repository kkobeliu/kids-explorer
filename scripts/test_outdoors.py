import unittest
from datetime import datetime

import outdoors


PAGE = """
資料更新：115-12-01
12月Keeper&#39;s Talk (12/25暫停)
<table><caption>Keeper&#39;s Talk 保母講古時間表</caption><tbody>
<tr><td>觀察水豚</td><td>水豚</td><td>熱帶雨林區</td><td>每週五</td><td>11:00-11:25</td></tr>
<tr><td>大貓熊<br>動物訓練</td><td>大貓熊</td><td>大貓熊館</td><td>第3個週三</td><td>15:30-16:00</td></tr>
</tbody></table>
12月主題教育駐站 (12/27暫停)
<table><caption>主題教育駐站時間表</caption><tbody>
<tr><td rowspan="2">認識水豚</td><td rowspan="2">教育中心前</td><td rowspan="2">每週日</td><td>09:30-11:30</td></tr>
<tr><td>13:30-15:30</td></tr>
</tbody></table>
"""
ADMISSION = {"address": "臺北市文山區新光路二段30號", "cost": "全票 100 元"}


class ZooTest(unittest.TestCase):
    def test_discovers_monthly_announcement_on_official_site(self):
        link = 'News_Content.aspx?' + outdoors.QUERY + '&s=123ABC'
        tag = f'<a href="{link.replace("&", "&amp;")}" title="【活動】12月Keeper&#39;s Talk">'
        self.assertEqual(outdoors.timetable_url(tag), outdoors.ROOT + link)
        with self.assertRaises(ValueError):
            outdoors.timetable_url(tag.replace("News_Content", "https://example.org/News_Content"))

    def test_actual_weekdays_pauses_and_multiple_times(self):
        keeper, panda, station = outdoors.zoo_schedule(PAGE, "url", datetime(2026, 12, 13, 12), ADMISSION)
        self.assertEqual(keeper["start"], "2026-12-18")
        self.assertEqual(keeper["end"], "2026-12-18")
        self.assertEqual(keeper["setting"], "戶外")
        self.assertEqual(panda["start"], "2026-12-16")
        self.assertEqual(panda["setting"], "室內")
        self.assertEqual(station["time"], "13:30–15:30")
        self.assertEqual(station["end"], "2026-12-20")
        self.assertEqual(len(station["sessions"]), 3)
        self.assertFalse(station["range"])

    def test_rejects_stale_or_unknown_schedules(self):
        self.assertEqual(outdoors.zoo_schedule(PAGE, "url", datetime(2027, 12, 1), ADMISSION), [])
        self.assertEqual(list(outdoors.dates("部分星期六", 2026, 12, set())), [])
        with self.assertRaises(ValueError):
            outdoors.zoo_schedule("12月Keeper's Talk", "url", datetime(2026, 12, 1), ADMISSION)


if __name__ == "__main__":
    unittest.main()
