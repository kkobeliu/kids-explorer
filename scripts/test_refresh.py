"""Offline regression cases for the updater. Run via unittest discovery in scripts/."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import opentix
import refresh


def show(address="臺北市中山區", date="2027/01/02", end=None):
    return {
        "time": date + " 12:30:00", "endTime": (end or date) + " 13:30:00",
        "location": address, "locationName": "測試劇場", "onSales": "N",
    }


def row(*shows):
    return {"UID": "abc123", "title": "親子小劇場", "showInfo": list(shows), "category": "4",
            "descriptionFilterHtml": "節目簡介"}


class TestRefresh(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2027, 1, 1, 14, tzinfo=refresh.TZ)
        feeds = patch.dict(refresh.RETAIL_FEEDS, {}, clear=True)
        feeds.start()
        self.addCleanup(feeds.stop)

    def test_retail_source_failures_do_not_drop_other_feeds(self):
        self.assertIsNone(refresh.retail_events("test", lambda now: [{}], self.now))
        self.assertIsNone(refresh.retail_events("test", lambda now: None, self.now))
        self.assertEqual(refresh.retail_events("test", lambda now: [], self.now), [])
        event, = refresh.build(refresh.collect({4:[row(show())]}, self.now), {})
        event["feed"] = "test"
        item, = refresh.retail_events("test", lambda now:[event], self.now)
        self.assertTrue(item["retail"])

    def test_geography(self):
        for address, city in (("100 臺北市", "台北"), ("台中市", "台中"), ("新竹市", "新竹"),
                              ("新竹縣", "新竹"), ("桃園市", "桃園"), ("350苗栗縣", "苗栗"),
                              ("新北市台北橋", ""), ("新北市中和區新竹路", ""), ("北區", "")):
            self.assertEqual(refresh.city_of(address), city)

    def test_tour_distinct_locations_no_duplicates_no_past(self):
        item = row(show(), show(), show(date="2026/12/31"), show(date="2027/01/01"),
                   show(date="2027/01/10"), show("新竹縣竹北市"), show("新北市"), {})
        groups = refresh.collect({4: [item], 6: [item, None]}, self.now)
        events = refresh.build(groups, {})
        self.assertEqual(len(events), 2)
        first, second = events
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(first["start"], "2027-01-02")
        self.assertEqual(first["end"], "2027-01-10")
        self.assertEqual(len(first["sessions"]), 2)
        self.assertFalse(first["range"])
        self.assertEqual(second["city"], "新竹")
        self.assertTrue(first["inferredSetting"])
        self.assertEqual(first["price"], "免費")

    def test_unrelated_supplemental_rows_and_untrusted_urls(self):
        unrelated = dict(row(show()), title="專題講座", category="7")
        item = dict(row(show()), sourceWebPromote="javascript:alert('x')")
        groups = refresh.collect({4: [unrelated, item]}, self.now)
        self.assertEqual(len(groups), 1)
        self.assertEqual(refresh.build(groups, {})[0]["url"], refresh.DETAIL + "abc123")
        self.assertFalse(opentix.fetch_details("https://www.opentix.life.evil.test/event/123"))

    def test_official_postal_branch_corrects_two_conflicting_rows(self):
        rows = [
            dict(row(dict(show(date="2026/07/11", end="2026/12/31"), onSales="Y")),
                 UID=refresh.STAMP_EXHIBIT),
            dict(row(show(date="2027/01/01", end="2027/01/03")),
                 UID="6a28645126b3243414ccd0b0"),
        ]
        before = datetime(2026, 12, 12, tzinfo=refresh.TZ)
        event, = refresh.build(refresh.collect({6: rows}, before), {})
        self.assertEqual(event["price"], "免費")
        self.assertIn("忠孝西路", event["address"])
        self.assertEqual(len(event["sessions"]), 1)
        self.assertEqual(event["sessions"][0]["end"], "2027-01-03")
        self.assertTrue(event["url"].startswith(refresh.POSTAL_MUSEUM))

    def test_time_ranges_and_missing_information(self):
        event, = refresh.build(refresh.collect({
            7: [dict(row(dict(show(end="2027/02/01"), locationName="集合點", onSales="UNKNOWN")),
                     category="7")]
        }, self.now), {})
        self.assertEqual(event["price"], "待確認")
        self.assertEqual(event["setting"], "待確認")
        self.assertTrue(event["range"])
        self.assertIn("場次", event["notes"])
        self.assertEqual(event["time"], "12:30–13:30")

    def test_ticket_price_not_inferred_from_booking(self):
        show_info = dict(show(), onSales="Y")
        self.assertEqual(refresh.pricing(show_info, {}, True)[0], "待確認")
        data = {"@type": "Event", "offers": {"priceCurrency": "TWD", "lowPrice": 0, "highPrice": 0}}
        def parse():
            return opentix._details('<script type="application/ld+json">' + json.dumps(data)
                                    + '</script><body>免費索票，一人一票</body>')
        self.assertEqual(refresh.pricing(show_info, parse(), True)[0], "免費")
        data["offers"].update(lowPrice=500, highPrice=1200)
        self.assertIn("500～1200", refresh.pricing(show_info, parse(), True)[1])

    def test_images_only_from_matched_event(self):
        url = "/e_new_upload/signinImage/2026-12-07/program/羊羊得意.jpg"
        tag = '<meta property="og:image" content="' + url + '">'
        self.assertIn('%E7%BE%8A', refresh.page_image(tag))
        self.assertEqual(refresh.page_image('<meta property="og:image" content="/assets/images/BANNER_1200X630.jpg">'), "")
        self.assertEqual(refresh.page_image('<img src="' + url + '">'), "")
        self.assertEqual(refresh.culture_image("https://cloud.culture.tw.example.org" + url), "")
        self.assertEqual(refresh.culture_image("/e_new_upload/task/a/../../b.jpg"), "")
        item = dict(row(show()), imageUrl=url)
        result, = refresh.build(refresh.collect({4:[item]}, self.now), {})
        self.assertEqual(result["image"], refresh.page_image(tag))

    def test_failed_download_leaves_snapshot_intact(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "events.json"
            output.write_text('{"events":[]}')
            with patch.object(refresh, "download", return_value=None), self.assertRaises(SystemExit):
                refresh.refresh(output)
            self.assertEqual(output.read_text(), '{"events":[]}')

    def test_retail_fallback_uses_individual_timestamps_including_empty_listings(self):
        refresh.RETAIL_FEEDS["mall"] = None
        row = {"id":"mall-a", "feed":"mall", "end":"2027-04-28"}
        old = {"updatedAt":"2027-01-01T12:00:00+08:00", "events":[row],
               "retailCheckedAt":{"mall":"2026-12-31T08:00:00+08:00"}}
        fresh = {"updatedAt":"2026-12-30T09:00:00+08:00", "events":[],
                 "retailCheckedAt":{"mall":"2027-01-01T08:01:00+08:00"}}
        events, checked = [], {}
        self.assertEqual(refresh.recover(events, ["mall"], checked, [old, fresh], self.now), [])
        self.assertEqual(checked, fresh["retailCheckedAt"])
        self.assertEqual(events, [])
        self.assertEqual(refresh.recover(events, ["mall"], checked, [old], self.now), ["mall"])
        self.assertEqual(events, [row])

    def test_partial_outage_preserves_unexpired_missing_feed(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "events.json"
            output.write_text(json.dumps({"events": [
                {"id": "backup", "feed": 4, "city": "桃園", "time": "12:00",
                 "start": "2099-05-01", "end": "2099-05-02"},
                {"id": "expired", "feed": 4, "end": "2000-05-01"}
            ]}))
            data = {6: [row(show(date="2099/01/01"))]}
            with patch.object(refresh, "download", side_effect=data.get), patch.object(refresh, "zoo_events", return_value=[]), patch.object(refresh, "detail_for", return_value={}):
                refresh.refresh(output)
            result = json.loads(output.read_text())
            self.assertEqual(len(result["events"]), 2)
            self.assertEqual(result["events"][1]["id"], "backup")
            self.assertIn(4, result["unavailableFeeds"])
            self.assertTrue(result["updatedAt"].endswith("+08:00"))


if __name__ == "__main__":
    unittest.main()
