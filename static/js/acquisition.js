// Keep campaign dimensions under GA4's control. Never send form values or lead IDs.
(() => {
  if (window.RadarAcquisition) return;
  const allow = !navigator.globalPrivacyControl && navigator.doNotTrack !== '1'
    && window.CURRENT_USER?.tier !== 'admin' && !location.pathname.startsWith('/admin');
  const savedKey = 'radar_budget_v1';
  const visitKey = 'radar_visit_v1';
  const read = key => { try { return localStorage.getItem(key); } catch (_) { return null; } };
  const write = (key, value) => {
    try {
      if (value === null) localStorage.removeItem(key);
      else localStorage.setItem(key, value);
      return true;
    } catch (_) { return false; }
  };
  const budget = document.querySelector('[data-budget]')?.dataset.budget;
  function send(name, params = {}) {
    if (!allow) return;
    try {
      window.gtag?.('event', name, budget ? { budget_code: budget, ...params } : params);
    } catch (_) { /* A tag must not block the form or the link. */ }
  }
  const sent = new Set();
  window.RadarAcquisition = {
    lead(data, ui) {
      if (data?.ok !== true || !Number.isSafeInteger(data.lead_id) || data.lead_id < 1 ||
          sent.has(data.lead_id) || !['seo_form','guest_form','zalo_form'].includes(ui)) return;
      sent.add(data.lead_id);
      send('generate_lead', { ui_location: ui });
    }
  };
  // Count a return on a different Vietnam calendar day, not every tab or reload.
  if (allow) {
    const today = Math.floor((Date.now() + 7 * 3600000) / 86400000);
    const before = Number(read(visitKey));
    if (today !== before && write(visitKey, String(today)) && before > 0 && before < today) {
      send('radar_return', { days_since_visit: Math.min(today - before, 365) });
    }
    if (budget) send('budget_view');
    if (/^\/listing\/\d+\/?$/.test(location.pathname)) send('listing_detail_view');
  }
  const button = document.querySelector('[data-budget-save]');
  if (button) {
    const path = button.dataset.budgetSave;
    const update = () => {
      const on = read(savedKey) === path;
      button.textContent = on ? 'Bỏ lưu bộ lọc' : 'Lưu bộ lọc trên máy này';
      button.setAttribute('aria-pressed', String(on));
    };
    button.parentElement.hidden = false;
    update();
    button.addEventListener('click', () => {
      const remove = read(savedKey) === path;
      const ok = write(savedKey, remove ? null : path);
      update();
      button.nextElementSibling.textContent = !ok ? 'Trình duyệt đang chặn lưu trữ.'
        : remove ? 'Đã bỏ lưu.' : 'Đã lưu. Bạn có thể mở lại trên trang chủ Radar.';
      if (ok) send(remove ? 'budget_unsave' : 'budget_save');
    });
  }
  const restore = document.querySelector('[data-budget-restore]');
  function updateRestore() {
    if (!restore) return;
    const saved = read(savedKey);
    restore.hidden = true;
    restore.style.display = 'none';
    if (!saved) return;
    try {
      const url = new URL(saved, location.origin);
      const target = Array.from(document.querySelectorAll('[data-budget-open]'))
        .find(link => link.pathname === url.pathname);
      if (target && url.origin === location.origin && url.hash === '#ngan-sach' &&
          [...url.searchParams.keys()].every(key => ['view','kind','ward'].includes(key))) {
        restore.href = url.pathname + url.search + url.hash;
        restore.textContent = 'Đã lưu · ' + target.textContent + ' →';
        restore.hidden = false;
        restore.style.removeProperty('display');
      }
    } catch (_) { /* Ignore corrupt preferences. */ }
  }
  if (restore) {
    updateRestore();
    window.addEventListener('pageshow', updateRestore);
    window.addEventListener('storage', updateRestore);
  }
  document.addEventListener('click', event => {
    const link = event.target.closest?.('a');
    if (!link) return;
    if (link === restore) send('budget_restore');
    else if (link.dataset.budgetOpen) send('budget_open', { budget_code: link.dataset.budgetOpen });
    else if (budget && link.dataset.trackCta?.startsWith('budget_')) {
      send(link.dataset.trackCta === 'budget_listing' ? 'budget_listing_open' : 'budget_filter',
        { ui_location: link.dataset.trackCta });
    }
  });
})();
