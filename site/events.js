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
export const isRetail = e => e.retail === true || /百貨|購物中心|大賣場|三井|新光三越|IKEA|SOGO|LaLaport|Outlet/i.test(e.venue);
export function filterBase(events, f, saved) {
  const terms = normalize(f.q).trim().split(/\s+/).filter(Boolean);
  return events.filter(event => {
    if (f.view === 'saved' && !saved.has(event.id)) return false;
    if (f.city && event.city !== f.city) return false;
    if (f.locality && event.locality !== f.locality) return false;
    if (f.price && event.price !== f.price) return false;
    if (f.category === '百貨賣場') {
      if (!isRetail(event)) return false;
    } else if (f.category === '常設景點') {
      if (event.sessions) return false;
    } else if (f.category && event.category !== f.category) return false;
    if (f.setting && event.setting !== f.setting &&
        !(event.setting === '室內外' && ['室內', '戶外'].includes(f.setting))) return false;
    if (!terms.length) return true;
    const search = normalize([event.title, event.city, event.venue, event.address, event.description, event.notes, event.cost,
      event.category, event.setting, event.price, event.age, event.source, event.sessions ? '' : '常設景點',
      isRetail(event) ? '百貨賣場 百貨公司 購物中心 大賣場 商場' : ''].join(' '));
    return terms.every(term => search.includes(term));
  });
}

// Only show media attached to this exact listing, or an explicitly verified
// venue/species record. The program ID, not a title keyword, selects a poster.
export function officialPhoto(e, catalog = {}) {
  const src = e.image || '';
  const ticket = src.startsWith('https://s3.resource.opentix.life/upload/program/');
  const culture = src.startsWith('https://cloud.culture.tw/e_new_upload/');
  if (ticket || culture || (e.retail && src.startsWith('https://'))) {
    const label = ticket ? '節目海報' : '官方宣傳圖';
    return {src, label, alt:e.title + '・' + label, page:e.url, credit:e.source};
  }
  if (e.feed === 'zoo') {
    const match = Object.entries(catalog.animals ?? {}).find(([species]) => e.title.includes(species));
    if (match) return match[1];
  }
  return catalog.events?.[e.id] ?? null;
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
  const pattern = list.length && list.every(isRetail)
    ? [show, show, show, range, place, show]
    : [range, show, place, place, range, show, show, place, range];
  while (result.length < list.length) {
    const group = pattern[result.length % pattern.length];
    const available = group.length ? group : [show, range, place].find(x => x.length);
    const last = result.slice(-2);
    const score = e => {
      let value = last.some(x => x.city === e.city) ? -2 : 0;
      if (e.photo && last.some(x => x.photo?.src === e.photo.src)) value -= 6;
      if (!e.photo) value -= 4;
      if (last.some(x => x.category === e.category)) value -= 1;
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
