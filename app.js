import { icon } from './icons.js';
import { cities, dateTimeTW, upcoming, dateSpan, matchingSlot, filterBase, sortResults, officialPhoto,
         dateLabel, shortDay, addDays, weekday, dayNumber, dayKey, parseDay } from './events.js?v=4';
import { withLocation } from './locations.js';

const $ = selector => document.querySelector(selector);
const $$ = selector => document.querySelectorAll(selector);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c =>
  ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[c]);
const safeUrl = url => /^https:\/\//.test(url) ? esc(url) : '#';
const panel = $('#panel');
const today = () => dateTimeTW().slice(0, 10);
const two = value => String(value).padStart(2,'0');
const dateString = d => d.replaceAll('-', '/');
const storageKey = 'kids-explorer:saved';
const views = ['explore', 'calendar', 'saved'];
const providers = {bigcity:'遠東巨城', taimall:'台茂', skm:'新光三越', shang:'尚順', ikea:'IKEA', zoo:'臺北市立動物園', places:'常設景點'};
const defaults = {city:'', locality:'', price:'', setting:'', category:'', date:'', q:'', sort:'推薦排序'};
const state = {...defaults, view:'explore'};
const saved = new Set();
try {
  for (const id of JSON.parse(localStorage.getItem(storageKey) || '[]')) saved.add(id);
} catch { /* Storage may be disabled in private browsing. */ }
let all = [], events = [], updated = '', month = today().slice(0, 7) + '-01', pageSize = 12;
let failed = [], lastLoad = '', selectedId = '', loaded = false;
const choices = {
  date: ['活動日期', 'calendar', '今天','明天','本週末','下週末','近 7 天'],
  price: ['費用', 'ticket', '免費', '付費', '待確認'],
  setting: ['場地', 'home', '室內', '戶外', '室內外', '待確認'],
  category: ['類型', 'grid', '百貨賣場','手作體驗','自然探索','親子展覽','故事閱讀','劇場表演','科學探索','戶外遊玩','其他活動','常設景點'],
  sort: ['', 'sort', '推薦排序','日期由近到遠','免費優先']
};
for (const el of $$('[data-icon]')) el.outerHTML = icon(el.dataset.icon);
function picker(name) {
  const [label, glyph, ...options] = choices[name];
  const isDate = name === 'date', isSort = name === 'sort';
  const value = state[name];
  const current = isDate && value.includes('-') ? shortDay(value) : value;
  if (!isSort) options.unshift('');
  return `<div class="picker ${name}${value && !isSort ? ' active' : ''}">
    <button type="button" class="picker-toggle" data-toggle="${name}" aria-expanded="false" aria-controls="menu-${name}">
      ${icon(glyph)}<span>${esc(current || label)}</span>${icon('down')}
    </button>
    <div class="menu" id="menu-${name}" hidden>
    ${options.map(o => `<button type="button" data-option="${name}" data-value="${o}" aria-pressed="${o === value}">${o || '不限' + label.replace('活動', '')}${value === o ? icon('check') : ''}</button>`).join('')}
    ${isDate ? `<label>指定日期<input type="date" aria-label="指定日期" min="${today()}" value="${value.includes('-') ? value : ''}"></label>` : ''}
    </div></div>`;
}

function controls() {
  $('#cities').innerHTML = cities.map((city, i) =>
    `<button type="button" data-city="${i}" aria-pressed="${city === (state.city || cities[0])}">${!i ? icon('pin') : ''}${city}</button>`).join('');
  $('#choices').innerHTML = (state.view === 'calendar' ? ['price','setting','category'] :
    ['date','price','setting','category']).map(picker).join('');
  $('#order').innerHTML = picker('sort');
  const districts = $('#districts');
  const available = events.filter(e => e.city === state.city && (state.view !== 'saved' || saved.has(e.id)));
  const areas = [...new Set(available.map(e => e.locality))].sort((a,b) => a.localeCompare(b,'zh-TW'));
  districts.hidden = !areas.length;
  districts.innerHTML = ['', ...areas].map(area =>
    `<button type="button" data-area="${esc(area)}" aria-pressed="${state.locality === area}">${esc(area || '全部鄉鎮市區')}</button>`).join('');
  for (const a of $$('nav a')) {
    if (state.view === a.dataset.view) a.setAttribute('aria-current','page');
    else a.removeAttribute('aria-current');
  }
  const count = events.filter(e => saved.has(e.id)).length;
  $('#saved-count').hidden = !count;
  $('#saved-count').textContent = count;
}
function showMonth(base) {
  const cal = $('#calendar');
  cal.hidden = state.view !== 'calendar';
  if (cal.hidden) return;
  const first = parseDay(month), year = first.getUTCFullYear(), num = first.getUTCMonth() + 1;
  const days = new Date(Date.UTC(year, num, 0)).getUTCDate();
  let html = `<div class="cal-bar">
    <button type="button" data-shift="-1" aria-label="上個月" ${month.slice(0,7) <= today().slice(0,7) ? 'disabled' : ''}>${icon('left')}</button>
    <h2>${year} 年 ${num} 月</h2>
    <button type="button" data-shift="1" aria-label="下個月">${icon('right')}</button>
    <button type="button" data-day="${today()}">今天</button>
    </div><div class="cal-grid">${[...weekday].map(w => `<div>${w}</div>`).join('')}${'<span></span>'.repeat(dayNumber(month))}`;
  for (let d=1; d<=days; d++) {
    const key = month.slice(0,8) + two(d);
    const past = key < today();
    const count = past ? 0 : base.filter(e => matchingSlot(e, [key,key])).length;
    html += `<button type="button" ${past ? 'disabled' : ''} aria-pressed="${key === state.date}" data-day="${key}">${d}<small>${count ? count + ' 項' : ''}</small></button>`;
  }
  cal.innerHTML = html + '</div><p>數量包含展期與常設景點，實際開放日請看主辦單位公告。</p>';
}
function picture(e, detail = false) {
  const photo = e.photo;
  const headline = e.retail ? e.venue : e.category;
  const caption = e.retail ? (e.age === '依主辦單位公告' ? e.locality : e.age) : e.venue;
  const fallback = `<div class="no-photo"><b>${esc(headline)}</b><span>${esc(caption)}</span></div>`;
  if (!photo) return fallback;
  const poster = /海報|宣傳/.test(photo.label);
  const source = detail ? `<a class="credit" href="${safeUrl(photo.page)}" target="_blank" rel="noopener noreferrer">${esc(photo.label)} · ${esc(photo.credit)} ${icon('external')}</a>` :
    `<span class="credit">${esc(photo.label)}</span>`;
  return `<div class="art${poster ? ' poster' : ''}">
    <img class="primary" src="${safeUrl(photo.src)}" alt="${esc(photo.alt)}" loading="${detail ? 'eager' : 'lazy'}" decoding="async" referrerpolicy="no-referrer">
    ${source}</div>${fallback}`;
}
// A missing or retired photo must never turn into a misleading substitute.
document.addEventListener('error', event => {
  const img = event.target;
  if (img.matches?.('.art .primary')) img.closest('.art').remove();
}, true);
document.addEventListener('load', event => {
  const img = event.target;
  if (!img.matches?.('.art .primary')) return;
  const art = img.parentElement;
  if (!art) return;
  if (img.naturalWidth < 64 || img.naturalHeight < 48) {
    art.remove();
    return;
  }
  if (art.classList.contains('poster') || img.naturalWidth < img.naturalHeight) {
    art.classList.add('poster');
    const backdrop = img.cloneNode(false);
    backdrop.className = 'backdrop';
    backdrop.alt = '';
    backdrop.setAttribute('aria-hidden','true');
    art.prepend(backdrop);
  }
  art.classList.add('loaded');
}, true);
function heart(e) {
  const active = saved.has(e.id);
  return `<button type="button" data-save="${esc(e.id)}" class="heart" aria-label="${active ? '取消收藏' : '收藏'}${esc(e.title)}" aria-pressed="${active}">${icon('heart')}</button>`;
}
function when(e) {
  if (!e.sessions) return '常設景點';
  const s = e.slot ?? e.sessions[0];
  if (s.range) {
    if (s.start <= today()) {
      const end = s.end.slice(0,4) === today().slice(0,4) ? shortDay(s.end) : dateString(s.end);
      return `活動至 ${end}`;
    }
    return `${dateString(s.start)} – ${shortDay(s.end)}`;
  }
  return (s.start.slice(0,4) !== today().slice(0,4) ? s.start.slice(0,4) + '/' : '') + dateLabel(s.start);
}
function addressLink(e, css='') {
  const url = e.street
    ? 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(e.address)
    : safeUrl(e.contact || e.url);
  const label = e.street ? e.address : e.address + '（詳細地址請洽主辦）';
  return `<a class="${css}" href="${url}" target="_blank" rel="noopener noreferrer" aria-label="${e.street ? '在地圖開啟' : '查看主辦公告'}，${esc(label)}">${esc(label)} ${icon('external')}</a>`;
}
const priceClass = e => e.price === '免費' ? 'free' : e.price === '付費' ? 'paid' : 'unknown';
const settingIcon = e => e.setting === '室內' ? 'home' : e.setting === '待確認' ? 'info' : 'sun';
const settingLabel = e => e.setting === '待確認' ? '場地待確認' : e.setting;
function card(e) {
  const count = e.sessions?.length || 0;
  const note = count > 1 ? '多場次' : e.slot.range && e.notes.includes('非每日') ? '非每日' : '';
  const title = e.title.includes('朗朗故事樹/') ? '朗朗故事樹・親子繪本共讀' : e.title;
  return `<article class="card">
    <div class="media">${picture(e)}
      <span class="badge ${priceClass(e)}">${e.price === '待確認' ? '費用待確認' : esc(e.price)}</span>${heart(e)}
    </div>
    <div class="body">
      <div class="tags"><span>${icon('pin')}${esc(e.locality)}</span><span>${icon(settingIcon(e))}${esc(settingLabel(e))}</span><span>${esc(e.category)}</span></div>
      <h3><button type="button" class="open-card" data-open="${esc(e.id)}">${esc(title)}</button></h3>
      <p>${icon('calendar')}<span>${when(e)}　${esc(e.slot.time)}</span>${note ? '<small>' + note + '</small>' : ''}</p>
      <p class="venue">${icon('pin')}<span>${esc(e.venue)}</span></p>
      ${addressLink(e,'map-link')}
    </div>
  </article>`;
}
function render(reset = true) {
  if (!loaded) return;
  const url = new URL(location.href);
  if (state.locality && state.view === 'explore') url.searchParams.set('area', state.locality);
  else url.searchParams.delete('area');
  if (state.category === '百貨賣場' && state.view === 'explore') url.searchParams.set('venue', 'mall');
  else url.searchParams.delete('venue');
  if (url.href !== location.href) history.replaceState(null, '', url);
  if (reset) pageSize = 12;
  events = upcoming(all,dateTimeTW());
  controls();
  const base = filterBase(events,state,saved);
  showMonth(base);
  const span = dateSpan(state.date,today());
  const matches = base.map(e => ({...e,slot:matchingSlot(e,span)})).filter(e => e.slot);
  const displayed = sortResults(matches,state.sort,today());
  const cal = state.view === 'calendar', bookmarks = state.view === 'saved';
  const hasFilter = state.city || state.price || state.setting || state.category || state.q || (!cal && state.date);
  $('#heading').textContent = cal ? dateLabel(state.date) : bookmarks ? '我的收藏' :
    state.category === '百貨賣場' ? '百貨賣場' : hasFilter ? '搜尋結果' : '探索活動';
  $('#total').textContent = `共 ${displayed.length} 項`;
  const info = $('#applied');
  info.hidden = !hasFilter && !bookmarks && !cal;
  info.innerHTML = [
    state.q ? `<button type="button" class="token" data-clear="q">${esc(state.q)}${icon('close')}</button>` : '',
    bookmarks ? '<span>收藏會儲存在這台裝置的瀏覽器，活動結束後自動隱藏。</span>' : '',
    hasFilter ? '<button type="button" data-reset>清除篩選</button>' : ''
  ].join('');
  info.hidden = !info.innerHTML;
  const noneSaved = bookmarks && !events.some(e => saved.has(e.id));
  $('#cards').innerHTML = displayed.length ? displayed.slice(0,pageSize).map(card).join('') :
    `<div class="empty">${icon(noneSaved ? 'heart' : 'search')}<h3>${noneSaved ? '還沒有收藏活動' : '找不到符合條件的活動'}</h3><p>${noneSaved ? '在活動照片上點愛心，就能把想去的地方存起來。' : '試試其他日期、地區或關鍵字。'}</p><button type="button" ${noneSaved || (cal && !hasFilter) ? 'data-explore' : 'data-reset'}>${noneSaved || (cal && !hasFilter) ? '探索活動' : '清除篩選'}</button></div>`;
  $('#cards').setAttribute('aria-busy','false');
  $('#more').hidden = displayed.length <= pageSize;
  const status = $('#status');
  status.hidden = !updated;
  if (updated) status.innerHTML = icon('refresh') + `${shortDay(updated.slice(0,10))} ${updated.slice(11,16)} 更新`;
  const stale = updated && addDays(updated.slice(0,10), 7) < today();
  const notices = [];
  if (!all.length) notices.push('活動資料暫時無法載入，請稍後再試。');
  else if (!updated) notices.push('活動資料暫時無法載入，目前只顯示常設景點。');
  else if (failed.length) {
    const names = [...new Set(failed.map(feed => providers[feed] || '文化部'))].join('、');
    notices.push(esc(names) + '的資料尚未更新，請先向主辦單位確認。');
  }
  if (stale) notices.push('活動資料已超過一週未更新，請先確認場次。');
  $('#notice').hidden = !notices.length;
  $('#notice').innerHTML = notices.join(' ') + ' <button type="button" data-retry>重新載入</button>';
}
function clearFilters() {
  const date = state.view === 'calendar' ? state.date : '';
  Object.assign(state, defaults, {date});
  $('#keyword').value = '';
  render();
}
function navigate(view, reset=false) {
  state.view = view;
  if (view === 'calendar') {
    state.date = dateSpan(state.date, today())[0] || today();
    month = state.date.slice(0, 8) + '01';
  } else state.date = '';
  document.body.dataset.view = view;
  if (reset) clearFilters();
  else render();
}
function toast(text) {
  const el = $('#toast');
  if (panel.open) panel.append(el);
  else document.body.append(el);
  el.textContent = text;
  el.classList.add('visible');
  clearTimeout(toast.timeout);
  toast.timeout = setTimeout(() => el.classList.remove('visible'),2100);
}
function toggleSave(id, button) {
  const entry = all.find(e => e.id === id);
  if (!entry) return;
  if (saved.has(id)) saved.delete(id);
  else saved.add(id);
  let message = saved.has(id) ? '已加入我的收藏' : '已取消收藏';
  try { localStorage.setItem(storageKey, JSON.stringify([...saved])); }
  catch { message += '（僅本次瀏覽有效）'; }
  const inPanel = panel.contains(button);
  render(false);
  if (inPanel) button.outerHTML = heart(entry);
  const target = inPanel ? panel : $('#cards');
  Array.from(target.querySelectorAll('[data-save]')).find(b => b.dataset.save === id)?.focus({preventScroll:true});
  toast(message);
}

function showPanel(content, id = '') {
  selectedId = id;
  panel.innerHTML = `<button type="button" class="dismiss" data-close aria-label="關閉">${icon('close')}</button>` + content;
  panel.showModal();
  panel.scrollTop = 0;
}
function showDetails(e) {
  const days = e.days?.length === 7 ? '每日' : '每週' + e.days?.slice().sort((a,b)=>(a+6)%7-(b+6)%7).map(d=>weekday[d]).join('、');
  const range = dateSpan(state.date,today());
  const slot = matchingSlot(e,range) || e.sessions?.[0];
  const description = (s) => `${dateString(s.start)}（${weekday[dayNumber(s.start)]}）${s.range ? ' 至 ' + dateString(s.end) : ''} ${esc(s.time)}`;
  const schedule = e.sessions ? description(slot) +
    (e.sessions.length > 1 ? `<details><summary>查看全部 ${e.sessions.length} 個場次</summary>${e.sessions.map(s=>`<div>${description(s)}</div>`).join('')}</details>` : '') :
      esc(days) + '　' + esc(e.time);
  const row = (glyph,label,html) => `<div class="fact"><dt>${icon(glyph)}${label}</dt><dd>${html}</dd></div>`;
  showPanel(`<div class="detail-art">${picture(e,true)}${heart(e)}</div>
    <div class="details">
    <div class="context">${esc(e.locality)}　·　${esc(e.category)}${!e.sessions ? '　·　常設景點' : ''}</div>
    <h2 id="dialog-title">${esc(e.title)}</h2>
    <p>${esc(e.description)}</p>
    <dl>${row('calendar','時間',schedule)}
      ${row('pin','地點',`<b>${esc(e.venue)}</b><br>${addressLink(e)}`)}
      ${row('ticket','費用',`<strong class="${priceClass(e)}">${esc(e.price)}</strong> ${e.cost !== e.price ? esc(e.cost) : ''}`)}
      ${row(settingIcon(e),'場地',esc(e.setting) + (e.inferredSetting ? '（依場館資訊推估）' : ''))}
      ${row('users','適齡',esc(e.age))}
    </dl>
    <div class="advice"><b>${icon('info')} 行前提醒</b><p>${esc(e.notes)}</p></div>
    <small>資料來源　${esc(e.source)}</small>
    ${e.references?.length ? `<details class="refs"><summary>更多官方參考資料</summary>${e.references.map((url,i)=>`<a href="${safeUrl(url)}" target="_blank" rel="noopener noreferrer">相關網頁 ${i+1} ${icon('external')}</a>`).join('')}</details>` : ''}
    </div>
    <div class="actions"><button type="button" data-share>${icon('share')}分享</button>
    <a target="_blank" href="${safeUrl(e.url)}" rel="noopener noreferrer">查看官方資訊 ${icon('external')}</a></div>`, e.id);
}
function about() {
  showPanel(`<div class="details about">
    <h2 id="dialog-title">資料來源與更新時間</h2>
    <p>活動排定於台灣時間每週三、四、五早上 8 點更新。GitHub Actions 可能因排隊稍晚完成。</p>
    <p>${updated ? '最近一次查詢　' + esc(updated.replace('T',' ').slice(0,16)) : '本次未取得更新時間。'}</p>
    <h3>活動從哪裡來？</h3>
    <p>限期活動取自文化部 iCulture、臺北市立動物園與商場公告。另參考 OPENTIX 兩廳院文化生活等官方頁面，補充票價及入場資訊。常設景點由本站依場館公告整理，開放時間以平日排程為準。</p>
    <p>在「類型」選「百貨賣場」，可查看新光三越、遠東巨城、台茂、尚順、IKEA 等場所的親子活動。部分門市只用圖片或社群貼文公告，本站無法涵蓋所有場次。請留意會員、預約、年齡和消費限制。</p>
    <h3>出門前再確認</h3>
    <p>日期篩選包含有明確場次的活動及展期內可能開放的場館。票價、可預約名額、休館或停辦資訊請以各活動的官方連結為準。場地推估會在活動內頁標示。</p>
    <p>活動圖片取自主辦單位、OPENTIX、文化部與各地場館的公開頁面。點選圖片下方的來源可核對原始資訊。場館或動物照片僅供認識地點與主題，並非當次活動紀錄。若沒有合適圖片，會顯示場館名稱。首頁插畫由 AI 生成。</p>
    <p>收藏只存在目前的瀏覽器，清除網站資料也會清除收藏。</p>
    </div>`);
}
function closeMenus(focus=false) {
  for (const menu of $$('.menu:not([hidden])')) {
    menu.hidden = true;
    menu.previousElementSibling.setAttribute('aria-expanded','false');
    if (focus) menu.previousElementSibling.focus();
  }
}
function toggleMenu(button) {
  const menu = button.nextElementSibling, open = menu.hidden;
  closeMenus();
  if (!open) return;
  menu.hidden = false;
  button.setAttribute('aria-expanded','true');
  menu.style.removeProperty('transform');
  const rect = menu.getBoundingClientRect();
  const dx = Math.max(12 - rect.left, Math.min(0,innerWidth - 12 - rect.right));
  menu.style.transform = `translateX(${dx}px)`;
}
function goHome() {
  if (location.hash !== '#explore') location.hash='explore';
  else navigate('explore',true);
}
function route() {
  const hash = location.hash.slice(1), view = views.includes(hash) ? hash : 'explore';
  if (panel.open) panel.close();
  const params = new URLSearchParams(location.search);
  const initialArea = params.get('area');
  const retail = view === 'explore' && !hash.startsWith('event=') && params.get('venue') === 'mall';
  const match = view === 'explore' && !hash.startsWith('event=') &&
    all.find(e => e.locality === initialArea);
  if (match || retail) {
    Object.assign(state, defaults, {city:match?.city || '', locality:match?.locality || '', category:retail ? '百貨賣場' : ''});
    $('#keyword').value = '';
    navigate(view);
  } else navigate(view, true);
  scrollTo(0,0);
  if (hash.startsWith('event=')) {
    const event = events.find(e => e.id === hash.slice(6));
    if (event) showDetails(event);
    else toast('活動已結束或暫時沒有資料');
  }
}
async function share() {
  const e = events.find(e=>e.id === selectedId);
  if (!e) return;
  const url = new URL(location.hostname.endsWith('.github.io')
    ? 'https://kids-dayout-tw.vercel.app/' : location.pathname, location.origin);
  url.hash = 'event=' + e.id;
  try {
    if (navigator.share) await navigator.share({title:e.title,url:url.href});
    else {
      await navigator.clipboard.writeText(url.href);
      toast('活動連結已複製');
    }
  } catch (error) {
    if (error.name !== 'AbortError') window.prompt('複製活動連結', url.href);
  }
}
document.addEventListener('click', event => {
  const el = event.target.closest('button');
  if (!event.target.closest('.picker')) closeMenus();
  if (event.target === panel) {
    const box = panel.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) panel.close();
  }
  if (!el) return;
  const d = el.dataset;
  if (d.toggle) return toggleMenu(el);
  if (d.option) {
    state[d.option] = d.value;
    render();
    $(`[data-toggle="${d.option}"]`).focus({preventScroll:true});
  } else if (d.city !== undefined) {
    state.city = Number(d.city) ? cities[d.city] : '';
    state.locality = '';
    render();
    $(`[data-city="${d.city}"]`).focus({preventScroll:true});
  } else if (d.area !== undefined) {
    state.locality = d.area;
    render();
    $('#districts [aria-pressed="true"]').focus({preventScroll:true});
  } else if (d.day) {
    state.date = d.day;
    month = d.day.slice(0,8) + '01';
    render();
  } else if (d.shift) {
    const target = parseDay(month);
    target.setUTCMonth(target.getUTCMonth()+Number(d.shift));
    month = dayKey(target);
    state.date = month < today() ? today() : month;
    render();
  } else if ('reset' in d) clearFilters();
  else if ('clear' in d) {
    state.q = $('#keyword').value = '';
    render();
  } else if ('retry' in d) loadData();
  else if ('explore' in d) goHome();
  else if (d.open) showDetails(events.find(e => e.id === d.open));
  else if (d.save) toggleSave(d.save, el);
  else if ('share' in d) share();
  else if ('close' in d) panel.close();
  else if (el.id === 'status' || el.id === 'about') about();
  else if (el.id === 'more') {
    pageSize += 12;
    render(false);
    $$('.open-card')[pageSize - 12]?.focus({preventScroll:true});
  }
});
document.addEventListener('keydown',e => { if (e.key === 'Escape') closeMenus(true); });
document.addEventListener('focusin',e => { if (!e.target.closest('.picker')) closeMenus(); });
$('#choices').addEventListener('change', e => {
  if (e.target.type === 'date' && e.target.validity.valid) {
    state.date = e.target.value;
    render();
  }
});
$('#search').addEventListener('submit', e => {
  e.preventDefault();
  state.q = $('#keyword').value.trim();
  render();
  $('#results').scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'});
});
$('#keyword').addEventListener('input', e => {
  if (!e.target.value && state.q) {
    state.q = '';
    render();
  }
});
panel.addEventListener('close', () => {
  const toastEl = $('#toast');
  if (toastEl) document.body.append(toastEl);
  selectedId = '';
  if (location.hash.startsWith('#event=')) history.replaceState(null,'',location.pathname);
});
window.addEventListener('hashchange',route);
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'visible' && loaded && !panel.open && lastLoad !== today()) loadData();
});
async function fetchJSON(path) {
  const res = await fetch(path, {cache:'no-cache'});
  if (!res.ok) throw new Error(res.status);
  return res.json();
}
async function loadData() {
  const [timed, places, photos] = await Promise.allSettled([
    fetchJSON('./data/events.json'), fetchJSON('./data/places.json'), fetchJSON('./data/photos.json')
  ]);
  const snapshot = timed.value;
  let guides = places.value || [];
  const live = snapshot?.events || [];
  // Combine an official listing and its venue guide when they describe the very same exhibit.
  const hakka = live.find(e => e.title.includes('客庄遊樂去') && e.city === '苗栗');
  if (hakka) {
    const guide = guides.find(e => e.id === 'hakka-kids');
    if (guide) {
      Object.assign(hakka, {address:guide.address,days:guide.days,age:guide.age,notes:guide.notes + ' ' + hakka.notes});
      guides = guides.filter(g => g !== guide);
    }
  }
  all = [...live, ...guides].map(e => ({...withLocation(e), photo:officialPhoto(e, photos.value)}));
  updated = snapshot?.updatedAt || '';
  failed = snapshot?.unavailableFeeds || [];
  if (!places.value) failed.push('places');
  lastLoad = today();
  if (!loaded) {
    loaded = true;
    route();
  } else render(false);
}
loadData();
