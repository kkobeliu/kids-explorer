import test from 'node:test';
import assert from 'node:assert/strict';
import {
  addDays, cities, dateLabel, dateSpan, dateTimeTW,
  filterBase, matchingSlot, sortResults, upcoming, officialPhoto,
} from '../site/events.js';

const day = '2026-12-12'; // Saturday in Taiwan
const sunday = addDays(day, 1);
const monday = addDays(day, 2);
const session = (start, time, end = start) => ({ start, end, time, range: start !== end });
const morning = session(day, '09:00–10:30');
const afternoon = session(day, '15:00–16:30');
const encore = session(monday, '13:00–14:30');
const story = {
  id: 'story', city: '台北', title: '童話劇', venue: '臺北市圖書館', category: '劇場表演',
  setting: '室內', price: '免費', notes: '須報名', sessions: [morning, afternoon, encore],
};
const exhibition = {
  id: 'exhibition', city: '桃園', title: 'DIY 工藝展', category: '親子展覽',
  setting: '室內外', price: '付費', notes: '週一休館', days: [0, 2, 3, 4, 5, 6],
  sessions: [session(day, '09:00–16:00', addDays(day, 10))],
};
const park = {
  id: 'park', city: '新竹', title: '自然公園', category: '自然探索',
  setting: '戶外', price: '免費', notes: '週末開放', days: [6, 0],
};
const all = [park, exhibition, story];

test('posters and gallery credits correspond to the exact event or zoo species', () => {
  const gallery = {events:{story:{src:'verified'}}, animals:{樹獺:{src:'sloth'}}};
  assert.equal(officialPhoto(story, gallery).src, 'verified');
  assert.equal(officialPhoto({...story,id:'another'}, gallery), null);
  const image = 'https://s3.resource.opentix.life/upload/program/123.jpg';
  assert.equal(officialPhoto({...story,image}, gallery).src, image);
  assert.equal(officialPhoto({...story,image:'https://unknown.test/123.jpg'}), null);
  assert.equal(officialPhoto({title:'樹獺繪本'}, gallery), null);
  assert.equal(officialPhoto({title:'認識樹獺',feed:'zoo'}, gallery).src,'sloth');
});

test('Taipei midnight and calendar labels are independent of the device timezone', () => {
  assert.equal(dateTimeTW(Date.parse('2026-12-31T15:59:59Z')), '2026-12-31T23:59');
  assert.equal(dateTimeTW(Date.parse('2026-12-31T16:00:00Z')), '2027-01-01T00:00');
  assert.equal(dateLabel(day), '12/12（六）');
  assert.equal(addDays('2028-02-28', 1), '2028-02-29');
});

test('period shortcuts use the Monday–Sunday week and never offer yesterday', () => {
  assert.deepEqual(dateSpan('本週末', day), [day, sunday]);
  assert.deepEqual(dateSpan('本週末', sunday), [sunday, sunday]);
  assert.deepEqual(dateSpan('下週末', sunday), ['2026-12-19', '2026-12-20']);
  assert.deepEqual(dateSpan('本週末', monday), ['2026-12-19', '2026-12-20']);
  assert.deepEqual(dateSpan('近 7 天', '2026-12-31'), ['2026-12-31', '2027-01-06']);
  assert.deepEqual(dateSpan('明天', '2026-12-31'), ['2027-01-01', '2027-01-01']);
  assert.deepEqual(dateSpan(monday, day), [monday, monday]);
  assert.deepEqual(dateSpan('', day), []);
});

test('ending time removes only the completed session and updates the next start', () => {
  assert.equal(upcoming([story], day + 'T10:29')[0].time, morning.time);
  const [next] = upcoming([story], day + 'T10:30');
  assert.deepEqual(next.sessions, [afternoon, encore]);
  assert.equal(next.time, afternoon.time);
  assert.equal(next.end, monday);
  assert.equal(upcoming([story], day + 'T16:31')[0].start, monday);
  assert.deepEqual(upcoming([story, park], monday + 'T14:30'), [park]);
  assert.equal(story.sessions.length, 3);
});

test('ongoing periods survive nightly closure and unknown times expire after the day', () => {
  const pending = { sessions: [session(day, '時段待確認')] };
  assert.equal(upcoming([pending, exhibition], day + 'T23:59').length, 2);
  assert.equal(upcoming([pending, exhibition], sunday + 'T00:00').length, 1);
  assert.equal(upcoming([exhibition], '2026-12-22T16:00').length, 0);
});

test('exact dates skip gaps between sessions, and respect days open on exhibits and venues', () => {
  assert.equal(matchingSlot(story, [sunday, sunday]), null);
  assert.equal(matchingSlot(story, [sunday, monday]), encore);
  assert.equal(matchingSlot(exhibition, [monday, monday]), null);
  assert.equal(matchingSlot(exhibition, [monday, addDays(monday, 1)]), exhibition.sessions[0]);
  assert.equal(matchingSlot(exhibition, ['2026-12-23', '2026-12-25']), null);
  assert.equal(matchingSlot(park, [monday, monday]), null);
  assert.equal(matchingSlot(park, [sunday, monday]), park);
  assert.equal(matchingSlot(park, []), park);
});

test('search combines terms across fields and normalizes Taiwanese spelling and full-width Latin', () => {
  assert.deepEqual(cities.slice(1), ['台北', '桃園', '新竹', '苗栗', '台中']);
  assert.deepEqual(filterBase(all, { q: ' 台北市  童話 ' }), [story]);
  assert.deepEqual(filterBase(all, { q: '臺北 免費' }), [story]);
  assert.deepEqual(filterBase(all, { q: 'ｄＩｙ  桃園' }), [exhibition]);
  assert.deepEqual(filterBase(all, { q: '親子展覽 新竹' }), []);
});

test('city, fee, setting, category and saved controls compose', () => {
  const select = f => filterBase(all, { q: '', ...f }, new Set(['story', 'park']));
  assert.deepEqual(select({ city: '新竹', price: '免費', setting: '戶外' }), [park]);
  assert.deepEqual(select({ city: '桃園', price: '免費' }), []);
  assert.deepEqual(select({ setting: '戶外' }), [park, exhibition]);
  assert.deepEqual(select({ setting: '室內' }), [exhibition, story]);
  assert.deepEqual(select({ category: '常設景點' }), [park]);
  assert.deepEqual(select({ view: 'saved', setting: '室內' }), [story]);
});

test('mall listings keep their original activity type and locality', () => {
  const mall = {...story, venue:'遠東SOGO百貨新竹店演藝廳', city:'新竹', locality:'新竹市東區'};
  const event = {...story, venue:'尚順育樂天地', city:'苗栗', retail:true};
  const list = [story, mall, event];
  assert.deepEqual(filterBase(list, {category:'百貨賣場', q:''}), [mall, event]);
  assert.deepEqual(filterBase(list, {category:'百貨賣場', locality:'新竹市東區', q:''}), [mall]);
  assert.deepEqual(filterBase(list, {category:'劇場表演', q:'大賣場 SOGO'}), [mall]);
  assert.deepEqual(filterBase(list, {q:'百貨公司 苗栗'}), [event]);
});

test('sorting retains all matches and uses the selected slot for chronological order', () => {
  const list = all.map(e => ({ ...e, slot: matchingSlot(e, [sunday, monday]) }));
  const sorted = mode => sortResults([...list], mode, day).map(e => e.id);
  assert.deepEqual(sorted('日期由近到遠'), ['exhibition', 'story', 'park']);
  assert.deepEqual(sorted('免費優先').slice(0, 2).sort(), ['park', 'story']);
  assert.deepEqual(sorted('推薦排序').sort(), ['exhibition', 'park', 'story']);
  assert.deepEqual(sortResults([], '推薦排序', day), []);
});

import { withLocation } from '../site/locations.js';

test('county, city and district are preserved without guessing from a street', () => {
  const place = (city, address) => withLocation({city, address, title:'活動',venue:'館舍'});
  assert.equal(place('台北','100 臺北市中正區中山南路21號').locality, '台北市中正區');
  assert.equal(place('台中','台中市北區學士路98號').locality,'台中市北區');
  assert.equal(place('桃園','桃園市中壢區中美路16號').locality,'桃園市中壢區');
  assert.equal(place('苗栗','竹南鎮公園路206號').address,'苗栗縣竹南鎮公園路206號');
  const places = ['新竹縣竹北市文興路一段123號','新竹市東區中央路239號','新竹縣竹東鎮東寧路一段','新竹市北區'].map(a=>place('新竹',a));
  assert.deepEqual(places.map(e=>e.locality),['新竹縣竹北市','新竹市東區','新竹縣竹東鎮','新竹市北區']);
  assert.equal(places.at(-1).street, '');
  assert.deepEqual(filterBase(places,{city:'新竹',locality:'新竹縣竹北市',q:'文興路'}), [places[0]]);
  assert.equal(place('新竹','新竹市東大路').locality,'新竹市');
});
