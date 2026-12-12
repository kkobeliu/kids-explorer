export const cities = ['全部地區', '台北', '桃園', '新竹', '苗栗', '台中'];
export const weekday = '日一二三四五六';
export const parseDay = key => new Date(key + 'T12:00:00Z');
export const dayKey = dt => dt.toISOString().slice(0, 10);
export const addDays = (key, n) => dayKey(new Date(+parseDay(key) + n * 86400000));
export const dayNumber = key => parseDay(key).getUTCDay();
export const shortDay = key => key.slice(5).replace('-', '/');
export const dateLabel = key => `${shortDay(key)}（${weekday[dayNumber(key)]}）`;
export const dateTimeTW = (time = Date.now()) =>
  new Date(time + 8 * 3600000).toISOString().slice(0, 16);
export function upcoming(list, now) {
  const today = now.slice(0, 10), clock = now.slice(11);
  return list.flatMap(event => {
    if (!event.sessions) return [event];
    const sessions = event.sessions.filter(s => {
      if (s.end !== today) return s.end > today;
      const finish = s.time.match(/–(\d\d:\d\d)$/);
      return !finish || finish[1] > clock;
    });
    return sessions.length ? [{ ...event, ...sessions[0], end: sessions.at(-1).end, sessions }] : [];
  });
}

export function dateSpan(filter, today) {
  const monday = addDays(today, -((dayNumber(today) + 6) % 7));
  switch (filter) {
    case '今天': return [today, today];
    case '明天': return [addDays(today, 1), addDays(today, 1)];
    case '本週末': return [dayNumber(today) === 0 ? today : addDays(monday, 5), addDays(monday, 6)];
    case '下週末': return [addDays(monday, 12), addDays(monday, 13)];
    case '近 7 天': return [today, addDays(today, 6)];
    default: return filter ? [filter, filter] : [];
  }
}

// Apply opening days and exact sessions independently. Never fill a gap between shows.
export function matchingSlot(event, [start, end]) {
  if (!start) return event.sessions?.[0] ?? event;
  for (const slot of event.sessions ?? [event]) {
    if (slot.end < start || slot.start > end) continue;
    if (!event.days) return slot;
    const first = slot.start > start ? slot.start : start;
    const last = slot.end < end ? slot.end : end;
    for (let key = first; key <= last; key = addDays(key, 1)) {
      if (event.days.includes(dayNumber(key))) return slot;
    }
  }
  return null;
}

const normalize = text => text.normalize('NFKC').toLowerCase().replaceAll('臺', '台');
export function filterBase(events, f, saved) {
  const terms = normalize(f.q).trim().split(/\s+/).filter(Boolean);
  return events.filter(event => {
    if (f.view === 'saved' && !saved.has(event.id)) return false;
    if (f.city && event.city !== f.city) return false;
    if (f.locality && event.locality !== f.locality) return false;
    if (f.price && event.price !== f.price) return false;
    if (f.category && (f.category === '常設景點' ? !!event.sessions : event.category !== f.category)) return false;
    if (f.setting && event.setting !== f.setting &&
        !(event.setting === '室內外' && ['室內', '戶外'].includes(f.setting))) return false;
    if (!terms.length) return true;
    const search = normalize([event.title, event.city, event.venue, event.address, event.description, event.notes, event.cost,
      event.category, event.setting, event.price, event.age, event.sessions ? '' : '常設景點'].join(' '));
    return terms.every(term => search.includes(term));
  });
}

const topics = {
  '手作體驗': 14, '親子展覽': 6, '自然探索': 1, '科學探索': 8, '劇場表演': 15,
  '故事閱讀': 4, '戶外遊玩': 9, '其他活動': 14
};
const placeArt = {
  'nmns-dinosaurs': 5, 'daxi-play': 10, 'taipei-zoo': 19, 'zhudong-park': 9,
  'hakka-kids': 4, 'taoyuan-books': 17, 'hsinchu-glass': 6, 'taipei-wheel': 16,
  'sanyi-wood': 10, 'taichung-art': 6
};
export function artwork(event) {
  if (placeArt[event.id]) return placeArt[event.id];
  const t = event.title;
  if (event.feed === 'zoo') {
    const animal = ['無尾熊','大貓熊','蜂虎','食蟻獸','紅鶴','越南鷴'].findIndex(name => t.includes(name));
    return animal < 0 ? 26 : 20 + animal;
  }
  if (/陶藝|陶光|陶器/.test(t)) return 2;
  if (/木箱鼓|打擊樂|爵士鼓/.test(t)) return 18;
  if (/寫生|美勞|繪畫|拼貼/.test(t)) return 14;
  if (/布袋戲|掌中/.test(t)) return 13;
  if (/故事樹|故事時間|說故事/.test(t)) return 17;
  if (/玩偶|戲偶|偶戲|魔幻森林|動物樂園/.test(t)) return 3;
  if (/音樂劇|歌舞劇|親子劇/.test(t)) return 12;
  if (/交響|樂團|大提琴|音樂會|室內樂/.test(t)) return 11;
  if (/恐龍/.test(t)) return 5;
  if (/自然|森林|昆蟲/.test(t)) return 1;
  if (/繪本|繪說/.test(t)) return 4;
  return topics[event.category] ?? 6;
}

// Interleave the nearest performances, ongoing experiences and year-round venues.
export function sortResults(list, sort, today) {
  const soonest = (a, b) => {
    const next = e => e.sessions ? (e.slot.start < today ? today : e.slot.start) : '9999';
    return next(a).localeCompare(next(b)) || (a.end ?? '').localeCompare(b.end ?? '');
  };
  if (sort === '日期由近到遠') return list.sort(soonest);
  const show = list.filter(e => e.sessions && !e.slot.range).sort(soonest);
  const range = list.filter(e => e.slot.range).sort(soonest);
  const place = list.filter(e => !e.sessions);
  const result = [];
  const selected = new Set();
  // Diverse starting points for families. Within a group prefer distinct cities and topics.
  const pattern = [range, show, place, place, range, show, show, place, range];
  while (result.length < list.length) {
    const group = pattern[result.length % pattern.length];
    const available = group.length ? group : [show, range, place].find(x => x.length);
    const last = result.slice(-2);
    const score = e => {
      let value = last.some(x => x.city === e.city) ? -2 : 0;
      if (last.some(x => artwork(x) === artwork(e))) value -= 6;
      if (!selected.has(e.city)) value += 1;
      if (e.setting === '待確認') value -= 1;
      if (e.setting === '戶外' && result.length === 2) value += 4;
      if (e.price === '免費' && !result.length) value += 3;
      if (e.category === '故事閱讀' && !result.length) value += 1;
      if (e.street === '') value -= 2;
      if (e.notes.includes('售完')) value -= 3;
      return value;
    };
    const candidates = available.slice(0, available === show ? 3 : 12);
    const chosen = candidates.reduce((a, b) => score(b) > score(a) ? b : a);
    result.push(chosen);
    selected.add(chosen.city);
    available.splice(available.indexOf(chosen), 1);
  }
  if (sort === '免費優先') result.sort((a,b) => Number(b.price === '免費') - Number(a.price === '免費'));
  return result;
}
