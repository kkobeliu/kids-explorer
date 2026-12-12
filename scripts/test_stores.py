import unittest
from datetime import datetime
from unittest.mock import patch
from urllib.error import HTTPError

from stores import BASE, Page, dates_for, discover, parse_event, store_events

URL = BASE + 'nei-hu/family2026'
POSTER = "https://www.ikea.com.tw/dairyfarm/tw/outstandingImages/party.png"
NOW = datetime(2026,12,12)
INDEX = f'<h1>分店</h1><a href="{URL}" data-bgimage="{POSTER}"></a><a href="{URL}">更多</a>'
DETAIL = """
<h1>IKEA 親子接力賽</h1>
<table>
<tr><td>活動日期</td><td>12/19（六）、12/20（日）</td></tr>
<tr><td>活動時間</td><td>07:00–09:00</td></tr>
<tr><td>第一梯次</td><td>07:00–07:40（06:00~07:00 報到）</td></tr>
<tr><td>第二梯次</td><td>07:40–08:20</td></tr>
<tr><td>報名費用</td><td>$300/人</td></tr>
</table>"""


class StoreTest(unittest.TestCase):
    def event(self, page=DETAIL, now=NOW):
        return parse_event(Page(page), 'nei-hu', URL, POSTER, now)

    def test_filter_and_address(self):
        item = self.event()
        self.assertEqual(item['address'], '台北市內湖區舊宗路一段128號')
        self.assertEqual(item['price'], '付費')
        self.assertEqual(len(item['sessions']), 4)
        self.assertEqual(item['time'], '07:00–07:40')
        self.assertEqual(item['image'], POSTER)

    def test_no_false_positives(self):
        self.assertIsNone(self.event(DETAIL.replace('親子', '成人')))
        self.assertIsNone(self.event(DETAIL.replace('12/19（六）、12/20（日）', '12/19–12/20')))
        self.assertEqual(dates_for('12/19', BASE + 'nei-hu/party'), [])
        self.assertEqual(dates_for('12/19（一）', URL), [])
        self.assertEqual(dates_for('2027/02/30', URL), [])

    def test_end_and_cost(self):
        self.assertEqual(self.event(DETAIL.replace('$300/人', '免費'))['price'], '免費')
        self.assertEqual(self.event(DETAIL.replace('$300/人', '請見公告'))['price'], '待確認')
        self.assertEqual(len(self.event(now=datetime(2026,12,19,7,40))['sessions']), 3)
        self.assertIsNone(self.event(now=datetime(2026,12,20,8,20)))

    def test_trusted_hosts_only(self):
        self.assertEqual(discover(Page(INDEX + '<a href="https://other.com/kids"></a>'), 'nei-hu'), {URL:POSTER})
        self.assertEqual(discover(Page(INDEX), 'tai-chung'), {})

    def test_feed(self):
        with patch('stores.read', side_effect=lambda u: Page(DETAIL if u == URL else INDEX)):
            self.assertEqual(len(store_events(NOW)), 1)
        with patch('stores.read', side_effect=HTTPError(URL, 503, "test", {}, None)):
            self.assertIsNone(store_events(NOW))


if __name__ == "__main__":
    unittest.main()
