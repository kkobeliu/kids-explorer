import unittest
from datetime import datetime
from unittest.mock import patch

import malls


class TestTaiMall(unittest.TestCase):
    now = datetime(2026, 12, 13, 8)
    url = malls.HOME + "news.php?act=view&no=3&cid=4"
    event = {"event_title": "親子劇場", "event_at": "2027/1/1(五)15:00~15:30",
             "event_place": "台茂公園 圓形廣場", "event_fee": "免費預約入場",
             "event_content": "合拍需購買商品滿799元。遇雨取消"}

    def test_announcement_date_must_match_weekday(self):
        self.assertEqual(malls.event_date("12/19(六)", self.now), "2026-12-19")
        self.assertEqual(malls.event_date("1/1(五)", self.now), "2027-01-01")
        self.assertIsNone(malls.event_date("1/1(六)", self.now))
        self.assertIsNone(malls.event_date("12/12(六)", self.now))
        self.assertIsNone(malls.event_date("1/1(五)、1/2(六)", self.now))

    @patch.object(malls, "booking")
    def test_admission_not_confused_with_optional_photo_purchase(self, booking):
        booking.return_value = ("EventParkingFree.aspx", self.event, [])
        row, = malls.entry(self.url, "", "", self.now)
        self.assertEqual(row["price"], "免費")
        self.assertIn("799", row["cost"])
        self.assertIn("遇雨取消", row["notes"])
        self.assertEqual(row["setting"], "戶外")
        booking.return_value = ("EventParkingFree.aspx", dict(self.event, event_fee=""), [])
        self.assertEqual(malls.entry(self.url, "", "", self.now)[0]["price"], "待確認")
        self.assertEqual(malls.entry(self.url, "", "", datetime(2027, 1, 1, 15, 30)), [])

    @patch.object(malls, "booking")
    def test_filter_out_unrelated_shows(self, booking):
        booking.return_value = ("EventParkingFree.aspx", dict(self.event, event_title="歲末音樂會",
                                event_notice="嬰幼童亦須報名"), [])
        self.assertEqual(malls.entry(self.url, "", "相關活動：小朋友見面會", self.now), [])

    @patch.object(malls, "booking")
    def test_workshop(self, booking):
        course = {"session_name": "12/19(六)黏土課", "session_fee": "390",
                  "event_content": "教學內容：黏土造型。14:30-15:30 材料費 5歲以上小朋友可參加"}
        booking.return_value = ("EventContent.aspx", {"event_place": "3F教室"}, [course])
        row, = malls.entry(self.url, "", "", self.now)
        self.assertEqual(row["title"], "黏土課")
        self.assertEqual(row["age"], "5 歲以上")
        self.assertEqual(row["price"], "付費")
        self.assertEqual(row["time"], "14:30–15:30")
        self.assertEqual(row["setting"], "室內")
