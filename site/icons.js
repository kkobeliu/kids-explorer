// Stroke icons share a 24-pixel viewBox.
const shapes = {
  compass:'<circle cx="12" cy="12" r="9.5"/><path d="m16.4 7.6-2.6 6.2-6.2 2.6 2.6-6.2z"/>',
  calendar:'<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7.5 3v4m9-4v4M4 10h16M8 14h.1M12 14h.1M16 14h.1M8 17.5h.1M12 17.5h.1"/>',
  heart:'<path d="M20.4 5.7c-2.4-2.5-6.6-2.1-8.4.9C10.1 3.6 5.9 3.2 3.6 5.7c-4.6 5.1.2 10.2 8.4 15 8.2-4.8 13-9.9 8.4-15Z"/>',
  down:'<path d="m6 9 6 6 6-6"/>',
  right:'<path d="m9 6 6 6-6 6"/>',
  left:'<path d="m15 6-6 6 6 6"/>',
  search:'<circle cx="10.5" cy="10.5" r="7.4"/><path d="m16 16 5 5"/>',
  pin:'<path d="M20 10c0 5.8-8 12-8 12S4 15.8 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.8"/>',
  ticket:'<path d="M2.5 9.5V6a1 1 0 0 1 1-1h17a1 1 0 0 1 1 1v3.5a2.5 2.5 0 0 0 0 5V18a1 1 0 0 1-1 1h-17a1 1 0 0 1-1-1v-3.5a2.5 2.5 0 0 0 0-5M15 6v1m0 4v2m0 4v1"/>',
  home:'<path d="M2 11 12 2l10 9M4.5 9v11a1 1 0 0 0 1 1H10v-7h4v7h4.5a1 1 0 0 0 1-1V9"/>',
  sun:'<circle cx="12" cy="12" r="4.6"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>',
  grid:'<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>',
  sort:'<path d="M7 20V4m-4 4 4-4 4 4M17 4v16m-4-4 4 4 4-4"/>',
  refresh:'<path d="M20 10a8 8 0 0 0-14-4L3 9m0-5v5h5m-4 5a8 8 0 0 0 14 4l3-3m0 5v-5h-5"/>',
  close:'<path d="m6 6 12 12M6 18 18 6"/>',
  info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.2"/>',
  check:'<path d="m4 12 5 5L20 6"/>',
  external:'<path d="M20 4H12m8 0v8m-9 1 9-9M8 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
  clock:'<circle cx="12" cy="12" r="9.4"/><path d="M12 6.5V12l4 2"/>',
  share:'<path d="m12 2-4 4m4-4 4 4M12 2v12M7 10H4v11h16V10h-3"/>',
  users:'<circle cx="9" cy="8" r="4"/><path d="M2 21v-2a6 6 0 0 1 6-5h2a6 6 0 0 1 6 5v2m0-17a4 4 0 0 1 0 8m2 3a5 5 0 0 1 4 5v1"/>'
};
export const icon = name => `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${shapes[name]}</svg>`;
