const STATUS = {
  new: { label: 'Chờ xử lý', cls: 'status-new' },
  called: { label: 'Đang tư vấn', cls: 'status-called' },
  viewing: { label: 'Đi xem đất', cls: 'status-viewing' },
  deposit: { label: 'Chốt cọc', cls: 'status-deposit' },
  cancelled: { label: 'Hủy', cls: 'status-cancelled' }
};
const STATUS_KEYS = Object.keys(STATUS);
const SOURCE_NAMES = { facebook: 'Facebook', guland: 'Guland', batdongsan: 'BDS.vn' };
const PTYPES = { dat_nen: 'Đất', nha_dat: 'Nhà đất', nha_tro: 'Nhà trọ', chung_cu: 'Chung cư' };
const PLACEHOLDER = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='640' height='420' viewBox='0 0 640 420'%3E%3Crect width='640' height='420' fill='%23eef2f7'/%3E%3Cpath d='M250 250l55-72 44 57 25-32 66 82H204z' fill='%2394a3b8'/%3E%3Ccircle cx='392' cy='150' r='24' fill='%2394a3b8'/%3E%3C/svg%3E";
const ADMIN_THEME_KEY = 'radar_admin_theme';
const ADMIN_PANEL_SLUGS = Object.assign({
  crm: 'crm',
  quality: 'data-quality',
  crawl: 'facebook-crawl',
  training: 'ai-training',
  infra: 'infrastructure',
  users: 'users',
  growth: 'tang-truong',
}, window.ADMIN_CONTROL_ROOM_PANEL_SLUGS || {});
const ADMIN_SLUG_TO_PANEL = Object.entries(ADMIN_PANEL_SLUGS).reduce((acc, [panel, slug]) => {
  acc[slug] = panel;
  return acc;
}, {});
const ADMIN_CLIENT_CACHE_TTL_MS = 10000;
const adminClientCache = new Map();

let leadTimer = null;
let activeQualityTab = 'dups';
let activeInfraFilter = 'timeline';
let duplicateGroupState = new Map();
let duplicatePairModeGroups = new Set();
let crawlProfiles = [];
let crawlSummary = {};
let crawlDuplicateComparisons = [];
let crawlCityFilter = '';
let apifyTokens = [];
let apifyTokensExpanded = false;
let dataQualitySummary = {};
let crawlMode = 'first';
let crawlPollTimer = null;
let activeCrawlJobId = null;
let adminToastSeq = 0;
let adminToastDepth = 0;

function initAdminTheme() {
  const saved = localStorage.getItem(ADMIN_THEME_KEY) || 'light';
  document.documentElement.setAttribute('data-theme', saved);
}

function toggleAdminTheme() {
  const current = document.documentElement.getAttribute('data-theme') || 'light';
  const next = current === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  localStorage.setItem(ADMIN_THEME_KEY, next);
  if (document.getElementById('panel-growth')?.classList.contains('active')) loadGrowth();
}

function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
}

function cloneAdminPayload(value) {
  return value == null ? value : JSON.parse(JSON.stringify(value));
}

function clearAdminClientCache() {
  adminClientCache.clear();
}

async function fetchJSON(url, options = {}) {
  const clean = new URL(url, window.location.href);
  clean.username = '';
  clean.password = '';
  const method = String(options.method || 'GET').toUpperCase();
  const isPoll = clean.pathname.includes('/admin/api/facebook-crawl/jobs/');
  const isCachedAdminGet = method === 'GET' && clean.pathname.startsWith('/admin/api/') && !isPoll;
  const cacheKey = isCachedAdminGet ? clean.toString() : '';
  if (isCachedAdminGet) {
    const cached = adminClientCache.get(cacheKey);
    if (cached && Date.now() - cached.ts <= ADMIN_CLIENT_CACHE_TTL_MS) {
      if (cached.promise) return cloneAdminPayload(await cached.promise);
      return cloneAdminPayload(cached.data);
    }
  } else if (method !== 'GET') {
    clearAdminClientCache();
  }
  const shouldToast = !options.silent && !isPoll && adminToastDepth === 0;
  const toast = shouldToast
    ? showAdminToast(method === 'GET' ? 'Đang tải dữ liệu' : 'Đang xử lý tác vụ', 'loading', { sticky: true })
    : null;
  try {
    const pending = fetch(clean.toString(), options).then(async res => {
      if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
      return res.json();
    });
    if (isCachedAdminGet) adminClientCache.set(cacheKey, { ts: Date.now(), promise: pending });
    const data = await pending;
    if (isCachedAdminGet) adminClientCache.set(cacheKey, { ts: Date.now(), data: cloneAdminPayload(data) });
    if (toast) updateAdminToast(toast, method === 'GET' ? 'Đã tải dữ liệu' : 'Đã xử lý xong', 'success');
    return data;
  } catch (error) {
    if (isCachedAdminGet) adminClientCache.delete(cacheKey);
    if (toast) updateAdminToast(toast, `Tác vụ lỗi: ${formatAdminError(error)}`, 'error', { delay: 5200 });
    throw error;
  }
}

function ensureToastRoot() {
  let root = document.getElementById('adminToastRoot');
  if (!root) {
    root = document.createElement('div');
    root.id = 'adminToastRoot';
    root.className = 'admin-toast-root';
    root.setAttribute('aria-live', 'polite');
    root.setAttribute('aria-atomic', 'false');
    document.body.appendChild(root);
  }
  return root;
}

function ensureAdminLoadingOverlay() {
  let overlay = document.getElementById('adminLoadingOverlay');
  if (!overlay) {
    overlay = document.createElement('div');
    overlay.id = 'adminLoadingOverlay';
    overlay.className = 'admin-main-loading';
    overlay.setAttribute('aria-hidden', 'true');
    overlay.innerHTML = `
      <div class="admin-main-loading-box" role="status" aria-live="polite">
        <span class="admin-main-loading-spinner"></span>
        <strong>Đang tải dữ liệu...</strong>
        <small>Vui lòng đợi trong giây lát</small>
      </div>
    `;
    (document.querySelector('.admin-main') || document.body).appendChild(overlay);
  }
  return overlay;
}

function syncAdminLoadingOverlay() {
  const active = document.querySelectorAll('.admin-toast.loading').length > 0;
  const overlay = active ? ensureAdminLoadingOverlay() : document.getElementById('adminLoadingOverlay');
  const main = document.querySelector('.admin-main');
  if (main) main.setAttribute('aria-busy', active ? 'true' : 'false');
  if (!overlay) return;
  overlay.classList.toggle('active', active);
  overlay.setAttribute('aria-hidden', active ? 'false' : 'true');
}

function showAdminToast(message, type = 'loading', options = {}) {
  const root = ensureToastRoot();
  const toast = document.createElement('div');
  toast.className = `admin-toast ${type}`;
  toast.dataset.toastId = String(++adminToastSeq);
  toast.innerHTML = `
    <span class="admin-toast-dot"></span>
    <span class="admin-toast-text">${esc(message)}</span>
  `;
  root.prepend(toast);
  if (!options.sticky && type !== 'loading') {
    setTimeout(() => dismissAdminToast(toast), options.delay || 2400);
  }
  syncAdminLoadingOverlay();
  return toast;
}

function updateAdminToast(toast, message, type = 'success', options = {}) {
  if (!toast) return;
  toast.className = `admin-toast ${type}`;
  const text = toast.querySelector('.admin-toast-text');
  if (text) text.textContent = message;
  if (!options.sticky && type !== 'loading') {
    setTimeout(() => dismissAdminToast(toast), options.delay || 2400);
  }
  syncAdminLoadingOverlay();
}

function dismissAdminToast(toast) {
  if (!toast || !toast.parentNode) return;
  toast.classList.add('leaving');
  setTimeout(() => {
    toast.remove();
    syncAdminLoadingOverlay();
  }, 180);
}

function formatAdminError(error) {
  const msg = String(error?.message || error || 'Không rõ lỗi');
  return msg.length > 150 ? `${msg.slice(0, 150)}...` : msg;
}

async function withAdminToast(loadingMessage, task, successMessage = 'Hoàn tất', errorMessage = 'Có lỗi xảy ra') {
  const toast = showAdminToast(loadingMessage, 'loading', { sticky: true });
  try {
    adminToastDepth += 1;
    const result = await task();
    updateAdminToast(toast, successMessage, 'success');
    return result;
  } catch (error) {
    console.error(error);
    updateAdminToast(toast, `${errorMessage}: ${formatAdminError(error)}`, 'error', { delay: 5200 });
    return null;
  } finally {
    adminToastDepth = Math.max(0, adminToastDepth - 1);
  }
}

function money(v) {
  if (v === null || v === undefined || v === '') return '-';
  return `${Number(v).toLocaleString('vi-VN', { maximumFractionDigits: 2 })} tỷ`;
}

function area(v) {
  if (v === null || v === undefined || v === '') return '-';
  return `${Number(v).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} m²`;
}

function ppm2(v) {
  if (v === null || v === undefined || v === '') return '-';
  const n = Number(v);
  if (!Number.isFinite(n) || n <= 0) return '-';
  return `${n.toLocaleString('vi-VN', { maximumFractionDigits: 1 })} tr/m²`;
}

function formatAuditValue(v) {
  if (v === null || v === undefined || v === '') return '-';
  if (typeof v === 'number') return v.toLocaleString('vi-VN', { maximumFractionDigits: 3 });
  return String(v);
}

function shortDate(v) {
  return (v || '').replace('T', ' ').slice(0, 16) || '-';
}

function normalizePanelName(name) {
  return ADMIN_PANEL_SLUGS[name] ? name : 'crm';
}

function panelSlug(name) {
  return ADMIN_PANEL_SLUGS[normalizePanelName(name)] || 'crm';
}

function panelUrl(name) {
  return `/admin/${panelSlug(name)}`;
}

function panelFromLocation() {
  const path = window.location.pathname.replace(/\/+$/, '');
  if (path === '/admin' || path === '/admin/control-room') {
    return 'crm';
  }
  const match = path.match(/\/admin(?:\/control-room)?\/([^/]+)$/);
  if (match) {
    const slug = decodeURIComponent(match[1]);
    if (ADMIN_SLUG_TO_PANEL[slug]) return ADMIN_SLUG_TO_PANEL[slug];
  }
  const initial = window.ADMIN_INITIAL_PANEL || document.body?.dataset.adminInitialPanel || 'crm';
  return normalizePanelName(initial);
}

function syncPanelUrl(name) {
  if (!window.history?.pushState) return;
  const nextPath = panelUrl(name);
  if (window.location.pathname === nextPath) return;
  history.pushState({ adminPanel: normalizePanelName(name) }, '', nextPath);
}

function switchPanel(name, options = {}) {
  name = normalizePanelName(name);
  const currentPanel = document.querySelector('.workspace-panel.active')?.id?.replace('panel-', '');
  if (currentPanel === 'crawl' && name !== 'crawl'
      && window.RadarFacebookCrawlAdmin?.canLeave() === false) {
    return;
  }
  document.querySelectorAll('.nav-item').forEach(btn => btn.classList.toggle('active', btn.dataset.panel === name));
  document.querySelectorAll('.workspace-panel').forEach(panel => panel.classList.toggle('active', panel.id === `panel-${name}`));
  if (options.updateUrl !== false) syncPanelUrl(name);
  const panelLabels = { crm: 'CRM', quality: 'Quality', training: 'AI Training', infra: 'Hạ tầng', users: 'Users', crawl: 'Facebook Crawl' };
  panelLabels.growth = 'Tăng trưởng';
  let loader = null;
  if (name === 'crm') loader = loadLeads;
  if (name === 'quality') {
    loader = async () => {
      await loadDataQualitySummary();
      if (activeQualityTab === 'dups') await loadDuplicates();
      else if (activeQualityTab === 'blacklist') await loadBlacklist();
      else await loadDataQualityQueue(activeQualityTab);
    };
  }
  if (name === 'training') loader = () => loadTrainingItems(false);
  if (name === 'infra') loader = async () => {
    void loadRadarAskMetrics();
    void loadRadarAskSettings();
    return loadInfraItems();
  };
  if (name === 'users') loader = loadUsers;
  if (name === 'crawl') {
    loader = () => window.RadarFacebookCrawlAdmin?.loadCurrentView();
  }
  if (name === 'growth') loader = loadGrowth;
  if (loader) {
    withAdminToast(`Đang mở ${panelLabels[name] || 'tab'}`, loader, `Đã mở ${panelLabels[name] || 'tab'}`, 'Không tải được tab');
  }
}

// â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
// Facebook crawl manager
// â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

function crawlProfileLabel(p) {
  const name = p.broker_name || p.url.replace('https://www.facebook.com/', '');
  return `${name}${p.city ? ' · ' + p.city : ''}`;
}

function readCrawlTableState() {
  document.querySelectorAll('#crawlProfileRows tr[data-url]').forEach(row => {
    const p = crawlProfiles.find(x => x.url === row.dataset.url);
    if (!p) return;
    p.active = !!row.querySelector('[data-crawl-field="active"]')?.checked;
    p.broker_name = row.querySelector('[data-crawl-field="broker_name"]')?.value.trim() || '';
    p.city = row.querySelector('[data-crawl-field="city"]')?.value.trim() || '';
    p.daily_limit = Number(row.querySelector('[data-crawl-field="daily_limit"]')?.value || p.daily_limit || 20);
    p.tier = p.daily_limit;
    p.range_days = Number(row.querySelector('[data-crawl-field="range_days"]')?.value || p.range_days || 7);
    p.crawl_every_days = Number(row.querySelector('[data-crawl-field="crawl_every_days"]')?.value || p.crawl_every_days || 1);
  });
}

async function loadCrawlConfig() {
  const data = await fetchJSON('/admin/api/facebook-crawl/config');
  crawlProfiles = data.profiles || [];
  crawlDuplicateComparisons = data.duplicate_comparisons || [];
  crawlSummary = data.summary || {};
  apifyTokens = data.apify_tokens || [];
  renderCrawlStats(crawlSummary);
  renderCrawlOps(crawlSummary.ops || {});
  renderApifyTokens();
  renderCrawlCityFilter();
  renderCrawlDuplicateRecommendations();
  renderCrawlProfiles();
  renderCrawlRunSelect();
  if (data.summary?.active_job?.id) {
    activeCrawlJobId = data.summary.active_job.id;
    renderCrawlJob(data.summary.active_job);
    startCrawlPolling(activeCrawlJobId);
  }
}

function renderApifyTokens() {
  const body = document.getElementById('apifyTokenRows');
  renderApifyTokenShell();
  if (!body) return;
  if (!apifyTokens.length) {
    body.innerHTML = `<tr><td colspan="7"><div class="empty">Chưa có key trong pool. Nếu trống, crawler sẽ dùng APIFY_TOKEN từ .env.</div></td></tr>`;
    return;
  }
  body.innerHTML = apifyTokens.map(t => {
    const pct = t.monthly_quota ? Math.min(100, Math.round((Number(t.used_this_month || 0) / Number(t.monthly_quota)) * 100)) : 0;
    const warn = Number(t.remaining || 0) <= 100 ? 'warn' : '';
    return `
      <tr data-token-id="${esc(t.id)}">
        <td data-label="Bật">
          <label class="crawl-switch">
            <input type="checkbox" ${t.active ? 'checked' : ''} onchange="toggleApifyToken('${esc(t.id)}', this.checked)">
            <span></span>
          </label>
        </td>
        <td data-label="Key"><strong>${esc(t.label)}</strong><br><small>${esc(t.token_mask)}</small></td>
        <td data-label="Quota">${Number(t.monthly_quota || 0).toLocaleString('vi-VN')}</td>
        <td data-label="Đã dùng">
          <div class="apify-usage"><span style="width:${pct}%"></span></div>
          <small>${Number(t.used_this_month || 0).toLocaleString('vi-VN')} post · ${esc(t.month || '')}</small>
        </td>
        <td data-label="Còn lại"><strong class="${warn}">${Number(t.remaining || 0).toLocaleString('vi-VN')}</strong></td>
        <td data-label="Trạng thái">${t.last_error ? `<span class="crawl-error">${esc(t.last_error)}</span>` : `<span class="ok-text">OK</span>`}<br><small>${esc(shortDate(t.last_used_at))}</small></td>
        <td data-label="Thao tác" class="apify-token-actions">
          <button class="icon-btn" onclick="resetApifyTokenUsage('${esc(t.id)}')">Reset</button>
          <button class="icon-btn danger" onclick="deleteApifyToken('${esc(t.id)}')">Xóa</button>
        </td>
      </tr>
    `;
  }).join('');
}

function apifyTokenStats() {
  const total = apifyTokens.length;
  const active = apifyTokens.filter(t => t.active).length;
  const used = apifyTokens.reduce((sum, t) => sum + Number(t.used_this_month || 0), 0);
  const quota = apifyTokens.reduce((sum, t) => sum + Number(t.monthly_quota || 0), 0);
  const remaining = apifyTokens.reduce((sum, t) => sum + Math.max(0, Number(t.remaining || 0)), 0);
  const errors = apifyTokens.filter(t => t.last_error).length;
  const low = apifyTokens.filter(t => t.active && !t.last_error && Number(t.remaining || 0) <= 100).length;
  return { total, active, used, quota, remaining, errors, low };
}

function renderApifyTokenShell() {
  const panel = document.getElementById('apifyTokenPanel');
  const body = document.getElementById('apifyTokenBody');
  const button = document.getElementById('toggleApifyTokensBtn');
  const summary = document.getElementById('apifyTokenSummary');
  const miniStats = document.getElementById('apifyTokenMiniStats');
  const stats = apifyTokenStats();
  if (panel) panel.classList.toggle('is-collapsed', !apifyTokensExpanded);
  if (body) body.hidden = !apifyTokensExpanded;
  if (button) button.textContent = apifyTokensExpanded ? 'Thu gọn' : (stats.total ? 'Quản lý key' : 'Thêm key');
  if (summary) {
    summary.textContent = stats.total
      ? `${stats.active}/${stats.total} key đang bật · còn ${stats.remaining.toLocaleString('vi-VN')} post tháng này`
      : 'Chưa cấu hình key pool, crawler sẽ dùng APIFY_TOKEN từ .env.';
  }
  if (miniStats) {
    const usagePct = stats.quota ? Math.min(100, Math.round((stats.used / stats.quota) * 100)) : 0;
    miniStats.innerHTML = `
      <span><strong>${stats.remaining.toLocaleString('vi-VN')}</strong><small>còn lại</small></span>
      <span><strong>${usagePct}%</strong><small>đã dùng</small></span>
      <span class="${stats.errors ? 'danger' : stats.low ? 'warn' : 'ok'}"><strong>${stats.errors || stats.low || 'OK'}</strong><small>${stats.errors ? 'lỗi key' : stats.low ? 'sắp hết' : 'quota ổn'}</small></span>
    `;
  }
}

function toggleApifyTokensPanel() {
  apifyTokensExpanded = !apifyTokensExpanded;
  renderApifyTokenShell();
}

async function saveApifyToken(payload) {
  const data = await fetchJSON('/admin/api/facebook-crawl/tokens', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  apifyTokens = data.tokens || [];
  renderApifyTokens();
}

async function addApifyToken() {
  const label = document.getElementById('apifyTokenLabel').value.trim();
  const token = document.getElementById('apifyTokenValue').value.trim();
  const monthly_quota = Number(document.getElementById('apifyTokenQuota').value || 950);
  if (!token.startsWith('apify_api_')) return alert('Token Apify chưa đúng định dạng apify_api_...');
  await withAdminToast('Đang thêm Apify key', async () => {
    await saveApifyToken({ label, token, monthly_quota, active: true });
    document.getElementById('apifyTokenLabel').value = '';
    document.getElementById('apifyTokenValue').value = '';
  }, 'Đã thêm Apify key', 'Không thêm được Apify key');
}

async function toggleApifyToken(id, active) {
  const current = apifyTokens.find(t => t.id === id);
  if (!current) return;
  await withAdminToast(active ? 'Đang bật Apify key' : 'Đang tắt Apify key', () => (
    saveApifyToken({ id, label: current.label, monthly_quota: current.monthly_quota, active })
  ), active ? 'Đã bật Apify key' : 'Đã tắt Apify key', 'Không cập nhật được Apify key');
}

async function resetApifyTokenUsage(id) {
  if (!confirm('Reset số post đã dùng tháng này cho key này?')) return;
  await withAdminToast('Đang reset lượt dùng Apify key', async () => {
    const data = await fetchJSON(`/admin/api/facebook-crawl/tokens/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'reset_usage' }),
    });
    apifyTokens = data.tokens || [];
    renderApifyTokens();
  }, 'Đã reset lượt dùng Apify key', 'Không reset được lượt dùng');
}

async function deleteApifyToken(id) {
  if (!confirm('Xóa key Apify này khỏi pool?')) return;
  await withAdminToast('Đang xóa Apify key', async () => {
    const data = await fetchJSON(`/admin/api/facebook-crawl/tokens/${id}`, { method: 'DELETE' });
    apifyTokens = data.tokens || [];
    renderApifyTokens();
  }, 'Đã xóa Apify key', 'Không xóa được Apify key');
}

function renderCrawlStats(summary) {
  const active = crawlProfiles.filter(p => p.active !== false).length;
  const ops = summary.ops || {};
  const last24 = ops.last_24h || {};
  const blockers = ops.lock_blockers || [];
  const sourceErrors = ops.source_errors || [];
  const missingImages = summary.missing_images || {};
  const missingImageRefs = Number(missingImages.missing_image_refs || summary.pending_images || 0);
  const missingImageListings = Number(missingImages.listings_with_missing_images || 0);
  const items = [
    ['Môi giới bật', active, 'đang dùng'],
    ['Tổng môi giới', crawlProfiles.length, 'trong cấu hình'],
    ['Listing FB', summary.facebook_listings || 0, 'đã xử lý'],
    ['Signal', ops.signal_count || 0, 'đang active'],
    ['Tin mới gần nhất', last24.new || 0, 'new'],
    ['Nguồn lỗi', sourceErrors.length || 0, 'cần xem'],
    ['Lock kẹt', blockers.length || 0, 'job'],
    ['Job hiện tại', summary.active_job ? summary.active_job.status : 'Idle', summary.active_job ? summary.active_job.stage : 'sẵn sàng'],
  ];
  items.splice(3, 0, [
    'Ảnh FB thiếu',
    missingImageRefs.toLocaleString('vi-VN'),
    `${missingImageListings.toLocaleString('vi-VN')} listing`,
    missingImageRefs ? 'var(--orange)' : 'var(--green)',
  ]);
  const el = document.getElementById('crawlStats');
  if (!el) return;
  el.innerHTML = items.map((s, idx) => `
    <div class="stat-card">
      <small>${esc(s[0])}</small>
      <div><strong style="color:${s[3] || (idx === 6 && Number(s[1]) ? 'var(--orange)' : idx === 7 && Number(s[1]) ? 'var(--red)' : idx === 8 && s[1] !== 'Idle' ? 'var(--blue)' : 'var(--ink)')}">${esc(s[1])}</strong><span>${esc(s[2])}</span></div>
    </div>
  `).join('');
}

function renderCrawlOps(ops = {}) {
  const el = document.getElementById('crawlOpsPanel');
  if (!el) return;
  const schedule = ops.schedule || {};
  const last = ops.last_run || {};
  const last24 = ops.last_24h || {};
  const source_errors = ops.source_errors || [];
  const lock_blockers = ops.lock_blockers || [];
  const missingImages = crawlSummary.missing_images || {};
  const missingImageRefs = Number(missingImages.missing_image_refs || crawlSummary.pending_images || 0);
  const missingPct = Number(missingImages.missing_pct || 0);
  const scheduleName = schedule.task_name || 'RadarBDS_DailyCrawl';
  const serviceFailed = Boolean(schedule.service_failed);
  const serviceExit = schedule.service_exit_code ? `exit=${schedule.service_exit_code}` : '';
  const serviceResult = schedule.service_result || '';
  const serviceState = schedule.service_state || '';
  const serviceLogHint = schedule.service_log_hint || 'logs/crawl-daily.log';
  const serviceFailureText = [serviceState, serviceResult, serviceExit].filter(Boolean).join(' · ');
  const scheduleOk = schedule.installed && !serviceFailed && (schedule.run_time === '21:00' || String(schedule.next_run_time || '').includes('9:00'));
  const healthClass = serviceFailed || lock_blockers.length ? 'danger' : source_errors.length ? 'warn' : 'ok';
  const serviceAlert = serviceFailed ? `
    <div class="crawl-ops-alert danger">
      <strong>Daily crawl lần gần nhất bị lỗi</strong>
      <span>${esc(serviceFailureText || 'radar-bds-crawl.service failed')} · xem log: <code>${esc(serviceLogHint)}</code></span>
    </div>
  ` : '';
  const sourceList = source_errors.length
    ? source_errors.map(x => `
        <li>
          <strong>${esc(x.source || 'unknown')}</strong>
          <span>${esc(x.status || 'error')} · fetched=${Number(x.fetched || 0)} · new=${Number(x.new || 0)}</span>
          ${x.error_msg ? `<em>${esc(x.error_msg)}</em>` : ''}
        </li>
      `).join('')
    : `<li><strong>OK</strong><span>Không có lỗi nguồn trong các run gần đây.</span></li>`;
  const lockList = lock_blockers.length
    ? lock_blockers.map(x => `
        <li>
          <strong>${esc(x.name || 'lock')}</strong>
          <span>${esc(x.state || 'locked')}${x.pid ? ` · pid=${esc(x.pid)}` : ''}</span>
          ${x.error ? `<em>${esc(x.error)}</em>` : ''}
        </li>
      `).join('')
    : `<li><strong>OK</strong><span>Không có crawl/reprocess lock đang chặn.</span></li>`;

  el.innerHTML = `
    <div class="crawl-ops-head">
      <div>
        <small>Daily Automation</small>
        <strong>${esc(schedule.task_name || scheduleName)}</strong>
      </div>
      <span class="ops-pill ${healthClass}">${lock_blockers.length ? 'Lock đang kẹt' : source_errors.length ? 'Cần xem lỗi nguồn' : 'Đang ổn định'}</span>
    </div>
    <div class="crawl-ops-grid">
      <div class="crawl-ops-card ${scheduleOk ? 'ok' : 'warn'}">
        <small>Lich daily</small>
        <strong>${schedule.installed ? (schedule.run_time || shortDate(schedule.next_run_time) || 'Đã cài') : 'Chưa cài'}</strong>
        <span>${schedule.installed ? `Next: ${esc(schedule.next_run_time || 'chưa rõ')}` : `Cần cài ${esc(scheduleName)} lúc 21:00`}</span>
        ${schedule.error ? `<em>${esc(schedule.error)}</em>` : ''}
      </div>
      <div class="crawl-ops-card">
        <small>Lần chạy gần nhất</small>
        <strong>${last.source ? `${esc(last.source)} · ${esc(last.status || '')}` : 'Chưa có run'}</strong>
        <span>${last.started_at ? `${esc(shortDate(last.started_at))} · new=${Number(last.new || 0)} · fetched=${Number(last.fetched || 0)}` : 'Chưa có crawl_runs'}</span>
      </div>
      <div class="crawl-ops-card">
        <small>Batch gan nhat</small>
        <strong>${Number(last24.new || 0).toLocaleString('vi-VN')} tin mới</strong>
        <span>${Number(last24.runs || 0)} runs · fetched=${Number(last24.fetched || 0).toLocaleString('vi-VN')} · skipped=${Number(last24.skipped || 0).toLocaleString('vi-VN')}</span>
      </div>
      <div class="crawl-ops-card ${missingImageRefs ? 'warn' : 'ok'}">
        <small>Ảnh Facebook còn thiếu</small>
        <strong>${missingImageRefs.toLocaleString('vi-VN')} ảnh</strong>
        <span>${Number(missingImages.listings_with_missing_images || 0).toLocaleString('vi-VN')} listing · ${missingPct.toLocaleString('vi-VN')}% tổng ảnh FB</span>
      </div>
    </div>
    <div class="crawl-ops-lists">
      <div>
        <h3>Lỗi nguồn gần đây</h3>
        <ul>${sourceList}</ul>
      </div>
      <div>
        <h3>Lock crawl/reprocess</h3>
        <ul>${lockList}</ul>
      </div>
    </div>
  `;
  if (serviceFailed) {
    const pill = el.querySelector('.ops-pill');
    if (pill) pill.textContent = 'Daily crawl lỗi';
    const head = el.querySelector('.crawl-ops-head');
    if (head) head.insertAdjacentHTML('afterend', serviceAlert);
    const scheduleCard = el.querySelector('.crawl-ops-card');
    if (scheduleCard) {
      scheduleCard.classList.remove('ok', 'warn');
      scheduleCard.classList.add('danger');
      const strong = scheduleCard.querySelector('strong');
      const span = scheduleCard.querySelector('span');
      if (strong) strong.textContent = 'Lần chạy gần nhất lỗi';
      if (span) span.textContent = `${serviceFailureText || 'service failed'} · log: ${serviceLogHint}`;
    }
  }
}

function qualityFlagLabel(flag) {
  const labels = {
    parsed_discount_as_price: 'Nhầm giảm giá thành giá bán',
    down_payment_as_price: 'Nhầm cọc thành giá bán',
    too_low_absolute_price: 'Giá tuyệt đối quá thấp',
    large_lot_model_risk: 'Rủi ro lô lớn',
    area_dimension_conflict: 'Mâu thuẫn DT/kích thước',
    source_category_conflict: 'Sai loại hình nguồn',
    multi_lot_listing: 'Tin nhiều lô',
    guland_weak_signal: 'Guland signal yếu',
    guland_user_facing_risk: 'Guland cần kiểm tra',
    old_guland_post: 'Guland bài cũ',
    extreme_guland_ppm2: 'Guland giá/m² bất thường',
    suspicious_bait: 'Nghi mồi giá',
    guland_cluster_flood: 'Cụm Guland trùng',
    review_bad_valuation: 'Review định giá sai',
    review_bad_extraction: 'Review bóc tách sai',
    source_quality_recheck: 'Cần QC nguồn',
    test_artifact: 'Tin test'
  };
  return labels[flag] || flag.replaceAll('_', ' ');
}

async function loadDataQualitySummary() {
  const data = await fetchJSON('/admin/api/data-quality/summary');
  dataQualitySummary = data || {};
  renderDataQualitySummary(dataQualitySummary);
}

function renderDataQualitySummary(data = {}) {
  const el = document.getElementById('qualityOverview');
  if (!el) return;
  const images = data.missing_images || {};
  const apify = data.apify_pool || {};
  const crawl = data.crawl_health || {};
  const suppressed = data.suppressed_signals || {};
  const sourceErrors = crawl.source_errors || [];
  const lockBlockers = crawl.lock_blockers || [];
  const tokens = apify.tokens || [];
  const flags = suppressed.by_flag || [];
  const sources = suppressed.by_source || [];
  const missingRefs = Number(images.missing_image_refs || 0);
  const missingListings = Number(images.listings_with_missing_images || 0);
  const remaining = Number(apify.total_remaining || 0);
  const quota = Number(apify.monthly_quota || 0);
  const activeTokens = Number(apify.active_tokens || 0);
  const suppressedTotal = Number(suppressed.total || 0);
  const crawlProblemCount = sourceErrors.length + lockBlockers.length;
  const retryableSources = new Set(['facebook', 'guland']);
  const kpis = [
    {
      cls: missingRefs ? 'warn' : 'ok',
      label: 'Ảnh thiếu',
      value: missingRefs.toLocaleString('vi-VN'),
      note: `${missingListings.toLocaleString('vi-VN')} listing · ${Number(images.missing_pct || 0).toLocaleString('vi-VN')}% tổng ảnh`
    },
    {
      cls: !activeTokens || remaining <= 100 ? 'warn' : 'ok',
      label: 'Apify còn lại',
      value: activeTokens ? remaining.toLocaleString('vi-VN') : 'Chưa có key',
      note: activeTokens ? `${activeTokens} key bật · quota ${quota.toLocaleString('vi-VN')}/tháng` : 'Crawler sẽ cần APIFY_TOKEN env hoặc key pool'
    },
    {
      cls: crawlProblemCount ? 'danger' : 'ok',
      label: 'Nguồn crawl lỗi',
      value: sourceErrors.length.toLocaleString('vi-VN'),
      note: lockBlockers.length ? `${lockBlockers.length} lock đang chặn` : `Run gần nhất: ${shortDate(crawl.last_run?.started_at)}`
    },
    {
      cls: suppressedTotal ? 'warn' : 'ok',
      label: 'Signal bị suppress',
      value: suppressedTotal.toLocaleString('vi-VN'),
      note: sources.length ? sources.map(x => `${SOURCE_NAMES[x.source] || x.source}: ${Number(x.count || 0).toLocaleString('vi-VN')}`).join(' · ') : 'Không có signal bị chặn'
    }
  ];
  const tokenList = tokens.length
    ? tokens.map(t => {
        const tQuota = Number(t.monthly_quota || 0);
        const tUsed = Number(t.used_this_month || 0);
        const tRemaining = Number(t.remaining || 0);
        const pct = tQuota ? Math.min(100, Math.round((tUsed / tQuota) * 100)) : 0;
        return `
          <li>
            <div>
              <strong>${esc(t.label || 'Apify key')}</strong>
              <span>${t.active ? 'Đang bật' : 'Đã tắt'} · ${esc(t.token_mask || '')}</span>
              <div class="quality-token-bar"><i style="width:${pct}%"></i></div>
            </div>
            <b class="${tRemaining <= 100 ? 'warn' : ''}">${tRemaining.toLocaleString('vi-VN')}</b>
            ${t.last_error ? `<em>${esc(t.last_error)}</em>` : ''}
          </li>
        `;
      }).join('')
    : `<li><div><strong>Chưa có Apify key trong pool</strong><span>Thêm key ở tab Facebook Crawl để theo dõi quota rõ hơn.</span></div></li>`;
  const sourceList = sourceErrors.length
    ? sourceErrors.map(x => {
        const source = String(x.source || '').trim().toLowerCase().replace(/[^a-z0-9_-]/g, '');
        const retryButton = retryableSources.has(source)
          ? `<button class="quality-action-btn danger" type="button" onclick="retryDataQualitySourceCrawl('${esc(source)}')">Crawl lại nguồn</button>`
          : '';
        return `
        <li>
          <div>
            <strong>${esc(SOURCE_NAMES[x.source] || x.source || 'unknown')}</strong>
            <span>${esc(x.status || 'error')} · fetched=${Number(x.fetched || 0).toLocaleString('vi-VN')} · new=${Number(x.new || 0).toLocaleString('vi-VN')}</span>
          </div>
          ${x.error_msg ? `<em>${esc(x.error_msg)}</em>` : ''}
          ${retryButton}
        </li>
      `;
      }).join('')
    : `<li><div><strong>Không có lỗi nguồn gần đây</strong><span>Các run gần nhất không báo error hoặc fetched=0.</span></div></li>`;
  const flagList = flags.length
    ? flags.map(x => `
        <li>
          <div>
            <strong>${esc(qualityFlagLabel(x.flag))}</strong>
            <span>${esc(x.flag)}</span>
          </div>
          <b>${Number(x.count || 0).toLocaleString('vi-VN')}</b>
        </li>
      `).join('')
    : `<li><div><strong>Không có quality flag đang chặn signal</strong><span>Signal model-cheap hiện không bị suppress bởi source quality.</span></div></li>`;

  el.innerHTML = `
    <div class="quality-kpi-grid">
      ${kpis.map(item => `
        <article class="quality-kpi-card ${item.cls}">
          <small>${esc(item.label)}</small>
          <strong>${esc(item.value)}</strong>
          <span>${esc(item.note)}</span>
        </article>
      `).join('')}
    </div>
    <div class="quality-detail-grid">
      <article class="surface quality-detail-card">
        <h3>Ảnh thiếu</h3>
        <p class="quality-detail-note">${missingRefs ? `${missingRefs.toLocaleString('vi-VN')} ảnh còn thiếu local từ ${missingListings.toLocaleString('vi-VN')} listing.` : 'Không còn ảnh thiếu trong hàng chờ.'}</p>
        <div class="quality-card-actions">
          <button class="primary-btn" type="button" onclick="downloadMissingImagesFromQuality()" ${missingRefs ? '' : 'disabled'}>Tải ảnh thiếu</button>
        </div>
      </article>
      <article class="surface quality-detail-card">
        <h3>Apify quota</h3>
        ${apify.error ? `<div class="quality-mini-alert danger">${esc(apify.error)}</div>` : ''}
        <ul class="quality-list">${tokenList}</ul>
      </article>
      <article class="surface quality-detail-card">
        <h3>Lỗi crawl theo nguồn</h3>
        <ul class="quality-list">${sourceList}</ul>
      </article>
      <article class="surface quality-detail-card">
        <h3>Quality flags suppress signal</h3>
        ${suppressed.error ? `<div class="quality-mini-alert danger">${esc(suppressed.error)}</div>` : ''}
        <ul class="quality-list">${flagList}</ul>
      </article>
    </div>
  `;
}

async function downloadMissingImagesFromQuality() {
  const images = dataQualitySummary.missing_images || {};
  const limit = Math.max(1, Math.min(5000, Number(images.missing_image_refs || 500)));
  await withAdminToast('Đang tạo job tải ảnh thiếu', async () => {
    const data = await fetchJSON('/admin/api/data-quality/download-missing-images', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ limit }),
    });
    activeCrawlJobId = data.job.id;
    switchPanel('crawl');
    renderCrawlJob(data.job);
    startCrawlPolling(activeCrawlJobId);
  }, 'Đã tạo job tải ảnh thiếu', 'Không tạo được job tải ảnh thiếu');
}

async function retryDataQualitySourceCrawl(source) {
  const cleanSource = String(source || '').trim().toLowerCase().replace(/[^a-z0-9_-]/g, '');
  if (!['facebook', 'guland'].includes(cleanSource)) return;
  const label = SOURCE_NAMES[cleanSource] || cleanSource;
  if (!confirm(`Crawl lại nguồn ${label}?`)) return;
  await withAdminToast(`Đang tạo job crawl lại ${label}`, async () => {
    const data = await fetchJSON('/admin/api/data-quality/retry-source-crawl', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source: cleanSource }),
    });
    activeCrawlJobId = data.job.id;
    switchPanel('crawl');
    renderCrawlJob(data.job);
    startCrawlPolling(activeCrawlJobId);
  }, `Đã tạo job crawl lại ${label}`, `Không tạo được job crawl lại ${label}`);
}

function renderCrawlCityFilter() {
  const select = document.getElementById('crawlCityFilter');
  if (!select) return;
  const cities = [...new Set(crawlProfiles.map(profile => String(profile.city || '').trim()).filter(Boolean))];
  if (crawlCityFilter && !cities.includes(crawlCityFilter)) crawlCityFilter = '';
  select.innerHTML = [
    '<option value="">Tất cả thành phố</option>',
    ...cities.map(city => `<option value="${esc(city)}">${esc(city)}</option>`),
  ].join('');
  select.value = crawlCityFilter;
}

function renderCrawlDuplicateRecommendations() {
  const root = document.getElementById('crawlDuplicateRecommendations');
  if (!root) return;
  const configuredUrls = new Set(crawlProfiles.map(profile => profile.url));
  const items = crawlDuplicateComparisons.filter(item => {
    if (crawlCityFilter && item.city !== crawlCityFilter) return false;
    return configuredUrls.has(item.broker_a_url) && configuredUrls.has(item.broker_b_url);
  });
  if (!items.length) {
    root.innerHTML = '<div class="crawl-duplicate-empty">Chưa đủ dữ liệu trùng để khuyến nghị.</div>';
    return;
  }
  root.innerHTML = `<div class="crawl-duplicate-list">${items.map(item => {
    const keep = crawlProfiles.find(profile => profile.url === item.keep_url) || {};
    const reduce = crawlProfiles.find(profile => profile.url === item.reduce_url) || {};
    const keepName = keep.broker_name || item.keep_url;
    const reduceName = reduce.broker_name || item.reduce_url;
    const cadence = Number(item.recommended_crawl_every_days || 0);
    const cadenceText = cadence === 7 ? '7 ngày' : cadence === 3 ? '3 ngày' : 'theo dõi thêm';
    const scoreA = item.broker_a_quality_score ?? '--';
    const scoreB = item.broker_b_quality_score ?? '--';
    const applyButton = [3, 7].includes(cadence)
      ? `<button class="broker-apply-btn" type="button" onclick="applyCrawlDuplicateRecommendation('${esc(item.reduce_url)}', ${cadence})">Áp dụng gợi ý</button>`
      : '';
    return `
      <article class="crawl-duplicate-item">
        <div class="crawl-duplicate-pair">
          <strong>${esc(item.broker_a_name)} ↔ ${esc(item.broker_b_name)}</strong>
          <span>${esc(item.city)}</span>
        </div>
        <div class="crawl-duplicate-metrics">
          <span><b>${Number(item.shared_lots || 0)}</b> lô chung</span>
          <span>${esc(item.broker_a_name)}: <b>${Number(item.broker_a_overlap_pct || 0).toFixed(1)}%</b> · sạch ${esc(scoreA)}</span>
          <span>${esc(item.broker_b_name)}: <b>${Number(item.broker_b_overlap_pct || 0).toFixed(1)}%</b> · sạch ${esc(scoreB)}</span>
        </div>
        <div class="crawl-duplicate-guidance">
          <span>Giữ <strong>${esc(keepName)}</strong></span>
          <span>Giảm <strong>${esc(reduceName)}</strong> xuống ${esc(cadenceText)}</span>
          ${applyButton}
        </div>
      </article>
    `;
  }).join('')}</div>`;
}

function applyCrawlDuplicateRecommendation(url, days) {
  readCrawlTableState();
  const profile = crawlProfiles.find(item => item.url === url);
  const cadence = Number(days);
  if (!profile || ![3, 7].includes(cadence)) return;
  profile.crawl_every_days = cadence;
  renderCrawlProfiles();
  renderCrawlDuplicateRecommendations();
  showAdminToast('Đã áp dụng chu kỳ gợi ý vào bản nháp', 'success');
}

function renderCrawlProfiles() {
  const body = document.getElementById('crawlProfileRows');
  if (!body) return;
  const visibleProfiles = crawlCityFilter
    ? crawlProfiles.filter(profile => profile.city === crawlCityFilter)
    : crawlProfiles;
  if (!visibleProfiles.length) {
    body.innerHTML = `<tr><td colspan="10"><div class="empty">Chưa có môi giới Facebook trong thành phố này.</div></td></tr>`;
    return;
  }
  body.innerHTML = visibleProfiles.map(p => `
    <tr data-url="${esc(p.url)}">
      <td data-label="Bật">
        <label class="crawl-switch">
          <input type="checkbox" data-crawl-field="active" ${p.active !== false ? 'checked' : ''}>
          <span></span>
        </label>
      </td>
      <td data-label="Môi giới">
        <div class="crawl-broker-cell">
          <input class="crawl-inline-input crawl-broker-name" data-crawl-field="broker_name" value="${esc(p.broker_name || '')}" placeholder="Tên môi giới">
          <input class="crawl-inline-input crawl-url" value="${esc(p.url)}" readonly>
          <input class="crawl-inline-input crawl-city" data-crawl-field="city" value="${esc(p.city || '')}" placeholder="Khu vực">
        </div>
      </td>
      <td data-label="Daily"><input class="crawl-small-input" type="number" min="1" max="500" data-crawl-field="daily_limit" value="${Number(p.daily_limit || p.tier || 20)}"></td>
      <td data-label="Range"><input class="crawl-small-input" type="number" min="1" max="60" data-crawl-field="range_days" value="${Number(p.range_days || 7)}"> <small>ngày</small></td>
      <td data-label="Chu kỳ">
        <select class="crawl-small-input" data-crawl-field="crawl_every_days">
          <option value="1" ${Number(p.crawl_every_days || 1) === 1 ? 'selected' : ''}>Hàng ngày</option>
          <option value="3" ${Number(p.crawl_every_days || 1) === 3 ? 'selected' : ''}>3 ngày</option>
          <option value="7" ${Number(p.crawl_every_days || 1) === 7 ? 'selected' : ''}>7 ngày</option>
        </select>
      </td>
      <td data-label="Nhịp đăng">${crawlActivityHtml(p.activity || {})}</td>
      <td data-label="Gợi ý">${crawlRecommendationHtml(p)}</td>
      <td data-label="Độ sạch">${crawlQualityHtml(p.data_quality || {})}</td>
      <td data-label="Dữ liệu">
        <div class="crawl-data-meta">
          <strong>${Number(p.raw_count || 0)}</strong>
          <small>${esc(shortDate(p.latest_crawled_at))}</small>
        </div>
      </td>
      <td data-label="Chạy" class="crawl-row-actions">
        <div class="crawl-action-grid">
          <button class="icon-btn primary-lite" title="Crawl lần đầu" onclick="runCrawlForUrl('${esc(p.url)}', 'first')">Lần 1</button>
          <button class="icon-btn" title="Crawl daily" onclick="runCrawlForUrl('${esc(p.url)}', 'daily')">Daily</button>
          <button class="icon-btn" title="Crawl theo range days" onclick="runCrawlForUrl('${esc(p.url)}', 'range')">Range</button>
          <button class="icon-btn danger" title="Xóa môi giới" onclick="removeCrawlProfile('${esc(p.url)}')">Xóa</button>
        </div>
      </td>
    </tr>
  `).join('');
}

function crawlActivityHtml(activity) {
  const tier = activity.cadence_tier || 'muted';
  const label = activity.cadence_label || 'Chưa có dữ liệu';
  return `
    <div class="broker-insight">
      <span class="broker-pill ${esc(tier)}">${esc(label)}</span>
      <strong>${Number(activity.avg_posts_per_active_day_14d || 0).toFixed(1)} bài/ngày active</strong>
      <small>${Number(activity.posts_30d || 0)} bài / 30 ngày · ${Number(activity.active_days_30d || 0)} ngày có đăng</small>
    </div>
  `;
}

function crawlRecommendationHtml(profile) {
  const activity = profile.activity || {};
  const daily = Number(activity.recommended_daily_limit || profile.daily_limit || profile.tier || 30);
  const weekly = Number(activity.recommended_weekly_limit || daily * 7);
  return `
    <div class="broker-rec">
      <strong>${daily}/ngày</strong>
      <small>${weekly}/tuần</small>
      <button class="broker-apply-btn" type="button" onclick="applyCrawlRecommendedDailyLimit('${esc(profile.url)}', ${daily})">Áp dụng</button>
    </div>
  `;
}

function crawlQualityHtml(quality) {
  const tier = quality.tier || 'muted';
  const score = quality.score === null || quality.score === undefined ? '--' : Number(quality.score);
  const reasons = Array.isArray(quality.reasons) ? quality.reasons.slice(0, 2).join(', ') : '';
  return `
    <div class="broker-quality">
      <span class="broker-score ${esc(tier)}">${score}</span>
      <div>
        <strong>${esc(quality.label || 'Chưa đủ mẫu')}</strong>
        <small>${Number(quality.sample_size || 0)} mẫu · giá ${Number(quality.price_pct || 0)}% · DT ${Number(quality.area_pct || 0)}%</small>
        <em>${esc(reasons)}</em>
      </div>
    </div>
  `;
}

function applyCrawlRecommendedDailyLimit(url, daily) {
  readCrawlTableState();
  const profile = crawlProfiles.find(p => p.url === url);
  if (!profile) return;
  profile.daily_limit = daily;
  profile.tier = daily;
  const row = Array.from(document.querySelectorAll('#crawlProfileRows tr[data-url]')).find(item => item.dataset.url === url);
  const input = row?.querySelector('[data-crawl-field="daily_limit"]');
  if (input) input.value = daily;
  syncCrawlRunInputs();
  showAdminToast('Đã áp dụng quota gợi ý cho môi giới', 'success');
}

function renderCrawlRunSelect() {
  const sel = document.getElementById('crawlRunProfile');
  if (!sel) return;
  const selected = sel.value;
  sel.innerHTML = crawlProfiles.map(p => `<option value="${esc(p.url)}">${esc(crawlProfileLabel(p))}</option>`).join('');
  if (selected && crawlProfiles.some(p => p.url === selected)) sel.value = selected;
  syncCrawlRunInputs();
}

function syncCrawlRunInputs() {
  const url = document.getElementById('crawlRunProfile')?.value;
  const p = crawlProfiles.find(x => x.url === url) || {};
  const limit = document.getElementById('crawlRunLimit');
  const days = document.getElementById('crawlRunDays');
  if (limit) limit.value = crawlMode === 'first' ? 330 : Number(p.daily_limit || p.tier || 30);
  if (days) days.value = Number(p.range_days || 7);
  updateCrawlModeFields();
}

function updateCrawlModeFields() {
  const fields = document.getElementById('crawlRunFields');
  const daysField = document.querySelector('.crawl-days-field');
  const showDays = crawlMode === 'range';
  if (fields) fields.classList.toggle('days-hidden', !showDays);
  if (daysField) daysField.hidden = !showDays;
}

function addCrawlProfile() {
  const broker = document.getElementById('crawlBrokerName').value.trim();
  const url = document.getElementById('crawlProfileUrl').value.trim();
  const city = document.getElementById('crawlCity').value.trim() || 'Bình Dương';
  if (!url.startsWith('https://www.facebook.com/')) return alert('URL Facebook chưa hợp lệ.');
  if (crawlProfiles.some(p => p.url === url)) return alert('Môi giới này đã có trong danh sách.');
  crawlProfiles.push({ broker_name: broker, url, city, active: true, daily_limit: 30, tier: 30, range_days: 7, crawl_every_days: 1 });
  document.getElementById('crawlBrokerName').value = '';
  document.getElementById('crawlProfileUrl').value = '';
  renderCrawlCityFilter();
  renderCrawlDuplicateRecommendations();
  renderCrawlProfiles();
  renderCrawlRunSelect();
  showAdminToast('Đã thêm môi giới vào danh sách tạm', 'success');
}

function removeCrawlProfile(url) {
  if (!confirm('Xóa môi giới này khỏi danh sách crawl?')) return;
  crawlProfiles = crawlProfiles.filter(p => p.url !== url);
  renderCrawlCityFilter();
  renderCrawlDuplicateRecommendations();
  renderCrawlProfiles();
  renderCrawlRunSelect();
  showAdminToast('Đã xóa môi giới khỏi danh sách tạm', 'success');
}

async function saveCrawlProfiles() {
  await withAdminToast('Đang lưu danh sách môi giới', async () => {
    readCrawlTableState();
    const data = await fetchJSON('/admin/api/facebook-crawl/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ profiles: crawlProfiles }),
    });
    crawlProfiles = data.profiles || [];
    crawlSummary = data.summary || {};
    renderCrawlStats(crawlSummary);
    crawlDuplicateComparisons = data.duplicate_comparisons || [];
    renderCrawlOps(crawlSummary.ops || {});
    renderCrawlCityFilter();
    renderCrawlDuplicateRecommendations();
    renderCrawlProfiles();
    renderCrawlRunSelect();
  }, 'Đã lưu danh sách môi giới', 'Không lưu được danh sách');
}

function setCrawlMode(mode) {
  crawlMode = mode;
  document.querySelectorAll('[data-crawl-mode]').forEach(btn => btn.classList.toggle('active', btn.dataset.crawlMode === mode));
  syncCrawlRunInputs();
}

async function runCrawlForUrl(url, mode = crawlMode) {
  await withAdminToast('Đang tạo job crawl', async () => {
    readCrawlTableState();
    const p = crawlProfiles.find(x => x.url === url) || {};
    const payload = {
      url,
      mode,
      broker_name: p.broker_name || '',
      city: p.city || '',
      limit: Number(document.getElementById('crawlRunLimit')?.value || (mode === 'first' ? 330 : p.daily_limit || 30)),
      days: Number(document.getElementById('crawlRunDays')?.value || p.range_days || 7),
      download_images: !!document.getElementById('crawlDownloadImages')?.checked,
    };
    const data = await fetchJSON('/admin/api/facebook-crawl/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    activeCrawlJobId = data.job.id;
    renderCrawlJob(data.job);
    startCrawlPolling(activeCrawlJobId);
  }, 'Đã tạo job crawl, đang theo dõi tiến trình', 'Không tạo được job crawl');
}

async function runSelectedCrawl() {
  const url = document.getElementById('crawlRunProfile')?.value;
  if (!url) return alert('Chọn môi giới cần crawl.');
  await runCrawlForUrl(url, crawlMode);
}

async function runCrawlMaintenance(action) {
  const label = action === 'valuation_only' ? 'valuation-only' : 'reprocess';
  await withAdminToast(`Đang tạo job ${label}`, async () => {
    const data = await fetchJSON('/admin/api/facebook-crawl/maintenance', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action }),
    });
    activeCrawlJobId = data.job.id;
    renderCrawlJob(data.job);
    startCrawlPolling(activeCrawlJobId);
  }, `Đã tạo job ${label}`, `Không tạo được job ${label}`);
}

function renderCrawlJob(job) {
  const status = document.getElementById('crawlJobStatus');
  const meta = document.getElementById('crawlJobMeta');
  const log = document.getElementById('crawlJobLog');
  const pct = Math.max(0, Math.min(100, Number(job.progress_pct || 0)));
  const progressLabel = job.progress_label || job.stage || 'Đang chờ';
  const progressPct = document.getElementById('crawlProgressPct');
  const progressFill = document.getElementById('crawlProgressFill');
  const progressText = document.getElementById('crawlProgressLabel');
  if (status) {
    status.textContent = `${job.status || 'idle'} · ${job.stage || '-'}`;
    status.dataset.status = job.status || '';
  }
  if (progressPct) progressPct.textContent = `${pct.toFixed(0)}%`;
  if (progressFill) progressFill.style.width = `${pct}%`;
  if (progressText) progressText.textContent = progressLabel;
  const crawl = job.stats?.crawl || {};
  const reprocess = job.stats?.reprocess?.listings || {};
  const valuation = job.stats?.valuation || job.stats?.reprocess?.valuation || {};
  const downloaded = job.stats?.downloaded_images;
  if (meta && job.maintenance_action) {
    meta.innerHTML = `
      <strong>${esc(job.mode || 'maintenance')}</strong>
      ${job.stats?.reprocess ? `<span>Reprocess new ${Number(reprocess.new || 0)} · updated ${Number(reprocess.updated || 0)} · skipped ${Number(reprocess.skipped || 0)}</span>` : ''}
      ${valuation.total !== undefined ? `<span>Valuation total ${Number(valuation.total || 0)} · signals ${Number(valuation.signals || 0)} · outliers ${Number(valuation.outliers || 0)}</span>` : ''}
      ${job.error ? `<span class="crawl-error">${esc(job.error)}</span>` : ''}
    `;
  }
  if (meta && !job.maintenance_action) {
    meta.innerHTML = `
      <strong>${esc(job.broker_name || job.profile_url || '')}</strong>
      <span>${esc(job.mode || '')} · limit ${esc(job.limit || '')}${job.mode === 'range' ? ' · ' + esc(job.days || '') + ' ngày' : ''}</span>
      <span>Fetched ${Number(crawl.fetched || 0)} · Imported ${Number(crawl.inserted || 0)} · Refreshed ${Number(crawl.refreshed_images || 0)} · Skipped ${Number(crawl.skipped || 0)}</span>
      <span>Irrelevant ${Number(crawl.irrelevant || 0)} · Out area ${Number(crawl.out_of_area || 0)} · Range filter ${Number(crawl.range_filtered || 0)}${downloaded !== undefined ? ' · Ảnh ' + Number(downloaded || 0) : ''}</span>
      ${job.stats?.reprocess ? `<span>Reprocess new ${Number(reprocess.new || 0)} · updated ${Number(reprocess.updated || 0)} · skipped ${Number(reprocess.skipped || 0)}</span>` : ''}
      ${job.error ? `<span class="crawl-error">${esc(job.error)}</span>` : ''}
    `;
  }
  if (log) log.textContent = (job.logs || []).join('\n') || 'Job đang chờ bắt đầu.';
}

function startCrawlPolling(jobId) {
  clearInterval(crawlPollTimer);
  crawlPollTimer = setInterval(async () => {
    try {
      const data = await fetchJSON(`/admin/api/facebook-crawl/jobs/${jobId}`);
      renderCrawlJob(data.job);
      if (['succeeded', 'failed'].includes(data.job.status)) {
        clearInterval(crawlPollTimer);
        loadCrawlConfig();
      }
    } catch (e) {
      clearInterval(crawlPollTimer);
    }
  }, 2500);
}

// User management (RBAC)
// â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
let userTimer = null;

function userQuery() {
  const q = new URLSearchParams();
  const text = document.getElementById('userSearch').value.trim();
  const tier = document.getElementById('userTierFilter').value;
  if (text) q.set('q', text);
  if (tier) q.set('tier', tier);
  return q.toString();
}

async function loadUsers() {
  const data = await fetchJSON(`/admin/api/users?${userQuery()}`);
  renderUserStats(data.summary || {});
  renderUserRows(data.items || []);
}

function renderUserStats(s) {
  const items = [
    ['Total Users', s.total || 0, 'tất cả'],
    ['VIP', s.vip || 0, 'đang trả phí'],
    ['Free', s.free || 0, 'miễn phí'],
    ['Admin', s.admin || 0, 'nội bộ'],
    ['Banned', s.banned || 0, 'đã chặn'],
  ];
  document.getElementById('userStats').innerHTML = items.map((s, idx) => `
    <div class="stat-card">
      <small>${esc(s[0])}</small>
      <div><strong style="color:${idx === 1 ? 'var(--green)' : idx === 4 ? 'var(--red)' : 'var(--ink)'}">${s[1]}</strong><span>${esc(s[2])}</span></div>
    </div>
  `).join('');
}

function renderUserRows(items) {
  const body = document.getElementById('userTableBody');
  if (!items.length) {
    body.innerHTML = `<tr><td colspan="10"><div class="empty">Không có user phù hợp.</div></td></tr>`;
    return;
  }
  body.innerHTML = items.map(u => {
    const tierBadgeColor = u.effective_tier === 'vip' ? 'var(--green)' : u.effective_tier === 'admin' ? 'var(--orange)' : 'var(--ink-muted)';
    const banned = u.is_banned ? `<span style="color:var(--red)">BANNED</span>` : '';
    const vipExp = u.vip_expires_at ? shortDate(u.vip_expires_at) : '-';
    const expired = u.tier === 'vip' && u.effective_tier !== 'vip' ? ' <small style="color:var(--red)">(hết hạn)</small>' : '';
    const tg = u.telegram_linked ? 'âœ“' : '-';
    return `
      <tr>
        <td data-label="ID">#${u.id}</td>
        <td data-label="Tài khoản"><strong>${esc(u.identifier || '-')}</strong><br><small>${esc(u.identifier_type || '')}</small></td>
        <td data-label="Tên">${esc(u.display_name || '-')}</td>
        <td data-label="Tier"><strong style="color:${tierBadgeColor}">${esc((u.effective_tier || u.tier || '').toUpperCase())}</strong>${expired} ${banned}</td>
        <td data-label="VIP hết hạn">${vipExp}</td>
        <td data-label="Telegram">${tg}</td>
        <td data-label="Watchlist">${Number(u.watchlist_count || 0)}</td>
        <td data-label="Đăng ký">${shortDate(u.created_at)}</td>
        <td data-label="Last login">${shortDate(u.last_login_at)}</td>
        <td data-label="Hành động">
          <button class="icon-btn" onclick="grantVip(${u.id}, 30)">+30d VIP</button>
          <button class="icon-btn" onclick="grantVip(${u.id}, 7)">+7d</button>
          <button class="icon-btn" onclick="revokeVip(${u.id})">Revoke</button>
          <button class="icon-btn" onclick="toggleBan(${u.id}, ${u.is_banned ? 0 : 1})">${u.is_banned ? 'Unban' : 'Ban'}</button>
          <button class="icon-btn danger" onclick="deleteUser(${u.id})">Xóa</button>
        </td>
      </tr>
    `;
  }).join('');
}

async function grantVip(userId, days) {
  const customDays = prompt(`Cấp VIP bao nhiêu ngày? (default ${days})`, String(days));
  if (customDays === null) return;
  const n = parseInt(customDays, 10);
  if (!n || n <= 0) return alert('Số ngày không hợp lệ');
  try {
    await fetchJSON(`/admin/api/users/${userId}/grant-vip`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ days: n }),
    });
    loadUsers();
  } catch (e) { alert('Lỗi: ' + (e.message || e)); }
}

async function revokeVip(userId) {
  if (!confirm(`Thu hồi VIP của user #${userId}?`)) return;
  try {
    await fetchJSON(`/admin/api/users/${userId}/revoke`, { method: 'POST' });
    loadUsers();
  } catch (e) { alert('Lỗi: ' + (e.message || e)); }
}

async function toggleBan(userId, banned) {
  const verb = banned ? 'Ban' : 'Unban';
  if (!confirm(`${verb} user #${userId}?`)) return;
  try {
    await fetchJSON(`/admin/api/users/${userId}/ban`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ banned: !!banned }),
    });
    loadUsers();
  } catch (e) { alert('Lỗi: ' + (e.message || e)); }
}

async function deleteUser(userId) {
  if (!confirm(`Xóa user #${userId}? Session, watchlist và log thông báo sẽ bị xóa; lead cũ chỉ bỏ liên kết user.`)) return;
  await withAdminToast(
    'Đang xóa người dùng',
    async () => {
      await fetchJSON(`/admin/api/users/${userId}`, { method: 'DELETE', silent: true });
      await loadUsers();
    },
    'Đã xóa người dùng',
    'Không xóa được người dùng'
  );
}

function leadQuery() {
  const q = new URLSearchParams();
  const text = document.getElementById('leadSearch').value.trim();
  const status = document.getElementById('leadStatusFilter').value;
  if (text) q.set('q', text);
  if (status) q.set('status', status);
  return q.toString();
}

async function loadLeads() {
  const data = await fetchJSON(`/admin/api/leads?${leadQuery()}`);
  renderLeadStats(data.summary || {});
  renderLeadRows(data.items || []);
}

function renderLeadStats(summary) {
  const stats = [
    ['Total Leads', summary.total || 0, 'tất cả'],
    ['Won Deals', summary.deposit || 0, 'đã chốt cọc'],
    ['Pending', summary.new || 0, 'cần xử lý'],
    ['Đi xem đất', summary.viewing || 0, 'đang hẹn'],
    ['Hủy', summary.cancelled || 0, 'đã hủy']
  ];
  document.getElementById('leadStats').innerHTML = stats.map((s, idx) => `
    <div class="stat-card">
      <small>${esc(s[0])}</small>
      <div><strong style="color:${idx === 1 ? 'var(--green)' : idx === 2 ? 'var(--orange)' : idx === 4 ? 'var(--red)' : 'var(--ink)'}">${s[1]}</strong><span>${esc(s[2])}</span></div>
    </div>
  `).join('');
}

function renderLeadRows(items) {
  document.getElementById('leadCountMeta').textContent = `Hiển thị ${items.length} lead`;
  const body = document.getElementById('leadRows');
  if (!items.length) {
    body.innerHTML = `<tr><td colspan="5"><div class="empty">Chưa có lead phù hợp.</div></td></tr>`;
    return;
  }
  body.innerHTML = items.map(x => {
    const st = STATUS[x.status] || STATUS.new;
    const listingLabel = x.listing_title ? `#${x.listing_id} · ${x.listing_title}` : (x.listing_id ? `Deal #${x.listing_id}` : (x.listing_url || '-'));
    const link = x.listing_id ? `/listing/${x.listing_id}` : (x.listing_url || '#');
    return `
      <tr>
        <td data-label="Ngày nhận">${shortDate(x.created_at)}</td>
        <td data-label="Số Zalo" class="phone">${esc(x.zalo_phone || '-')}</td>
        <td data-label="Lô đất"><a class="deal-pill" href="${esc(link)}" target="_blank">${esc(listingLabel)}</a></td>
        <td data-label="Trạng thái">
          <select class="status-select ${st.cls}" data-lead="${x.id}">
            ${STATUS_KEYS.map(k => `<option value="${k}" ${x.status === k ? 'selected' : ''}>${STATUS[k].label}</option>`).join('')}
          </select>
        </td>
        <td data-label="Thao tác">
          <button class="icon-btn" onclick="window.open('${esc(link)}','_blank')">Mở</button>
          <button class="icon-btn danger" onclick="deleteLead(${x.id})">Xóa</button>
        </td>
      </tr>
    `;
  }).join('');
  body.querySelectorAll('.status-select').forEach(sel => {
    sel.addEventListener('change', async () => {
      await fetchJSON(`/admin/api/leads/${sel.dataset.lead}/status`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: sel.value })
      });
      loadLeads();
    });
  });
}

async function deleteLead(leadId) {
  if (!confirm(`Xóa lead #${leadId} khỏi CRM?`)) return;
  await withAdminToast(
    'Đang xóa lead',
    async () => {
      await fetchJSON(`/admin/api/leads/${leadId}`, { method: 'DELETE', silent: true });
      await loadLeads();
    },
    'Đã xóa lead',
    'Không xóa được lead'
  );
}

function exportLeads() {
  const q = leadQuery();
  const clean = new URL(`/admin/api/leads/export.csv${q ? '?' + q : ''}`, window.location.href);
  clean.username = '';
  clean.password = '';
  showAdminToast('Đang tải file CSV leads', 'success', { delay: 1800 });
  window.location.href = clean.toString();
}

function switchQualityTab(name) {
  activeQualityTab = name;
  document.querySelectorAll('.segment[data-quality-tab]').forEach(btn => btn.classList.toggle('active', btn.dataset.qualityTab === name));
  document.querySelectorAll('.quality-tab').forEach(tab => tab.classList.toggle('active', tab.id === `quality-${name}`));
  if (name === 'dups') loadDuplicates();
  else if (name === 'blacklist') loadBlacklist();
  else if (name === 'publisher_qc') loadGulandPublishers();
  else loadDataQualityQueue(name);
}

function qualityQueueRoot(queue) {
  return {
    source_qc: 'qualitySourceQcGrid',
    legal_qc: 'qualityLegalQcGrid'
  }[queue] || '';
}

async function loadDataQualityQueue(queue) {
  const rootId = qualityQueueRoot(queue);
  const root = rootId ? document.getElementById(rootId) : null;
  if (!root) return;
  root.innerHTML = `<div class="empty">Đang tải queue kiểm dịch...</div>`;
  const p = new URLSearchParams({ queue, limit: '60', sort: 'default' });
  const data = await fetchJSON('/admin/api/data-quality/items?' + p.toString());
  const items = data.items || [];
  if (!items.length) {
    root.innerHTML = `<div class="empty">Không có mục nào trong queue này.</div>`;
    return;
  }
  items.forEach(it => { _trnGal[it.id] = (it.images && it.images.length) ? it.images : []; });
  root.innerHTML = items.map(x => dataQualityReviewCard(x, queue)).join('');
  requestAnimationFrame(() => _trnSyncDescriptionToggles(root));
}

const GULAND_PUBLISHER_CLASS = {
  low_manual: 'Nhóm ít đăng',
  unknown: 'Chưa đủ dữ liệu',
  high_activity: 'Đăng dày',
  automated_repost: 'Có dấu hiệu đẩy tin / đăng hàng loạt'
};

function gulandPublisherMetric(metrics, key, fallback = 0) {
  const value = Number(metrics?.[key]);
  return Number.isFinite(value) ? value : fallback;
}

function gulandPublisherCard(item) {
  const metrics = item.metrics || {};
  const klass = item.effective_class || 'unknown';
  const override = item.manual_override || '';
  const nearDuplicate = metrics.near_duplicates_max_day == null
    ? `${Math.round(gulandPublisherMetric(metrics, 'near_duplicate_ratio_30d') * 100)}%`
    : String(gulandPublisherMetric(metrics, 'near_duplicates_max_day'));
  const lastSeen = item.last_seen_at
    ? new Date(item.last_seen_at).toLocaleString('vi-VN')
    : 'Chưa rõ';
  return `
    <article class="publisher-qc-card publisher-qc-${esc(klass)}">
      <div class="publisher-qc-head">
        <div>
          <h3>${esc(item.display_name || 'Không có tên')}</h3>
          <p>#${Number(item.id)} · ${Number(item.linked_listing_count || 0)} tin đang liên kết</p>
        </div>
        <span class="publisher-qc-class">${esc(GULAND_PUBLISHER_CLASS[klass] || klass)}</span>
      </div>
      <dl class="publisher-qc-metrics">
        <div><dt>1 ngày</dt><dd>${gulandPublisherMetric(metrics, 'posts_1d', gulandPublisherMetric(metrics, 'new_1d'))}</dd></div>
        <div><dt>7 ngày</dt><dd>${gulandPublisherMetric(metrics, 'posts_7d', gulandPublisherMetric(metrics, 'new_7d'))}</dd></div>
        <div><dt>30 ngày</dt><dd>${gulandPublisherMetric(metrics, 'posts_30d', gulandPublisherMetric(metrics, 'new_30d'))}</dd></div>
        <div><dt>Cao nhất/ngày</dt><dd>${gulandPublisherMetric(metrics, 'max_posts_per_day_30d', gulandPublisherMetric(metrics, 'max_new_on_day'))}</dd></div>
        <div><dt>Bump 30 ngày</dt><dd>${gulandPublisherMetric(metrics, 'source_bumps_30d', gulandPublisherMetric(metrics, 'bumps_30d'))}</dd></div>
        <div><dt>Gần trùng/ngày</dt><dd>${esc(nearDuplicate)}</dd></div>
        <div><dt>Thời gian quan sát</dt><dd>${gulandPublisherMetric(metrics, 'observation_span_days')} ngày</dd></div>
        <div><dt>Ngày thực sự gặp / 30 ngày</dt><dd>${gulandPublisherMetric(metrics, 'observed_days_30d')}</dd></div>
      </dl>
      <div class="publisher-qc-meta">
        <span>Độ chắc chắn nhận diện: ${esc(item.identity_confidence || 'low')}</span>
        <span>Lý do: ${esc(item.activity_reason || 'Chưa phân loại')}</span>
        <span>Gặp gần nhất: ${esc(lastSeen)}</span>
      </div>
      <div class="publisher-qc-actions">
        <button type="button" class="secondary-btn ${override === 'allow_manual' ? 'active' : ''}"
          onclick="setGulandPublisherOverride(${Number(item.id)}, 'allow_manual')">Admin duyệt ngoại lệ</button>
        <button type="button" class="secondary-btn ${override === 'hide_high_activity' ? 'active' : ''}"
          onclick="setGulandPublisherOverride(${Number(item.id)}, 'hide_high_activity')">Luôn ẩn khỏi người dùng</button>
        ${override ? `<button type="button" class="secondary-btn" onclick="setGulandPublisherOverride(${Number(item.id)}, '')">Bỏ ghi đè</button>` : ''}
      </div>
    </article>
  `;
}

async function loadGulandPublishers() {
  const root = document.getElementById('qualityPublisherQcGrid');
  if (!root) return;
  root.innerHTML = '<div class="empty">Đang tải người đăng Guland...</div>';
  const data = await fetchJSON('/admin/api/guland-publishers?limit=100');
  const items = data.items || [];
  root.innerHTML = items.length
    ? items.map(gulandPublisherCard).join('')
    : '<div class="empty">Chưa có người đăng Guland đã nhận diện.</div>';
}

async function setGulandPublisherOverride(publisherId, override) {
  await fetchJSON(`/admin/api/guland-publishers/${publisherId}/override`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ override })
  });
  showAdminToast('Đã cập nhật cách lọc người đăng Guland', 'success');
  await loadGulandPublishers();
}

function infraFilters() {
  if (!activeInfraFilter || activeInfraFilter === 'all') return '';
  const q = new URLSearchParams();
  q.set('kind', activeInfraFilter);
  return q.toString();
}

function resetInfraForm() {
  document.getElementById('infraId').value = '';
  document.getElementById('infraKind').value = 'timeline';
  document.getElementById('infraTitle').value = '';
  document.getElementById('infraSubtitle').value = '';
  document.getElementById('infraSummary').value = '';
  document.getElementById('infraWard').value = '';
  document.getElementById('infraRoadRef').value = '';
  document.getElementById('infraProjectCode').value = '';
  document.getElementById('infraMilestone').value = '';
  document.getElementById('infraStatus').value = '';
  document.getElementById('infraSeverity').value = '';
  document.getElementById('infraProgress').value = '';
  document.getElementById('infraDate').value = '';
  document.getElementById('infraSortOrder').value = '0';
  document.getElementById('infraSourceUrl').value = '';
}

function renderInfraRows(items) {
  const root = document.getElementById('infraRows');
  if (!items.length) {
    root.innerHTML = `<div class="empty">Chưa có item hạ tầng nào.</div>`;
    return;
  }
  root.innerHTML = items.map((x) => `
    <article class="infra-item" data-id="${x.id}">
      <div class="infra-item-top">
        <div>
          <span class="infra-kind">${esc(x.kind)}</span>
          <h4>${esc(x.title)}</h4>
        </div>
        <small>${esc(x.relative_time || '')}</small>
      </div>
      <p>${esc(x.summary || x.subtitle || '')}</p>
      <div class="infra-meta">
        ${x.ward ? `<span>${esc(x.ward)}</span>` : ''}
        ${x.road_ref ? `<span>${esc(x.road_ref)}</span>` : ''}
        ${x.milestone_label ? `<span>${esc(x.milestone_label)}</span>` : ''}
        ${x.progress_pct !== null && x.progress_pct !== undefined ? `<span>${Number(x.progress_pct).toFixed(0)}%</span>` : ''}
        ${x.status_tag ? `<span>${esc(x.status_tag)}</span>` : ''}
        ${x.severity ? `<span>${esc(x.severity)}</span>` : ''}
      </div>
      <div class="infra-item-actions">
        <button class="secondary-btn" onclick="editInfra(${x.id})">Sửa</button>
        <button class="secondary-btn" onclick="deactivateInfra(${x.id})">Ẩn</button>
      </div>
    </article>
  `).join('');
}

async function loadInfraItems() {
  const query = infraFilters();
  const data = await fetchJSON(`/admin/api/infra${query ? '?' + query : ''}`);
  renderInfraRows(data.items || []);
}

function radarAskNode(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function radarAskNumber(value, fallback = 0) {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : fallback;
}

function radarAskFormatCount(value) {
  return Math.round(radarAskNumber(value)).toLocaleString('vi-VN');
}

function radarAskFormatUsd(value) {
  return `$${radarAskNumber(value).toFixed(2)}`;
}

function radarAskFormatRate(value) {
  return `${(radarAskNumber(value) * 100).toFixed(1)}%`;
}

function radarAskMetricCard(label, value, note, tone = '') {
  const card = radarAskNode('article', `radar-ask-metric-card${tone ? ` ${tone}` : ''}`);
  card.append(
    radarAskNode('span', 'radar-ask-metric-label', label),
    radarAskNode('strong', '', value),
    radarAskNode('small', '', note),
  );
  return card;
}

function radarAskBreakdown(title, buckets) {
  const panel = radarAskNode('section', 'radar-ask-breakdown');
  panel.appendChild(radarAskNode('h3', '', title));
  const list = radarAskNode('dl', 'radar-ask-breakdown-list');
  const safeBuckets = buckets && typeof buckets === 'object' && !Array.isArray(buckets) ? buckets : {};
  const entries = Object.entries(safeBuckets)
    .filter(([label, value]) => label && label.length <= 120 && Number.isFinite(Number(value)))
    .sort((a, b) => Number(b[1]) - Number(a[1]) || a[0].localeCompare(b[0]))
    .slice(0, 12);
  if (!entries.length) {
    list.appendChild(radarAskNode('div', 'radar-ask-breakdown-empty', 'Chưa có dữ liệu'));
  } else {
    entries.forEach(([label, value]) => {
      const row = radarAskNode('div', 'radar-ask-breakdown-row');
      row.append(radarAskNode('dt', '', label), radarAskNode('dd', '', radarAskFormatCount(value)));
      list.appendChild(row);
    });
  }
  panel.appendChild(list);
  return panel;
}

function renderRadarAskMetrics(payload) {
  const state = document.getElementById('radarAskMetricsState');
  const banner = document.getElementById('radarAskBudgetBanner');
  const content = document.getElementById('radarAskMetricsContent');
  const cards = document.getElementById('radarAskMetricCards');
  const breakdowns = document.getElementById('radarAskMetricBreakdowns');
  if (!state || !banner || !content || !cards || !breakdowns) return;

  const metrics = payload && payload.ok && payload.metrics && typeof payload.metrics === 'object'
    ? payload.metrics : {};
  const windows = metrics.windows && typeof metrics.windows === 'object' ? metrics.windows : {};
  const month = windows.month && typeof windows.month === 'object' ? windows.month : {};
  const cost = metrics.cost && typeof metrics.cost === 'object' ? metrics.cost : {};
  const queue = metrics.queue && typeof metrics.queue === 'object' ? metrics.queue : {};
  const latency = month.latency_ms && typeof month.latency_ms === 'object' ? month.latency_ms : {};
  const rates = month.rates && typeof month.rates === 'object' ? month.rates : {};
  const tokens = month.tokens && typeof month.tokens === 'object' ? month.tokens : {};
  const feedback = month.feedback_by_question_cohort && typeof month.feedback_by_question_cohort === 'object'
    ? month.feedback_by_question_cohort
    : {};

  state.textContent = payload?.enabled === false
    ? 'Tính năng đang tắt; số liệu lịch sử và ngân sách vẫn được giữ để theo dõi.'
    : 'Số liệu tổng hợp đã cập nhật.';
  state.classList.remove('error');

  const costState = ['normal', 'warning', 'hard_stop'].includes(cost.state) ? cost.state : 'normal';
  banner.className = `radar-ask-budget-banner ${costState}`;
  if (costState === 'hard_stop') {
    banner.textContent = `KHÓA CỨNG — dự phóng ${radarAskFormatUsd(cost.projected_usd)} đã chạm ngưỡng ${radarAskFormatUsd(cost.hard_stop_usd)}.`;
    banner.hidden = false;
  } else if (costState === 'warning') {
    banner.textContent = `CẢNH BÁO CHI PHÍ — dự phóng ${radarAskFormatUsd(cost.projected_usd)} đã vượt ngưỡng ${radarAskFormatUsd(cost.warning_usd)}.`;
    banner.hidden = false;
  } else {
    banner.textContent = '';
    banner.hidden = true;
  }

  const p95 = latency.p95 === null || latency.p95 === undefined
    ? '—' : `${radarAskFormatCount(latency.p95)} ms`;
  const oldest = queue.oldest_age_seconds === null || queue.oldest_age_seconds === undefined
    ? 'Không có hàng đợi' : `Cũ nhất ${Math.max(0, Math.round(radarAskNumber(queue.oldest_age_seconds) / 60))} phút`;
  cards.replaceChildren(
    radarAskMetricCard('Dự phóng tháng', radarAskFormatUsd(cost.projected_usd), `Thực tế ${radarAskFormatUsd(cost.actual_usd)} · giữ chỗ ${radarAskFormatUsd(cost.reserved_usd)}`, costState),
    radarAskMetricCard('Câu hỏi tháng', radarAskFormatCount(month.questions), `${radarAskFormatCount(month.runs)} run`),
    radarAskMetricCard('Hàng đợi Deep', radarAskFormatCount(queue.depth), oldest, radarAskNumber(queue.depth) > 0 ? 'warning' : ''),
    radarAskMetricCard('Độ trễ p95', p95, `p50 ${latency.p50 == null ? '—' : `${radarAskFormatCount(latency.p50)} ms`}`),
    radarAskMetricCard('Lỗi provider', radarAskFormatRate(rates.provider_failure), 'Trên các run đã kết thúc', radarAskNumber(rates.provider_failure) > 0 ? 'warning' : ''),
    radarAskMetricCard('Lỗi validation', radarAskFormatRate(rates.validation_failure), `Thiếu dữ liệu ${radarAskFormatRate(rates.insufficient)}`, radarAskNumber(rates.validation_failure) > 0 ? 'warning' : ''),
    radarAskMetricCard('Token tháng', radarAskFormatCount(tokens.input), `Output ${radarAskFormatCount(tokens.output)} · cache hit ${radarAskFormatCount(tokens.cache_hit)}`),
    radarAskMetricCard('Phản hồi theo cohort câu hỏi', radarAskFormatCount(feedback.helpful), `Hữu ích · không hữu ích ${radarAskFormatCount(feedback.not_helpful)}`),
  );
  breakdowns.replaceChildren(
    radarAskBreakdown('Theo gói', month.by_tier),
    radarAskBreakdown('Theo model', month.by_model),
    radarAskBreakdown('Theo độ sâu', month.by_depth),
    radarAskBreakdown('Theo kết quả', month.by_outcome),
  );
  content.hidden = false;
}

async function loadRadarAskMetrics() {
  const state = document.getElementById('radarAskMetricsState');
  const content = document.getElementById('radarAskMetricsContent');
  if (!state || !content) return;
  state.textContent = 'Đang tải số liệu tổng hợp…';
  state.classList.remove('error');
  try {
    const payload = await fetchJSON('/admin/api/radar-ask/metrics', { silent: true });
    renderRadarAskMetrics(payload);
  } catch (error) {
    state.textContent = 'Không tải được sức khỏe Hỏi Radar BDS. Các khu vực quản trị khác vẫn hoạt động.';
    state.classList.add('error');
    content.hidden = true;
    console.warn('Radar Ask metrics unavailable');
  }
}

function radarAskSettingsState(message, tone = '') {
  const state = document.getElementById('radarAskSettingsState');
  if (!state) return;
  state.textContent = message || '';
  state.classList.toggle('error', tone === 'error');
}

function radarAskParseDailyLimit(inputId) {
  const input = document.getElementById(inputId);
  if (!input) throw new Error('missing_limit_input');
  const raw = String(input.value || '').trim();
  const value = Number(raw);
  if (!raw || !Number.isInteger(value) || value < 0 || value > 1000) {
    throw new Error('invalid_daily_limit');
  }
  return value;
}

function renderRadarAskSettings(payload) {
  const settings = payload && payload.ok && payload.settings && typeof payload.settings === 'object'
    ? payload.settings : {};
  const limits = settings.daily_limits && typeof settings.daily_limits === 'object'
    ? settings.daily_limits : {};
  const freeInput = document.getElementById('radarAskFreeDailyLimit');
  const vipInput = document.getElementById('radarAskVipDailyLimit');
  if (!freeInput || !vipInput) return;
  freeInput.value = Number.isInteger(Number(limits.free)) ? String(Number(limits.free)) : '5';
  vipInput.value = Number.isInteger(Number(limits.vip)) ? String(Number(limits.vip)) : '20';
  radarAskSettingsState('Quota da cap nhat. Admin khong gioi han theo ngay.');
}

async function loadRadarAskSettings() {
  const form = document.getElementById('radarAskQuotaSettings');
  if (!form) return;
  radarAskSettingsState('Dang tai quota...');
  try {
    const payload = await fetchJSON('/admin/api/radar-ask/settings', { silent: true });
    renderRadarAskSettings(payload);
  } catch (_error) {
    radarAskSettingsState('Khong tai duoc quota Radar Ask.', 'error');
  }
}

async function saveRadarAskSettings() {
  try {
    const freeLimit = radarAskParseDailyLimit('radarAskFreeDailyLimit');
    const vipLimit = radarAskParseDailyLimit('radarAskVipDailyLimit');
    radarAskSettingsState('Dang luu quota...');
    const payload = await fetchJSON('/admin/api/radar-ask/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ daily_limits: { free: freeLimit, vip: vipLimit } }),
      silent: true,
    });
    renderRadarAskSettings(payload);
  } catch (error) {
    const message = String(error && error.message || '');
    radarAskSettingsState(
      message.includes('invalid_daily_limit')
        ? 'Quota phai la so nguyen 0-1000.'
        : 'Khong luu duoc quota Radar Ask.',
      'error',
    );
  }
}

function switchInfraFilter(name) {
  activeInfraFilter = name;
  document.querySelectorAll('.segment[data-infra-filter]').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.infraFilter === name);
  });
  loadInfraItems();
}

function collectInfraPayload() {
  return {
    id: Number(document.getElementById('infraId').value || 0),
    kind: document.getElementById('infraKind').value,
    title: document.getElementById('infraTitle').value.trim(),
    subtitle: document.getElementById('infraSubtitle').value.trim(),
    summary: document.getElementById('infraSummary').value.trim(),
    ward: document.getElementById('infraWard').value.trim(),
    road_ref: document.getElementById('infraRoadRef').value.trim(),
    project_code: document.getElementById('infraProjectCode').value.trim(),
    milestone_label: document.getElementById('infraMilestone').value.trim(),
    status_tag: document.getElementById('infraStatus').value,
    severity: document.getElementById('infraSeverity').value,
    progress_pct: document.getElementById('infraProgress').value.trim(),
    event_date: document.getElementById('infraDate').value.trim(),
    sort_order: document.getElementById('infraSortOrder').value.trim() || '0',
    source_url: document.getElementById('infraSourceUrl').value.trim()
  };
}

async function saveInfra() {
  const payload = collectInfraPayload();
  if (!payload.title) {
    window.alert('Cần nhập tiêu đề.');
    return;
  }
  await fetchJSON('/admin/api/infra', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  resetInfraForm();
  await loadInfraItems();
}

async function editInfra(id) {
  const data = await fetchJSON('/admin/api/infra?active=0');
  const item = (data.items || []).find((x) => Number(x.id) === Number(id));
  if (!item) return;
  document.getElementById('infraId').value = item.id;
  document.getElementById('infraKind').value = item.kind || 'timeline';
  document.getElementById('infraTitle').value = item.title || '';
  document.getElementById('infraSubtitle').value = item.subtitle || '';
  document.getElementById('infraSummary').value = item.summary || '';
  document.getElementById('infraWard').value = item.ward || '';
  document.getElementById('infraRoadRef').value = item.road_ref || '';
  document.getElementById('infraProjectCode').value = item.project_code || '';
  document.getElementById('infraMilestone').value = item.milestone_label || '';
  document.getElementById('infraStatus').value = item.status_tag || '';
  document.getElementById('infraSeverity').value = item.severity || '';
  document.getElementById('infraProgress').value = item.progress_pct ?? '';
  document.getElementById('infraDate').value = (item.event_date || '').slice(0, 10);
  document.getElementById('infraSortOrder').value = item.sort_order ?? 0;
  document.getElementById('infraSourceUrl').value = item.source_url || '';
  document.getElementById('infraTitle').focus();
}

async function deactivateInfra(id) {
  await fetchJSON(`/admin/api/infra/${id}`, { method: 'DELETE' });
  await loadInfraItems();
}

async function loadDuplicates() {
  const data = await fetchJSON('/admin/api/qc/duplicates');
  const items = data.items || [];
  const groups = (data.groups && data.groups.length)
    ? data.groups
    : items.map(x => ({
        group_id: `pair-${x.id}-${x.duplicate_of_id}`,
        default_target_id: x.duplicate_of_id,
        member_count: 2,
        pair_count: 1,
        members: [],
        pairs: [x],
        qc_reasons: x.qc_reasons || [],
        suspected_duplicate: !!x.suspected_duplicate
      }));
  duplicateGroupState = new Map(groups.map(group => [String(group.group_id), group]));
  document.getElementById('dupCount').textContent = groups.length ? `${groups.length}/${items.length}` : '0';
  const root = document.getElementById('duplicateCards');
  if (!groups.length) {
    root.innerHTML = `<div class="empty">Không còn cặp tin nghi trùng cần xử lý.</div>`;
    return;
  }
  root.innerHTML = groups.map(group => {
    if (duplicatePairModeGroups.has(String(group.group_id))) return duplicateGroupPairList(group);
    if (Number(group.member_count || 0) > 2) return duplicateGroupCard(group);
    const pair = (group.pairs || [])[0];
    return pair ? duplicateCard(pair) : '';
  }).join('');
}

function dupSideData(x, side) {
  const isCanon = side === 'canonical';
  return {
    id: isCanon ? x.duplicate_of_id : x.id,
    source: isCanon ? x.canonical_source : x.source,
    sourceId: isCanon ? x.canonical_source_id : x.source_id,
    price: isCanon ? x.canonical_price_ty : x.price_ty,
    area: isCanon ? x.canonical_area_m2 : x.area_m2,
    frontage: isCanon ? x.canonical_frontage_m : x.frontage_m,
    depth: isCanon ? x.canonical_depth_m : x.depth_m,
    desc: isCanon ? x.canonical_description_excerpt : x.description_excerpt,
    img: isCanon ? x.canonical_image : x.image,
    dt: isCanon ? x.canonical_dt : x.dt,
    detail: isCanon ? x.canonical_detail_url : x.detail_url,
    originalUrl: isCanon ? x.canonical_url : x.url,
    title: isCanon ? x.canonical_title : x.title,
    ward: isCanon ? x.canonical_ward : x.ward,
    prop: isCanon ? x.canonical_property_type : x.property_type,
    road: isCanon ? x.canonical_road_name : x.road_name
  };
}

function dupConfidence(x) {
  const priceA = Number(x.price_ty || 0);
  const priceB = Number(x.canonical_price_ty || 0);
  const areaA = Number(x.area_m2 || 0);
  const areaB = Number(x.canonical_area_m2 || 0);
  let score = 82;
  if (priceA && priceB) score += Math.max(-16, 10 - Math.abs(priceA - priceB) / Math.max(priceA, priceB) * 90);
  if (areaA && areaB) score += Math.max(-10, 10 - Math.abs(areaA - areaB) / Math.max(areaA, areaB) * 120);
  if ((x.ward || '') && x.ward === x.canonical_ward) score += 4;
  if ((x.property_type || '') && x.property_type === x.canonical_property_type) score += 4;
  return Math.min(98, Math.max(58, Math.round(score)));
}

function dupMoneyPerM2(priceTy, areaM2) {
  const price = Number(priceTy || 0);
  const areaVal = Number(areaM2 || 0);
  if (!price || !areaVal) return '-';
  return `${(price * 1000 / areaVal).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} tr/m²`;
}

function dupLotSize(d) {
  const frontage = Number(d.frontage || 0);
  const depth = Number(d.depth || 0);
  if (frontage && depth) {
    return `${frontage.toLocaleString('vi-VN', { maximumFractionDigits: 1 })}x${depth.toLocaleString('vi-VN', { maximumFractionDigits: 1 })} (${area(d.area)})`;
  }
  return area(d.area);
}

function dupFact(label, value, tone = '') {
  if (value === undefined || value === null || value === '' || value === '-') return '';
  return `<span class="dup-fact ${tone}"><small>${esc(label)}</small>${esc(String(value))}</span>`;
}

function dupSourceLinks(d) {
  const original = d.originalUrl
    ? `<a class="dup-open-source" href="${esc(d.originalUrl)}" target="_blank" rel="noopener">Mở tin gốc</a>`
    : '';
  return `
    <div class="dup-source-links">
      <a href="${esc(d.detail)}" target="_blank" rel="noopener">AD-${esc(d.id)}</a>
      ${original}
    </div>
  `;
}

function dupListingPanel(x, side) {
  const d = dupSideData(x, side);
  const isCanon = side === 'canonical';
  const role = isCanon ? 'Tin gốc để so sánh' : 'Tin nghi trùng';
  const roleHint = isCanon ? 'Nếu gộp, hệ thống giữ tin này làm deal chính.' : 'Tin này sẽ được ẩn nếu admin xác nhận gộp.';
  const sourceName = SOURCE_NAMES[d.source] || d.source || '-';
  return `
    <section class="dup-ad-panel ${isCanon ? 'canonical' : 'candidate'}">
      <div class="dup-ad-role">
        <div>
          <span>${role}</span>
          <small>${roleHint}</small>
        </div>
        ${dupSourceLinks(d)}
      </div>
      <div class="dup-ad-body">
        <img class="ad-img" src="${esc(d.img || PLACEHOLDER)}" onerror="this.onerror=null;this.src='${PLACEHOLDER}'" loading="lazy" referrerpolicy="no-referrer" alt="">
        <div class="dup-ad-content">
          <a class="ad-title" href="${esc(d.detail)}" target="_blank" rel="noopener">${esc(d.title || 'Không có tiêu đề')}</a>
          <div class="dup-facts">
            ${dupFact('Giá', money(d.price), 'price')}
            ${dupFact('Đơn giá', dupMoneyPerM2(d.price, d.area))}
            ${dupFact('DT', dupLotSize(d))}
            ${dupFact('Khu vực', d.ward)}
            ${dupFact('Đường', d.road)}
            ${dupFact('Loại', PTYPES[d.prop] || d.prop)}
            ${dupFact('Nguồn', sourceName)}
            ${dupFact('Mã nguồn', d.sourceId)}
            ${dupFact('Ngày', shortDate(d.dt))}
          </div>
          <div class="ad-desc">${esc(d.desc || '-')}</div>
        </div>
      </div>
    </section>
  `;
}

function dupCompareRows(x) {
  const leftData = dupSideData(x, 'listing');
  const rightData = dupSideData(x, 'canonical');
  const priceA = Number(x.price_ty || 0);
  const priceB = Number(x.canonical_price_ty || 0);
  const areaA = Number(x.area_m2 || 0);
  const areaB = Number(x.canonical_area_m2 || 0);
  const priceNote = (!priceA || !priceB)
    ? 'Thiếu giá'
    : Math.abs(priceA - priceB) / Math.max(priceA, priceB) < 0.01
      ? 'Gần như bằng nhau'
      : `${priceA > priceB ? 'Tin nghi trùng cao hơn' : 'Tin gốc cao hơn'} ${(Math.abs(priceA - priceB) / Math.max(priceA, priceB) * 100).toFixed(1)}%`;
  const areaNote = (!areaA || !areaB)
    ? 'Thiếu diện tích'
    : `Lệch ${Math.abs(areaA - areaB).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} m²`;
  const roadNote = (leftData.road && rightData.road)
    ? (leftData.road === rightData.road ? 'Cùng tên đường' : 'Khác tên đường')
    : 'Thiếu tên đường';
  const rows = [
    ['Giá rao', money(leftData.price), money(rightData.price), priceNote],
    ['Đơn giá', dupMoneyPerM2(leftData.price, leftData.area), dupMoneyPerM2(rightData.price, rightData.area), 'So theo tr/m²'],
    ['Diện tích', dupLotSize(leftData), dupLotSize(rightData), areaNote],
    ['Khu vực', leftData.ward || '-', rightData.ward || '-', leftData.ward === rightData.ward ? 'Cùng khu' : 'Cần soi vị trí'],
    ['Tên đường', leftData.road || '-', rightData.road || '-', roadNote],
    ['Loại hình', PTYPES[leftData.prop] || leftData.prop || '-', PTYPES[rightData.prop] || rightData.prop || '-', leftData.prop === rightData.prop ? 'Trùng loại' : 'Cần xem lại'],
    ['Ngày đăng', shortDate(leftData.dt), shortDate(rightData.dt), 'Tin gốc là mốc đề xuất giữ']
  ];
  return rows.map(([label, left, right, note]) => `
    <div class="dup-summary-row">
      <strong>${esc(label)}</strong>
      <span>${esc(left)}</span>
      <span>${esc(right)}</span>
      <em>${esc(note)}</em>
    </div>
  `).join('');
}

function duplicateCard(x) {
  const confidence = dupConfidence(x);
  const title = x.suspected_duplicate ? 'Tin nghi trùng cần admin review' : 'Tin trùng cần rà lại';
  const subtitle = x.suspected_duplicate
    ? 'Hệ thống thấy giống cùng lô nhưng chưa đủ chắc để tự gộp. Mở tin gốc, so nội dung và quyết định giữ/gộp.'
    : 'Cặp này đã được đánh dấu trùng nhưng có điểm chưa chắc, cần admin xác nhận trước khi khóa dữ liệu.';
  const reasons = (x.qc_reasons || []).length
    ? `<div class="dup-review-reasons"><b>Lý do vào hàng chờ</b>${x.qc_reasons.map(r => `<span>${esc(r)}</span>`).join('')}</div>`
    : '';
  return `
    <article class="dup-card">
      <div class="dup-head">
        <div>
          <div class="dup-kicker">${title} <span class="deal-pill">DUP-${x.id}</span></div>
          <p>${subtitle}</p>
        </div>
        <div class="dup-score">
          <span>Độ giống</span>
          <strong>${confidence}%</strong>
        </div>
      </div>
      ${reasons}
      <div class="dup-grid">
        ${dupListingPanel(x, 'listing')}
        ${dupListingPanel(x, 'canonical')}
      </div>
      <div class="dup-summary">
        <div class="dup-summary-title">
          <strong>So sánh nhanh</strong>
          <span>Ưu tiên xem giá, diện tích, tên đường và nội dung mô tả trước khi bấm gộp.</span>
        </div>
        <div class="dup-summary-grid">
          <div class="dup-summary-row header">
            <strong>Tiêu chí</strong>
            <span>Tin nghi trùng</span>
            <span>Tin gốc</span>
            <em>Kết luận</em>
          </div>
          ${dupCompareRows(x)}
        </div>
      </div>
      <div class="dup-actions">
        <button class="primary-btn merge-btn" onclick="mergeDup(${x.id}, ${x.duplicate_of_id})">
          <strong>Gộp vào tin gốc</strong>
          <span class="dup-decision-copy">Ẩn tin nghi trùng, giữ tin gốc làm deal chính</span>
        </button>
        <button class="secondary-btn split-btn" onclick="splitDup(${x.id}, ${x.duplicate_of_id})">
          <strong>Khác lô</strong>
          <span class="dup-decision-copy">Giữ cả hai tin và không hỏi lại cặp này</span>
        </button>
      </div>
    </article>
  `;
}

function dupGroupDomId(group) {
  return String(group.group_id || '').replace(/[^a-zA-Z0-9_-]/g, '_');
}

function dupGroupMemberFacts(member) {
  const sourceName = SOURCE_NAMES[member.source] || member.source || '-';
  return `
    ${dupFact('Giá', money(member.price_ty), 'price')}
    ${dupFact('DT', dupLotSize({
      area: member.area_m2,
      frontage: member.frontage_m,
      depth: member.depth_m
    }))}
    ${dupFact('Khu vực', member.ward)}
    ${dupFact('Đường', member.road_name)}
    ${dupFact('Loại', PTYPES[member.property_type] || member.property_type)}
    ${dupFact('Nguồn', sourceName)}
    ${dupFact('Ngày', shortDate(member.dt))}
  `;
}

function dupGroupMemberRow(member, targetId) {
  const isTarget = Number(member.id) === Number(targetId);
  const sourceLink = member.url
    ? `<a href="${esc(member.url)}" target="_blank" rel="noopener">Mở tin gốc</a>`
    : '';
  const splitButton = !isTarget
    ? `<button type="button" class="dup-member-split-btn" onclick="splitDup(${Number(member.id || 0)}, ${Number(targetId || 0)})">Tách tin này</button>`
    : '';
  return `
    <div class="dup-group-member ${isTarget ? 'is-target' : ''}">
      <img class="ad-img" src="${esc(member.image || PLACEHOLDER)}" onerror="this.onerror=null;this.src='${PLACEHOLDER}'" loading="lazy" referrerpolicy="no-referrer" alt="">
      <div class="dup-group-member-body">
        <div class="dup-group-member-top">
          <a class="ad-title" href="${esc(member.detail_url || '#')}" target="_blank" rel="noopener">${esc(member.title || 'Không có tiêu đề')}</a>
          <span>${isTarget ? 'Tin giữ lại' : `AD-${esc(member.id)}`}</span>
        </div>
        <div class="dup-group-source-links">
          <a href="${esc(member.detail_url || '#')}" target="_blank" rel="noopener">AD-${esc(member.id)}</a>
          ${sourceLink}
          ${splitButton}
        </div>
        <div class="dup-facts">${dupGroupMemberFacts(member)}</div>
        <div class="ad-desc">${esc(member.description_excerpt || '-')}</div>
      </div>
    </div>
  `;
}

function duplicateGroupCard(group) {
  const gid = dupGroupDomId(group);
  const members = group.members || [];
  const targetId = Number(group.default_target_id || members[0]?.id || 0);
  const title = group.suspected_duplicate ? 'Cụm tin nghi trùng cần admin review' : 'Cụm tin trùng cần rà lại';
  const reasons = (group.qc_reasons || []).length
    ? `<div class="dup-review-reasons"><b>Lý do vào hàng chờ</b>${group.qc_reasons.map(r => `<span>${esc(r)}</span>`).join('')}</div>`
    : '';
  return `
    <article class="dup-card dup-group-card">
      <div class="dup-head">
        <div>
          <div class="dup-kicker">${title} <span class="deal-pill">Cụm ${esc(group.member_count || members.length)} tin</span></div>
          <p>Chọn một tin giữ lại làm deal chính, sau đó gộp các tin còn lại vào cùng lot history bằng override pairwise.</p>
        </div>
        <div class="dup-score">
          <span>Cặp review</span>
          <strong>${esc(group.pair_count || 0)}</strong>
        </div>
      </div>
      ${reasons}
      <div class="dup-group-toolbar">
        <label for="dup-target-${esc(gid)}">Tin giữ lại</label>
        <select id="dup-target-${esc(gid)}">
          ${members.map(member => `
            <option value="${esc(member.id)}" ${Number(member.id) === targetId ? 'selected' : ''}>
              AD-${esc(member.id)} · ${esc(member.ward || '-')} · ${money(member.price_ty)} · ${area(member.area_m2)}
            </option>
          `).join('')}
        </select>
      </div>
      <div class="dup-group-members">
        ${members.map(member => dupGroupMemberRow(member, targetId)).join('')}
      </div>
      <div class="dup-actions">
        <button class="primary-btn merge-btn" onclick="mergeDupGroup('${esc(group.group_id)}')">
          <strong>Gộp toàn bộ cụm</strong>
          <span class="dup-decision-copy">Giữ tin đã chọn, các tin còn lại vào lot history</span>
        </button>
        <button class="secondary-btn split-btn" onclick="showDupGroupPairs('${esc(group.group_id)}')">
          <strong>Để xử lý từng cặp</strong>
          <span class="dup-decision-copy">Không ghi dữ liệu, chỉ tải lại hàng chờ</span>
        </button>
      </div>
    </article>
  `;
}

function duplicateGroupPairList(group) {
  const pairs = group.pairs || [];
  return `
    <div class="dup-group-pair-list">
      <div class="dup-group-pair-head">
        <div>
          <strong>Xử lý từng cặp trong cụm ${esc(group.member_count || '')} tin</strong>
          <span>Mỗi cặp có thể gộp hoặc tách riêng; các tin khác trong cụm không bị ảnh hưởng.</span>
        </div>
        <button class="secondary-btn" onclick="hideDupGroupPairs('${esc(group.group_id)}')">Quay lại cụm</button>
      </div>
      ${pairs.map(pair => duplicateCard(pair)).join('')}
    </div>
  `;
}

function showDupGroupPairs(groupId) {
  duplicatePairModeGroups.add(String(groupId));
  loadDuplicates();
}

function hideDupGroupPairs(groupId) {
  duplicatePairModeGroups.delete(String(groupId));
  loadDuplicates();
}

async function mergeDup(id, target) {
  await fetchJSON('/admin/api/qc/duplicates/merge', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ listing_id: id, target_listing_id: target, note: 'admin_control_room_merge' })
  });
  loadDuplicates();
}

async function mergeDupGroup(groupId) {
  const group = duplicateGroupState.get(String(groupId));
  if (!group) return;
  const gid = dupGroupDomId(group);
  const target = Number(document.getElementById(`dup-target-${gid}`)?.value || group.default_target_id || 0);
  const listingIds = (group.members || [])
    .map(member => Number(member.id || 0))
    .filter(id => id && id !== target);
  if (!target || !listingIds.length) return;
  await fetchJSON('/admin/api/qc/duplicates/merge-bulk', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ listing_ids: listingIds, target_listing_id: target, note: 'admin_control_room_cluster_merge' })
  });
  loadDuplicates();
}

async function splitDup(id, target) {
  const note = window.prompt('Lý do tách lô?', 'not_same_lot') || 'not_same_lot';
  await fetchJSON('/admin/api/qc/duplicates/split', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ listing_id: id, target_listing_id: target, note })
  });
  loadDuplicates();
}

async function loadBlacklist() {
  const data = await fetchJSON('/admin/api/blacklist');
  const items = data.items || [];
  document.getElementById('blacklistCount').textContent = items.filter(x => x.active).length;
  const root = document.getElementById('blacklistRows');
  if (!items.length) {
    root.innerHTML = `<div class="empty">Chưa có SĐT trong blacklist.</div>`;
    return;
  }
  root.innerHTML = items.map(x => `
    <div class="blacklist-row">
      <strong>${esc(x.phone_norm)}</strong>
      <span>${esc(x.reason || '-')}</span>
      <span style="color:${x.active ? 'var(--green)' : 'var(--muted)'}">${x.active ? 'active' : 'inactive'}</span>
      <button class="secondary-btn" ${x.active ? '' : 'disabled'} onclick="deactivateBlacklist('${esc(x.phone_norm)}')">Deactivate</button>
    </div>
  `).join('');
}

async function addBlacklist() {
  const phone = document.getElementById('blacklistPhone').value.trim();
  const reason = document.getElementById('blacklistReason').value.trim();
  if (!phone) return;
  await fetchJSON('/admin/api/blacklist', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ phone, reason })
  });
  document.getElementById('blacklistPhone').value = '';
  document.getElementById('blacklistReason').value = '';
  loadBlacklist();
}

async function deactivateBlacklist(phone) {
  await fetchJSON('/admin/api/blacklist', {
    method: 'DELETE',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ phone })
  });
  loadBlacklist();
}

let _trnGal = {};
let _trnGalIds = [];
let _trnGalIdx = 0;
let _trnWardsLoaded = false;
let _trnWardCities = {};   // { city: [wards] }
let _trnAllWards = [];     // mọi phường có signal (kể cả ngoài CITY_MAP)
let _trnOffset = 0;
let _trnLoading = false;
let _trnHasMore = false;
let _trnChipDelegated = false;
const TRN_PAGE = 50;

function trnFilterQuery(offset = 0) {
  const city  = document.getElementById('trnCity')?.value || '';
  const ward  = document.getElementById('trnWard')?.value || '';
  const mos   = document.getElementById('trnMos')?.value || '0';
  const sort  = document.getElementById('trnSort')?.value || 'default';
  const p = new URLSearchParams({ limit: String(TRN_PAGE), sort, offset: String(offset) });
  if (city) p.set('city', city);
  if (ward) p.set('ward', ward);
  if (mos && mos !== '0') p.set('mos_min', mos);
  return p.toString();
}

function _trnPopulateWards(city) {
  const wardSel = document.getElementById('trnWard');
  if (!wardSel) return;
  const cur = wardSel.value;
  const list = city && _trnWardCities[city] ? _trnWardCities[city]
    : (_trnAllWards.length ? _trnAllWards : Object.values(_trnWardCities).flat().sort());
  wardSel.innerHTML = '<option value="">Tất cả phường</option>' +
    list.map(w => `<option value="${esc(w)}">${esc(w)}</option>`).join('');
  if (list.includes(cur)) wardSel.value = cur;
}

function _trnBindChipDelegation(root) {
  if (_trnChipDelegated) return;
  _trnChipDelegated = true;
  root.addEventListener('click', (ev) => {
    const chip = ev.target.closest('.chip');
    if (!chip || !root.contains(chip)) return;
    const group = chip.dataset.group;
    if (group !== 'reason') {
      root.querySelectorAll(`.chip[data-card="${chip.dataset.card}"][data-group="${group}"]`).forEach(c => c.classList.remove('active'));
    }
    chip.classList.toggle('active');
  });
}

async function loadTrainingItems(append = false) {
  if (_trnLoading) return;
  _trnLoading = true;
  try {
    if (!append) _trnOffset = 0;
    const data = await fetchJSON('/admin/api/ai-training/items?' + trnFilterQuery(_trnOffset));
    const root = document.getElementById('trainingGrid');
    const items = data.items || [];

    // Badge: luôn "chưa review / tổng signal"
    const badge = document.getElementById('trainingCount');
    if (badge) badge.textContent = `${data.pending || 0}/${data.total || 0}`;
    const meta = document.getElementById('trainingMeta');
    const shown = append ? (_trnOffset + items.length) : items.length;
    const queueLabel = data.queue_label || 'Review mới';
    if (meta) meta.textContent = `· ${queueLabel} · ${data.pending || 0} mục / ${data.total || 0} signal · hiển thị ${shown}`;

    // City + ward dropdowns (populate once)
    if (!_trnWardsLoaded && (data.ward_cities || data.wards)) {
      _trnWardCities = data.ward_cities || {};
      _trnAllWards = (data.wards || []).slice();
      const citySel = document.getElementById('trnCity');
      if (citySel) {
        citySel.innerHTML = '<option value="">Tất cả TP</option>' +
          Object.keys(_trnWardCities).map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
      }
      _trnPopulateWards('');
      _trnWardsLoaded = true;
    }

    _trnOffset += items.length;
    _trnHasMore = !!data.has_more;

    // Gallery store
    items.forEach(it => { _trnGal[it.id] = (it.images && it.images.length) ? it.images : []; });

    if (!items.length && !append) {
      root.innerHTML = `<div class="empty">Không có signal nào khớp bộ lọc.</div>`;
      _trnSyncSentinel();
      return;
    }
    const html = items.map(trainingCard).join('');
    if (append) root.insertAdjacentHTML('beforeend', html);
    else root.innerHTML = html;
    _trnBindChipDelegation(root);
    requestAnimationFrame(() => _trnSyncDescriptionToggles(root));
    _trnSyncSentinel();
  } finally {
    _trnLoading = false;
  }
}

// Sentinel cuối lưới: scroll tới → tự load thêm (infinite scroll)
let _trnObserver = null;
function _trnSyncSentinel() {
  const sent = document.getElementById('trnSentinel');
  if (!sent) return;
  sent.style.display = _trnHasMore ? 'block' : 'none';
  if (!_trnObserver) {
    _trnObserver = new IntersectionObserver((entries) => {
      if (entries.some(e => e.isIntersecting) && _trnHasMore && !_trnLoading) {
        loadTrainingItems(true);
      }
    }, { rootMargin: '400px' });
    _trnObserver.observe(sent);
  }
}

async function loadMoreTraining() {
  await loadTrainingItems(true);
}

async function saveLegalVerification(id, status) {
  const val = (suffix) => document.getElementById(`legal-${suffix}-${id}`)?.value || '';
  const payload = {
    listing_id: id,
    status,
    legal_road_text: val('road'),
    legal_ward: val('ward'),
    legal_area_m2: val('area'),
    legal_residential_m2: val('res'),
    thua_so: val('thua'),
    to_ban_do: val('to')
  };
  const result = await fetchJSON('/admin/api/legal-verification', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  if (result && result.ok) {
    await loadDataQualityQueue('legal_qc');
    await loadDataQualitySummary();
  }
}

function trnToggleExpand(id) {
  const card = document.querySelector(`.training-card[data-id="${id}"]`);
  const btn = document.getElementById(`expbtn-${id}`);
  if (!card) return;
  const expanded = card.classList.toggle('expanded');
  if (btn) btn.textContent = expanded ? '▲ Thu gọn' : '▼ Mở review';
}

function trnToggleDesc(id) {
  const wrap = document.querySelector(`.train-desc-wrap[data-desc-wrap="${id}"]`);
  const btn = document.querySelector(`.train-desc-toggle[data-desc-toggle="${id}"]`);
  if (!wrap) return;
  const expanded = wrap.classList.toggle('expanded');
  if (btn) btn.textContent = expanded ? 'Thu gọn' : 'Xem thêm';
}

function _trnSyncDescriptionToggles(scope = document) {
  scope.querySelectorAll('.train-desc-wrap').forEach(wrap => {
    const desc = wrap.querySelector('.train-desc');
    const btn = wrap.querySelector('.train-desc-toggle');
    if (!desc || !btn) return;
    const wasExpanded = wrap.classList.contains('expanded');
    if (wasExpanded) wrap.classList.remove('expanded');
    const needsToggle = desc.scrollHeight > desc.clientHeight + 1;
    if (wasExpanded) wrap.classList.add('expanded');
    btn.hidden = !needsToggle;
    if (!needsToggle) wrap.classList.remove('expanded');
    btn.textContent = wrap.classList.contains('expanded') ? 'Thu gọn' : 'Xem thêm';
  });
}

function openTrnGallery(id) {
  const imgs = _trnGal[id] || [];
  if (!imgs.length) return;
  _trnGalIds = imgs;
  _trnGalIdx = 0;
  _trnGalRender();
  document.getElementById('trnGallery').classList.add('open');
}
function closeTrnGallery() {
  document.getElementById('trnGallery').classList.remove('open');
}
function trnGalleryNav(delta) {
  if (!_trnGalIds.length) return;
  _trnGalIdx = (_trnGalIdx + delta + _trnGalIds.length) % _trnGalIds.length;
  _trnGalRender();
}
function _trnGalRender() {
  document.getElementById('trnGalleryImg').src = _trnGalIds[_trnGalIdx];
  document.getElementById('trnGalleryCounter').textContent =
    `${_trnGalIdx + 1} / ${_trnGalIds.length}`;
}

function trainingCard(x) {
  const cid = `card-${x.id}`;
  const explain = x.explain || {};
  const missing = (explain.missing_fields || []).length ? explain.missing_fields.join(', ') : 'không';
  const nImg = (x.images && x.images.length) || 0;
  const desc = (x.description || '').trim();
  const actualPpm2 = x.actual_ppm2 || x.price_per_m2 || '';
  const fairPpm2 = x.fair_ppm2 || '';
  const sourceFlags = (x.source_quality_flags || '').split(',').filter(Boolean);
  const fairTitle = x.fair_ty
    ? `(Fair Value: ${money(x.fair_ty)}${fairPpm2 ? ` · ${ppm2(fairPpm2)}` : ''})`
    : '';
  return `
    <article class="training-card" data-id="${x.id}">
      <div class="train-img-wrap">
        <img class="train-img" src="${esc(x.image || PLACEHOLDER)}" onerror="this.src=PLACEHOLDER" alt="">
        <div class="mos-chip">Biên an toàn ${Math.round(x.mos_pct || 0)}%</div>
        ${nImg ? `<button class="train-gallery-btn" onclick="openTrnGallery(${x.id})">🖼️ Ảnh (${nImg})</button>` : ''}
      </div>
      <div class="train-body">
        <div class="train-title">
          <a href="${esc(x.detail_url)}" target="_blank">${esc(x.ward || 'Unknown')}</a>
          <span>TD-${x.id}</span>
        </div>
        <div class="train-lines">
          <div><strong>${esc(x.title || 'Không có tiêu đề')}</strong></div>
          <div>${esc(x.road_type || 'Chưa rõ đường')} · ${esc(PTYPES[x.property_type] || x.property_type || 'Chưa rõ loại')}</div>
          <div>DT: <strong>${area(x.area_m2)}</strong> · Giá rao: <strong>${money(x.price_ty)}</strong> · Giá/m²: <strong>${ppm2(actualPpm2)}</strong></div>
        </div>
        ${desc ? `
          <div class="train-desc-wrap" data-desc-wrap="${x.id}">
            <div class="train-desc">${esc(desc)}</div>
            <button type="button" class="train-desc-toggle" data-desc-toggle="${x.id}" onclick="trnToggleDesc(${x.id})" hidden>Xem thêm</button>
          </div>` : ''}

        <div class="trn-review-cols${x.ai_verdict ? ' has-ai' : ''}">
          <div class="trn-review-main">
            <div class="review-box">
              <div class="review-title">Định giá AI ${fairTitle}</div>
              <div class="chip-row">
                <button class="chip" data-card="${cid}" data-group="valuation" data-value="cheap_real">Rẻ thật</button>
                <button class="chip" data-card="${cid}" data-group="valuation" data-value="fair">Giá hợp lý</button>
                <button class="chip" data-card="${cid}" data-group="valuation" data-value="overpriced">Đang cao</button>
                <button class="chip" data-card="${cid}" data-group="valuation" data-value="fake_price">Giá ảo</button>
                <button class="chip" data-card="${cid}" data-group="valuation" data-value="cannot_price">Không định giá</button>
              </div>
              <ul class="explain-list">
                <li>Score ${Math.round(x.signal_score || 0)}, segment ${esc(x.segment || '-')} (${x.n_segment || 0} mẫu)</li>
                <li>Giá thực ${money(x.price_ty)} (${ppm2(actualPpm2)}), fair ${money(x.fair_ty)} (${ppm2(fairPpm2)}), thiếu field: ${esc(missing)}</li>
                ${sourceFlags.length ? `<li>Source QC: ${sourceFlags.map(esc).join(', ')}</li>` : ''}
              </ul>
              <div class="review-title" style="margin-top:10px">Nguyên nhân</div>
              <div class="chip-row">
                ${[['bad_fengshui','Phong thủy xấu'],['deep_alley','Hẻm sâu'],['corner_lot','Đất góc'],['bait_listing','Tin mồi'],['fake_price','Giá ảo']].map(([v,l]) => `<button class="chip reason-chip" data-card="${cid}" data-group="reason" data-value="${v}">${l}</button>`).join('')}
              </div>
            </div>
            <button class="primary-btn save-training" onclick="saveTraining(${x.id})">Lưu nhãn định giá</button>
          </div>
          <div class="trn-review-aside">${x.ai_verdict ? `
            <div class="review-box" style="opacity:.92;height:100%">
              <div class="review-title">🤖 Claude pre-review</div>
              <ul class="explain-list">
                <li><strong>${esc(x.ai_verdict)}</strong>${x.ai_confidence != null ? ` · ${Math.round(x.ai_confidence * 100)}%` : ''}</li>
                ${x.ai_reasoning ? `<li>${esc(x.ai_reasoning)}</li>` : ''}
                ${(() => { let f = []; try { f = JSON.parse(x.ai_red_flags || '[]'); } catch (e) { f = []; } return (f && f.length) ? `<li>🚩 ${f.map(esc).join(', ')}</li>` : ''; })()}
                ${x.ai_needs_map_check ? `<li>🗺️ Cần kiểm tra quy hoạch/pháp lý/vị trí</li>` : ''}
              </ul>
            </div>` : ''}</div>
        </div>
      </div>
    </article>
  `;
}

function dataQualityReviewCard(x, queue) {
  const nImg = (x.images && x.images.length) || 0;
  const desc = (x.description || '').trim();
  const actualPpm2 = x.actual_ppm2 || x.price_per_m2 || '';
  const fairPpm2 = x.fair_ppm2 || '';
  const sourceFlags = (x.source_quality_flags || '').split(',').filter(Boolean);
  const explain = x.explain || {};
  const missing = (explain.missing_fields || []).length ? explain.missing_fields.join(', ') : 'không';
  const legal = x.legal_summary || {};
  const legalFlags = String(legal.flags || '').split(',').filter(Boolean);
  const showLegalTools = queue === 'legal_qc' && String(legal.status || '').trim() !== 'has_document';
  const legalTools = showLegalTools ? `
        <div class="review-box legal-qc-box">
          <div class="review-title">Legal QC · ${esc(legal.status || 'unverified')} · ${Math.round(legal.trust_score || legal.confidence_score || 0)}%</div>
          <ul class="explain-list">
            <li>Thửa/tờ: ${esc(legal.thua_so || '-')} / ${esc(legal.to_ban_do || '-')}</li>
            <li>DT sổ: ${area(legal.legal_area_m2)} · Thổ cư: ${area(legal.legal_residential_m2)}</li>
            <li>Phường: ${esc(legal.legal_ward || '-')} · Đường: ${esc(legal.legal_road_text || '-')}</li>
            ${legalFlags.length ? `<li>Flags: ${legalFlags.map(esc).join(', ')}</li>` : ''}
          </ul>
          <div class="legal-qc-grid">
            <input id="legal-road-${x.id}" value="${esc(legal.legal_road_text || '')}" placeholder="Đường trên sổ">
            <input id="legal-ward-${x.id}" value="${esc(legal.legal_ward || '')}" placeholder="Phường trên sổ">
            <input id="legal-area-${x.id}" value="${esc(legal.legal_area_m2 || '')}" placeholder="DT sổ">
            <input id="legal-res-${x.id}" value="${esc(legal.legal_residential_m2 || '')}" placeholder="Thổ cư">
            <input id="legal-thua-${x.id}" value="${esc(legal.thua_so || '')}" placeholder="Thửa số">
            <input id="legal-to-${x.id}" value="${esc(legal.to_ban_do || '')}" placeholder="Tờ bản đồ">
          </div>
          <div class="chip-row">
            <button class="secondary-btn legal-qc-action" onclick="saveLegalVerification(${x.id}, 'verified')">Xác nhận đúng sổ</button>
            <button class="secondary-btn legal-qc-action" onclick="saveLegalVerification(${x.id}, 'needs_review')">Cần soi tiếp</button>
            <button class="secondary-btn legal-qc-action" onclick="saveLegalVerification(${x.id}, 'conflict')">Có xung đột</button>
          </div>
        </div>` : '';
  return `
    <article class="training-card quality-review-card" data-id="${x.id}">
      <div class="train-img-wrap">
        <img class="train-img" src="${esc(x.image || PLACEHOLDER)}" onerror="this.src=PLACEHOLDER" alt="">
        <div class="mos-chip">Biên an toàn ${Math.round(x.mos_pct || 0)}%</div>
        ${nImg ? `<button class="train-gallery-btn" onclick="openTrnGallery(${x.id})">Ảnh (${nImg})</button>` : ''}
      </div>
      <div class="train-body">
        <div class="train-title">
          <a href="${esc(x.detail_url)}" target="_blank">${esc(x.ward || 'Unknown')}</a>
          <span>TD-${x.id}</span>
        </div>
        <div class="train-lines">
          <div><strong>${esc(x.title || 'Không có tiêu đề')}</strong></div>
          <div>${esc(SOURCE_NAMES[x.source] || x.source || '-')} · ${esc(x.road_type || 'Chưa rõ đường')} · ${esc(PTYPES[x.property_type] || x.property_type || 'Chưa rõ loại')}</div>
          <div>DT: <strong>${area(x.area_m2)}</strong> · Giá rao: <strong>${money(x.price_ty)}</strong> · Giá/m²: <strong>${ppm2(actualPpm2)}</strong></div>
        </div>
        ${desc ? `
          <div class="train-desc-wrap" data-desc-wrap="${x.id}">
            <div class="train-desc">${esc(desc)}</div>
            <button type="button" class="train-desc-toggle" data-desc-toggle="${x.id}" onclick="trnToggleDesc(${x.id})" hidden>Xem thêm</button>
          </div>` : ''}
        ${legalTools}
        <div class="review-box">
          <div class="review-title">Thông tin kiểm dịch</div>
          <ul class="explain-list">
            <li>Queue: ${esc(queue)} · Feedback: ${esc(x.feedback_verdict || '-')} · Valuation: ${esc(x.valuation_verdict || '-')} · Data: ${esc(x.extraction_verdict || '-')}</li>
            <li>Score ${Math.round(x.signal_score || 0)}, segment ${esc(x.segment || '-')} (${x.n_segment || 0} mẫu)</li>
            <li>Giá thực ${money(x.price_ty)} (${ppm2(actualPpm2)}), fair ${money(x.fair_ty)} (${ppm2(fairPpm2)}), thiếu field: ${esc(missing)}</li>
            ${sourceFlags.length ? `<li>Source QC: ${sourceFlags.map(flag => esc(qualityFlagLabel(flag))).join(', ')}</li>` : ''}
          </ul>
        </div>
      </div>
    </article>
  `;
}

async function saveTraining(id) {
  const card = document.querySelector(`.training-card[data-id="${id}"]`);
  const valuation = card.querySelector('.chip[data-group="valuation"].active')?.dataset.value || '';
  if (!valuation) {
    alert('Chọn nhãn định giá trước khi lưu.');
    return;
  }
  const tags = Array.from(card.querySelectorAll('.chip[data-group="reason"].active')).map(x => x.dataset.value);
  let verdict;
  if (tags.includes('fake_price') || valuation === 'fake_price') {
    verdict = 'fake_price';
  } else {
    verdict = valuation;
  }
  await fetchJSON('/admin/api/ai-training/feedback', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      listing_id: id,
      verdict,
      extraction_verdict: 'all_correct',
      valuation_verdict: valuation,
      reason_tags: tags,
      reason_code: tags[0] || valuation,
      reason_text: 'admin_valuation_training'
    })
  });
  card.remove();
}

let growthPeriod = 'week', growthCharts = {}, growthLoadSequence = 0;
let growthChartLibraryPromise = null;
const GROWTH_CHART_SRC = 'https://cdn.jsdelivr.net/npm/chart.js@4.4.4/dist/chart.umd.min.js';
const growthFmt = value => Number(value || 0).toLocaleString('vi-VN');
const growthDelta = value => value == null ? '?' : (value > 0 ? '+' : '') + Number(value).toLocaleString('vi-VN') + '%';

function ensureGrowthChartLibrary() {
  if (window.Chart) return Promise.resolve(window.Chart);
  if (growthChartLibraryPromise) return growthChartLibraryPromise;
  growthChartLibraryPromise = new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = GROWTH_CHART_SRC;
    script.async = true;
    script.onload = () => resolve(window.Chart);
    script.onerror = () => {
      growthChartLibraryPromise = null;
      reject(new Error('chart_library_failed'));
    };
    document.head.appendChild(script);
  });
  return growthChartLibraryPromise;
}

function growthOptions() {
  const text = getComputedStyle(document.documentElement).getPropertyValue('--ink').trim() || '#334155';
  return { responsive: true, maintainAspectRatio: false, locale: 'vi-VN',
    animation: matchMedia('(prefers-reduced-motion: reduce)').matches ? false : { duration: 300 },
    interaction: { mode: 'index', intersect: false },
    plugins: { legend: { labels: { color: text, usePointStyle: true } } },
    scales: { x: { ticks: { color: text, maxRotation: 0 }, grid: { display: false } }, y: { beginAtZero: true, ticks: { color: text, precision: 0 } } } };
}

function renderGrowthCharts(data) {
  if (!window.Chart) return;
  Object.values(growthCharts).forEach(chart => chart.destroy());
  const labels = data.series.map(row => row.label), datasets = [];
  data.filters.sources.forEach(source => {
    const fb = source === 'facebook', name = fb ? 'Facebook' : 'Guland';
    datasets.push({ type: 'bar', label: 'Tin cào · ' + name, data: data.series.map(row => row.by_source[source].crawled), backgroundColor: fb ? '#2563eb99' : '#f59e0b99', borderColor: fb ? '#2563eb' : '#f59e0b', borderWidth: 1 });
    datasets.push({ type: 'line', label: 'Signal · ' + name, data: data.series.map(row => row.by_source[source].signals), borderColor: fb ? '#16a34a' : '#dc2626', pointStyle: fb ? 'circle' : 'triangle', borderDash: fb ? [] : [6, 4], tension: .25 });
  });
  growthCharts.source = new Chart('growthSourceChart', { data: { labels, datasets }, options: growthOptions() });
  const one = (id, label, key, color) => new Chart(id, { type: 'line', data: { labels, datasets: [{ label, data: data.series.map(row => row[key]), borderColor: color, backgroundColor: color + '22', fill: true, tension: .25 }] }, options: growthOptions() });
  growthCharts.unique = one('growthUniqueChart', 'BĐS unique · nguồn đã chọn', 'unique_lots', '#7c3aed');
  growthCharts.drop = one('growthDropChart', 'Giảm giá · nguồn đã chọn', 'price_drops', '#dc2626');
  const trafficDays = (data.traffic?.days || []).filter(row => row.day <= growthVietnamToday());
  growthCharts.traffic = new Chart('growthTrafficChart', { type: 'line', data: {
    labels: trafficDays.map(row => row.day.slice(8, 10) + '/' + row.day.slice(5, 7)),
    datasets: [
      { label: 'Lượt xem', data: trafficDays.map(row => data.traffic.first_measured_day && row.day >= data.traffic.first_measured_day ? row.views : null), borderColor: '#2563eb' },
      { label: 'Phiên bắt đầu', data: trafficDays.map(row => row.sessions || null), borderColor: '#16a34a' }
    ]
  }, options: growthOptions() });
  growthCharts.users = new Chart('growthUserChart', { type: 'line', data: { labels, datasets: [
    { label: 'Đăng ký · toàn hệ thống', data: data.series.map(row => row.signups), borderColor: '#7c3aed', tension: .25 },
    { label: 'Lead · nguồn đã chọn', data: data.series.map(row => row.leads), borderColor: '#16a34a', borderDash: [6, 4], pointStyle: 'rectRot', tension: .25 }
  ] }, options: growthOptions() });
}

function renderGrowthMarketing(marketing) {
  const safeMarketing = marketing && typeof marketing === 'object' ? marketing : {};
  const coverage = safeMarketing.coverage && typeof safeMarketing.coverage === 'object' ? safeMarketing.coverage : {};
  const channels = Array.isArray(safeMarketing.channels) ? safeMarketing.channels : [];
  const landingPages = Array.isArray(safeMarketing.landing_pages) ? safeMarketing.landing_pages : [];
  const campaigns = Array.isArray(safeMarketing.campaigns) ? safeMarketing.campaigns : [];
  const ctaTargets = Array.isArray(safeMarketing.cta_targets) ? safeMarketing.cta_targets : [];
  const dashboardHandoffs = safeMarketing.dashboard_handoffs && typeof safeMarketing.dashboard_handoffs === 'object' ? safeMarketing.dashboard_handoffs : {};
  const directlyAttributed = safeMarketing.directly_attributed && typeof safeMarketing.directly_attributed === 'object' ? safeMarketing.directly_attributed : {};
  const unattributed = safeMarketing.unattributed && typeof safeMarketing.unattributed === 'object' ? safeMarketing.unattributed : {};
  const channelLabels = {
    organic: 'Organic', social: 'Social', ai: 'AI referral',
    direct_unknown: 'Direct / chưa rõ', legacy_unknown: 'Legacy chưa gắn kênh'
  };
  const channelRoot = document.getElementById('growthMarketingChannels');
  const coverageRoot = document.getElementById('growthMarketingCoverage');
  const emptyRoot = document.getElementById('growthMarketingEmpty');
  const landingRoot = document.getElementById('growthLandingTableBody');
  const campaignRoot = document.getElementById('growthCampaignTableBody');
  const ctaRoot = document.getElementById('growthCtaTableBody');
  if (!channelRoot || !coverageRoot || !emptyRoot || !landingRoot || !campaignRoot || !ctaRoot) return;

  channelRoot.innerHTML = channels.map(row => (
    '<article class="growth-marketing-channel"><span>' + esc(channelLabels[row.channel] || row.channel || 'Chưa rõ') + '</span>' +
    '<strong>' + growthFmt(row.current_views) + '</strong>' +
    '<small>Kỳ trước ' + growthFmt(row.previous_views) + '</small></article>'
  )).join('');

  const directLeadEvents = Number(directlyAttributed.lead_events_current || 0);
  const directLeadRows = Number(directlyAttributed.lead_rows_current || 0);
  const unattributedEvents = Number(unattributed.lead_events_current || 0);
  const unattributedRows = Number(unattributed.lead_rows_current || 0);
  const filteredDashboardCtas = Number(dashboardHandoffs.filtered_cta_clicks_current || 0);
  const toolRoot = document.getElementById('growthToolsTableBody');
  if (toolRoot) {
    const usage = safeMarketing.tool_usage || {};
    toolRoot.innerHTML = [['valuation', 'Định giá'], ['land_price', 'Bảng giá đất']].map(([key, label]) => {
      const row = (usage[key] || {}).current || {};
      return '<tr><th scope="row">' + label + '</th>' + ['start', 'success', 'empty', 'error'].map(step => '<td>' + growthFmt(row[step] || 0) + '</td>').join('') + '</tr>';
    }).join('');
  }
  const coverageParts = [
    'Số liệu là lượt sự kiện, không phải số người duy nhất.',
    'Page-view có kênh: ' + growthFmt(coverage.with_stable_channel) + '/' + growthFmt(coverage.event_count) + '.',
    'Lead gán trực tiếp: ' + growthFmt(directLeadEvents) + ' event submit và ' + growthFmt(directLeadRows) + ' dòng lead.',
    'CTA vào dashboard đã có filter: ' + growthFmt(filteredDashboardCtas) + '.',
    'Chưa gán: ' + growthFmt(unattributedEvents) + ' event và ' + growthFmt(unattributedRows) + ' dòng lead.'
  ];
  if (Number(coverage.without_stable_channel || 0) > 0) {
    coverageParts.push(growthFmt(coverage.without_stable_channel) + ' page-view cũ được giữ là legacy_unknown.');
  }
  if (coverage.truncated) coverageParts.push('Kết quả đã chạm giới hạn đọc an toàn; số liệu có thể chưa đầy đủ.');
  coverageRoot.textContent = coverageParts.join(' ');

  const emptyRow = columns => '<tr><td colspan="' + columns + '">Chưa có dữ liệu trực tiếp trong kỳ này.</td></tr>';
  landingRoot.innerHTML = landingPages.length ? landingPages.map(row => (
    '<tr><td>' + esc(row.path || '-') + '</td><td>' + growthFmt(row.current_views) + '</td>' +
    '<td>' + growthFmt(row.previous_views) + '</td><td>' + growthFmt(row.direct_lead_events) + '</td>' +
    '<td>' + growthFmt(row.direct_lead_rows) + '</td></tr>'
  )).join('') : emptyRow(5);
  campaignRoot.innerHTML = campaigns.length ? campaigns.map(row => {
    const key = [row.utm_source || '-', row.utm_medium || '-', row.utm_campaign || '-'].join(' / ');
    return '<tr><td>' + esc(key) + '</td><td>' + growthFmt(row.current_views) + '</td>' +
      '<td>' + growthFmt(row.cta_clicks) + '</td><td>' + growthFmt(row.direct_lead_events) + '</td>' +
      '<td>' + growthFmt(row.direct_lead_rows) + '</td></tr>';
  }).join('') : emptyRow(5);
  ctaRoot.innerHTML = ctaTargets.length ? ctaTargets.map(row => (
    '<tr><td>' + esc(row.cta_name || '-') + '</td><td>' + esc(row.destination || '-') + '</td>' +
    '<td>' + growthFmt(row.current_clicks) + '</td><td>' + growthFmt(row.previous_clicks) + '</td></tr>'
  )).join('') : emptyRow(4);

  emptyRoot.hidden = Boolean(
    Number(coverage.event_count || 0) || landingPages.length || campaigns.length ||
    ctaTargets.length || filteredDashboardCtas || directLeadEvents || directLeadRows || unattributedEvents || unattributedRows
  );
}

function renderGrowthBehavior(behavior = {}) {
  const labels = {
    listing_map_opened: 'Mở bản đồ',
    planning_lookup: 'Mở chú giải, nguồn hoặc tra quy hoạch',
    tool_used: 'Thao tác định giá và bảng giá đất',
    modal_open: 'Mở chi tiết tin',
    watchlist_create: 'Tạo danh sách theo dõi',
    signup_completed: 'Hoàn tất đăng ký'
  };
  const rate = (n, total) => total ? growthFmt(Math.round(n * 1000 / total) / 10) + '%' : '—';
  document.getElementById('growthRetention').innerHTML = ['d1', 'd7'].map((key, index) => {
    const { returned = 0, eligible = 0 } = (behavior.retention || {})[key] || {};
    return '<article class="growth-marketing-channel"><span>Quay lại ngày ' + (index ? '7' : '1') + '</span>' +
      '<strong>' + rate(returned, eligible) + '</strong><small>' + growthFmt(returned) + '/' +
      growthFmt(eligible) + ' tài khoản đăng ký trong kỳ, đã đủ thời gian theo dõi</small></article>';
  }).join('');
  document.getElementById('growthBehaviorActions').innerHTML = Object.entries(labels).map(([key, label]) => {
    const row = (behavior.features || {})[key] || {};
    return '<tr><th scope="row">' + esc(label) + '</th>' +
      ['current', 'previous', 'accounts'].map(field => '<td>' + growthFmt(row[field] || 0) + '</td>').join('') + '</tr>';
  }).join('');
  const orders = behavior.orders || [];
  document.getElementById('growthBehaviorOrders').innerHTML = orders.length ? orders.map(row =>
    '<tr><th scope="row">' + esc(row.product_slug) + '</th><td>' + growthFmt(row.created) +
    '</td><td>' + growthFmt(row.converted) + ' · ' + rate(row.converted, row.created) +
    '</td><td>' + growthFmt(row.pending) + '</td><td>' + growthFmt(row.unpaid_closed) +
    '</td><td>' + growthFmt(row.revenue) + ' ' + esc(row.currency) +
    ' · ' + growthFmt(row.paid) + ' đơn</td></tr>'
  ).join('') : '<tr><td colspan="6">Chưa có đơn tạo hoặc thanh toán trong kỳ này.</td></tr>';
}

let growthTraffic = {}, growthTrafficPageIndex = 0;
const trafficEl = id => document.getElementById(id);
const trafficRatio = (n, total) => total ? growthFmt(n) + '/' + growthFmt(total) + ' · ' + growthFmt(Math.round(n * 100 / total)) + '%' : '—';

function filteredTrafficPages() {
  const query = trafficEl('growthTrafficSearch').value.trim().toLowerCase();
  const sort = trafficEl('growthTrafficSort').value;
  const rows = (growthTraffic.pages || []).filter(row => row.path.includes(query));
  if (sort === 'short') rows.sort((a, b) => b.short - a.short);
  if (sort === 'reading') rows.sort((a, b) => b.reached_75 - a.reached_75);
  return rows;
}

function renderTrafficPages() {
  const rows = filteredTrafficPages();
  const size = 25;
  const totalPages = Math.max(1, Math.ceil(rows.length / size));
  const offset = growthTrafficPageIndex * size;
  trafficEl('growthTrafficPage').textContent = rows.length
    ? growthFmt(offset + 1) + '–' + growthFmt(Math.min(offset + size, rows.length)) + ' / ' + growthFmt(rows.length) + ' trang'
    : '0 trang';
  trafficEl('growthTrafficPrev').disabled = growthTrafficPageIndex === 0;
  trafficEl('growthTrafficNext').disabled = growthTrafficPageIndex + 1 >= totalPages;
  trafficEl('growthTrafficCsv').disabled = !rows.length;
  trafficEl('growthPageEngagement').innerHTML = rows.length ? rows.slice(offset, offset + size).map(row => {
    const scroll = row.scroll_views ? '<details class="growth-scroll"><summary>Đến 75%: ' +
      trafficRatio(row.reached_75, row.scroll_views) + '</summary><dl>' + [25, 50, 75, 90].map(mark =>
        '<dt>Đến ' + mark + '%</dt><dd>' + trafficRatio(row['reached_' + mark], row.scroll_views) + '</dd>'
      ).join('') + '</dl></details>' : '—';
    const path = esc(row.path);
    const pageLink = /^\/(?:[a-z0-9-]+(?:\/[a-z0-9-]+)*)?$/.test(row.path)
      ? '<a href="' + path + '" target="_blank" rel="noopener noreferrer">' + path + '</a>' : path;
    return '<tr><th scope="row">' + pageLink + (row.views < 30 ? '<small>Mẫu thấp</small>' : '') +
      '</th><td><strong>' + growthFmt(row.views) + '</strong><small>Kỳ trước ' + growthFmt(row.previous_views) + '</small>' +
      '</td><td>' + (row.page_sessions ? growthFmt(row.page_sessions) : '—') + '</td><td>' +
      (row.timed ? growthFmt(row.median_seconds) + ' giây<small>' + growthFmt(row.timed) + ' lượt đủ tín hiệu</small>' : '—') +
      '</td><td>' + trafficRatio(row.short, row.completed) + '</td><td>' + scroll +
      '</td><td>' + growthFmt(row.map_click_views) + '</td></tr>';
  }).join('') : '<tr><td colspan="7">' + (growthTraffic.pages?.length ? 'Không có trang khớp từ khóa.' : 'Chưa có lượt xem trong kỳ này.') + '</td></tr>';
}

function growthVietnamToday() {
  return new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Ho_Chi_Minh' });
}

function renderTraffic(traffic = {}) {
  growthTraffic = traffic;
  growthTrafficPageIndex = 0;
  const days = (traffic.days || []).filter(row => row.day <= growthVietnamToday());
  const views = days.reduce((sum, row) => sum + row.views, 0);
  const sessions = days.reduce((sum, row) => sum + row.sessions, 0);
  const precount = traffic.previous_total || 0;
  const delta = precount ? growthDelta(Math.round((views - precount) * 1000 / precount) / 10) + ' so với kỳ trước' : 'Kỳ trước: ' + growthFmt(precount) + ' lượt';
  const funnel = traffic.planning || {};
  const ward = traffic.ward_lookup || {};
  trafficEl('growthTrafficMetrics').innerHTML = [
    ['Lượt xem đo được', growthFmt(views), delta],
    ['Phiên bắt đầu', sessions ? growthFmt(sessions) : '—', sessions ? 'Trong kỳ đang xem' : 'Chưa ghi nhận phiên bắt đầu'],
    ['Tra quy hoạch có kết quả', funnel.searched ? trafficRatio(funnel.result, funnel.searched) : '—', 'Trên các phiên đã gửi tra cứu trong phễu'],
    ['Tra cứu từ trang địa bàn', growthFmt(funnel.area_searched || 0) + ' / ' + growthFmt(funnel.area_clicked || 0),
      'Phiên gửi tra cứu / bấm Maps từ Dĩ An, Thuận An, Bến Cát'],
    ['Tra phường Thủ Dầu Một', trafficRatio(ward.result || 0, ward.started), ward.started
      ? 'Phiên hiện kết quả / phiên tìm hoặc chọn phường' : 'Chưa có phiên tra phường trong kỳ'],
    ['Bấm từ phường đã chọn', growthFmt(ward.planning || 0) + ' / ' + growthFmt(ward.listings || 0),
      'Số phiên bấm xem quy hoạch / xem tin rao']
  ].map(([label, value, note]) => '<article class="surface growth-metric"><span>' + label +
      '</span><strong>' + value + '</strong><small>' + note + '</small></article>').join('');
  trafficEl('growthTrafficSummary').textContent = traffic.truncated
    ? 'Danh sách URL đã chạm giới hạn. Chọn kỳ ngắn hơn để xem thêm.'
    : views ? 'Chọn một ngày trong bảng để xem các trang được mở.' : 'Chưa ghi nhận lượt xem trong kỳ này.';
  trafficEl('growthTrafficDays').innerHTML = days.slice().reverse().map(row => {
    const measured = traffic.first_measured_day && row.day >= traffic.first_measured_day;
    return '<tr><th scope="row"><button type="button" data-traffic-day="' + esc(row.day) + '">' + esc(row.day) +
      '</button>' + (row.day === growthVietnamToday() ? ' · Chưa hết ngày' : '') + '</th><td>' +
      (measured ? growthFmt(row.views) : 'Chưa có dữ liệu') + '</td><td>' +
      (row.sessions ? growthFmt(row.sessions) : '—') + '</td></tr>';
  }).join('');
  renderTrafficPages();
  const steps = [
    ['entered', 'Mở trang quy hoạch'], ['clicked', 'Bấm mở Maps'], ['ready', 'Maps khởi tạo'],
    ['searched', 'Gửi tra cứu'], ['result', 'Nhận kết quả']
  ].map(([key, label]) => ({ label, count: funnel[key] || 0 }));
  const total = steps[0].count;
  const losses = steps.slice(1).map((step, index) => steps[index].count - step.count);
  const biggest = Math.max(...losses);
  const index = losses.indexOf(biggest);
  trafficEl('growthFunnelInsight').textContent = !total ? 'Chưa đủ phiên đã kết thúc để xem phễu.'
    : biggest > 0 ? 'Rớt nhiều nhất từ “' + steps[index].label + '” đến “' + steps[index + 1].label +
      '”: ' + growthFmt(biggest) + ' phiên.' + (steps[index].count < 30 ? ' Mẫu thấp.' : '')
      : 'Không ghi nhận phiên rớt giữa các bước trong kỳ.';
  trafficEl('growthPlanningFunnel').innerHTML = total ? steps.map((step, i) =>
    '<li><div><span>' + step.label + '</span><strong>' + growthFmt(step.count) + '</strong></div>' +
    '<progress value="' + step.count + '" max="' + total + '" aria-label="' + step.label + '"></progress>' +
    (i > 0 && steps[i - 1].count ? '<small>Chưa tới bước này: ' + trafficRatio(losses[i - 1], steps[i - 1].count) + '</small>' : '') + '</li>'
  ).join('') : '';
  trafficEl('growthPlanningOutcomes').textContent = 'Phiên gặp lỗi mở Maps: ' + growthFmt(funnel.map_error) +
    ' · Không tìm thấy thửa: ' + growthFmt(funnel.empty) + ' · Lỗi tra cứu: ' + growthFmt(funnel.lookup_error);
}

function exportTrafficCsv() {
  const columns = ['path', 'views', 'previous_views', 'page_sessions', 'median_seconds', 'timed',
    'completed', 'short', 'scroll_views', 'reached_25', 'reached_50', 'reached_75', 'reached_90', 'map_click_views'];
  const lines = [columns.join(','), ...filteredTrafficPages().map(row => columns.map(key => row[key] ?? '').join(','))];
  const url = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'radar-traffic-' + growthPeriod + '-' + growthAnchor.value + '.csv';
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function renderGrowth(data) {
  const dateLabel = value => value.toLocaleDateString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' });
  const start = new Date(data.range.current_start);
  const end = new Date(new Date(data.range.current_end).getTime() - 1);
  trafficEl('growthDateRange').textContent = (dateLabel(start) === dateLabel(end) ? dateLabel(start) :
    dateLabel(start) + ' – ' + dateLabel(end)) + ' · giờ Việt Nam';
  const metrics = [['crawled','Tin cào','Nguồn đã chọn'],['signals','Signal','Actionable hiện tại'],['price_drops','Tin giảm giá','Lần giảm tin cậy đầu tiên'],['unique_lots','BĐS unique','Không tính repost'],['signups','Người dùng đăng ký','Toàn hệ thống · không phụ thuộc nguồn'],['leads','Lead hỏi đất','Nguồn đã chọn']];
  growthKpis.innerHTML = metrics.map(([key,label,note]) => {
    const item = data.summary[key];
    const parts = item.by_source ? data.filters.sources.map(source => (source === 'facebook' ? 'Facebook' : 'Guland') + ': ' + growthFmt(item.by_source[source].current)).join(' · ') : '';
    const unknown = key === 'leads' ? ' · Không xác định nguồn: ' + growthFmt(item.unattributed_current) : '';
    return '<article class="surface growth-kpi"><span>' + esc(label) + '</span><strong>' + growthFmt(item.current) + '</strong><small>' + growthDelta(item.delta_pct) + ' so kỳ trước · Lũy kế ' + growthFmt(item.overall) + '</small><p>' + esc(note + (parts ? ' · ' + parts : '') + unknown) + '</p></article>';
  }).join('');
  const ratios = [['Signal yield',data.ratios.signal_yield_pct,'%','Nguồn đã chọn'],['Unique-lot yield',data.ratios.unique_lot_yield_pct,'%','Nguồn đã chọn'],['Active users',data.ratios.active_users,'','Toàn hệ thống · không phụ thuộc nguồn'],['Lead → đặt cọc',data.ratios.lead_to_deposit_pct,'%','Lead gắn nguồn đã chọn']];
  growthRatios.innerHTML = ratios.map(([label,value,suffix,note]) => '<article class="surface growth-ratio"><span>' + esc(label) + '</span><strong>' + (value == null ? '?' : growthFmt(value) + suffix) + '</strong><small>' + esc(note) + '</small></article>').join('');
  renderGrowthMarketing(data.marketing);
  renderGrowthBehavior(data.behavior);
  renderTraffic(data.traffic);
  growthTableBody.innerHTML = data.series.map(row => '<tr><td>' + esc(row.label) + '</td><td>' + growthFmt(row.crawled) + '</td><td>' + growthFmt(row.signals) + '</td><td>' + growthFmt(row.unique_lots) + '</td><td>' + growthFmt(row.price_drops) + '</td><td>' + growthFmt(row.signups) + '</td><td>' + growthFmt(row.leads) + '</td></tr>').join('');
  growthEmpty.hidden = !data.series.every(row => !row.crawled && !row.signals && !row.unique_lots && !row.price_drops && !row.leads);
  const sequence = growthLoadSequence;
  ensureGrowthChartLibrary()
    .then(() => { if (sequence === growthLoadSequence) renderGrowthCharts(data); })
    .catch(error => {
      console.error(error);
    });
}

async function loadGrowth() {
  const sequence = ++growthLoadSequence;
  growthError.hidden = true;
  trafficEl('growthLoading').hidden = false;
  const include = growthIncludeGuland.checked ? 1 : 0;
  try {
    const url = '/admin/api/growth?period=' + growthPeriod + '&anchor=' + encodeURIComponent(growthAnchor.value) + '&include_guland=' + include;
    const data = await fetchJSON(url, { silent: true });
    if (sequence === growthLoadSequence) renderGrowth(data);
  } catch (error) {
    if (sequence === growthLoadSequence) {
      growthError.hidden = false;
    }
  } finally {
    if (sequence === growthLoadSequence) trafficEl('growthLoading').hidden = true;
  }
}

function initGrowth() {
  const lastWeek = new Date(growthVietnamToday() + 'T00:00:00Z');
  lastWeek.setUTCDate(lastWeek.getUTCDate() - 7);
  growthAnchor.value = lastWeek.toISOString().slice(0, 10);
  trafficEl('growthTrafficDays').addEventListener('click', event => {
    const button = event.target.closest('[data-traffic-day]');
    if (!button) return;
    growthAnchor.value = button.dataset.trafficDay;
    document.querySelector('[data-growth-period="day"]').click();
    trafficEl('growthPageEngagementTitle').focus();
  });
  for (const id of ['growthTrafficSearch', 'growthTrafficSort']) {
    trafficEl(id).addEventListener('input', () => {
      growthTrafficPageIndex = 0;
      renderTrafficPages();
    });
  }
  trafficEl('growthTrafficPrev').addEventListener('click', () => { growthTrafficPageIndex--; renderTrafficPages(); });
  trafficEl('growthTrafficNext').addEventListener('click', () => { growthTrafficPageIndex++; renderTrafficPages(); });
  trafficEl('growthTrafficCsv').addEventListener('click', exportTrafficCsv);
  document.querySelectorAll('[data-growth-period]').forEach(button => button.addEventListener('click', () => {
    growthPeriod = button.dataset.growthPeriod;
    document.querySelectorAll('[data-growth-period]').forEach(item => {
      item.classList.toggle('active', item === button);
      item.setAttribute('aria-pressed', String(item === button));
    });
    loadGrowth();
  }));
  growthAnchor.addEventListener('change', loadGrowth);
  growthIncludeGuland.addEventListener('change', loadGrowth);
  growthRetry.addEventListener('click', loadGrowth);
}

document.addEventListener('DOMContentLoaded', () => {
  initAdminTheme();
  initGrowth();
  document.querySelectorAll('.nav-item').forEach(btn => btn.addEventListener('click', () => switchPanel(btn.dataset.panel)));
  window.addEventListener('popstate', () => switchPanel(panelFromLocation(), { updateUrl: false }));
  document.querySelectorAll('.segment[data-quality-tab]').forEach(btn => btn.addEventListener('click', () => switchQualityTab(btn.dataset.qualityTab)));
  document.querySelectorAll('.segment[data-infra-filter]').forEach(btn => btn.addEventListener('click', () => switchInfraFilter(btn.dataset.infraFilter)));
  document.getElementById('leadStatusFilter').addEventListener('change', loadLeads);
  document.getElementById('leadSearch').addEventListener('input', () => {
    clearTimeout(leadTimer);
    leadTimer = setTimeout(loadLeads, 220);
  });
  document.getElementById('exportLeadsBtn').addEventListener('click', exportLeads);
  document.getElementById('addBlacklistBtn').addEventListener('click', addBlacklist);
  document.getElementById('refreshCrawlBtn')?.addEventListener('click', loadCrawlConfig);
  document.getElementById('saveCrawlProfilesBtn')?.addEventListener('click', saveCrawlProfiles);
  document.getElementById('addCrawlProfileBtn')?.addEventListener('click', addCrawlProfile);
  document.getElementById('toggleApifyTokensBtn')?.addEventListener('click', toggleApifyTokensPanel);
  document.getElementById('addApifyTokenBtn')?.addEventListener('click', addApifyToken);
  document.getElementById('runCrawlBtn')?.addEventListener('click', runSelectedCrawl);
  document.getElementById('runManualReprocessBtn')?.addEventListener('click', () => runCrawlMaintenance('reprocess'));
  document.getElementById('runValuationOnlyBtn')?.addEventListener('click', () => runCrawlMaintenance('valuation_only'));
  document.getElementById('crawlCityFilter')?.addEventListener('change', event => {
    readCrawlTableState();
    crawlCityFilter = event.target.value;
    renderCrawlProfiles();
    renderCrawlDuplicateRecommendations();
  });
  document.getElementById('crawlRunProfile')?.addEventListener('change', syncCrawlRunInputs);
  document.querySelectorAll('[data-crawl-mode]').forEach(btn => btn.addEventListener('click', () => setCrawlMode(btn.dataset.crawlMode)));
  document.getElementById('refreshTrainingBtn').addEventListener('click', loadTrainingItems);
  ['trnMos', 'trnSort', 'trnWard'].forEach(idv => {
    const el = document.getElementById(idv);
    if (el) el.addEventListener('change', () => {
      _trnWardsLoaded = true;
      loadTrainingItems();
    });
  });
  const citySel = document.getElementById('trnCity');
  if (citySel) citySel.addEventListener('change', () => {
    _trnPopulateWards(citySel.value);
    document.getElementById('trnWard').value = '';
    loadTrainingItems();
  });
  // Sidebar collapse
  const toggleSidebar = document.getElementById('toggleSidebar');
  if (toggleSidebar) {
    let collapsed = false;
    try { collapsed = localStorage.getItem('sidebarCollapsed') === '1'; } catch (e) {}
    if (collapsed) document.body.classList.add('sidebar-collapsed');
    toggleSidebar.addEventListener('click', () => {
      document.body.classList.toggle('sidebar-collapsed');
      const c = document.body.classList.contains('sidebar-collapsed');
      try { localStorage.setItem('sidebarCollapsed', c ? '1' : '0'); } catch (e) {}
    });
  }
  const applyTrnView = (view) => {
    const grid = document.getElementById('trainingGrid');
    if (grid) grid.classList.toggle('view-list', view === 'list');
    document.getElementById('trnViewGrid')?.classList.toggle('active', view !== 'list');
    document.getElementById('trnViewList')?.classList.toggle('active', view === 'list');
    try { localStorage.setItem('trnView', view); } catch (e) {}
    if (grid) requestAnimationFrame(() => _trnSyncDescriptionToggles(grid));
  };
  document.getElementById('trnViewGrid')?.addEventListener('click', () => applyTrnView('grid'));
  document.getElementById('trnViewList')?.addEventListener('click', () => applyTrnView('list'));
  let savedView = 'grid';
  try { savedView = localStorage.getItem('trnView') || 'grid'; } catch (e) {}
  applyTrnView(savedView);
  document.addEventListener('keydown', (e) => {
    const g = document.getElementById('trnGallery');
    if (!g || !g.classList.contains('open')) return;
    if (e.key === 'Escape') closeTrnGallery();
    else if (e.key === 'ArrowLeft') trnGalleryNav(-1);
    else if (e.key === 'ArrowRight') trnGalleryNav(1);
  });
  document.getElementById('refreshInfraBtn').addEventListener('click', loadInfraItems);
  document.getElementById('refreshRadarAskMetricsBtn')?.addEventListener('click', () => {
    void loadRadarAskMetrics();
    void loadRadarAskSettings();
  });
  document.getElementById('saveRadarAskSettingsBtn')?.addEventListener('click', saveRadarAskSettings);
  document.getElementById('saveInfraBtn').addEventListener('click', saveInfra);
  document.getElementById('resetInfraBtn').addEventListener('click', resetInfraForm);
  document.getElementById('adminThemeToggle').addEventListener('click', toggleAdminTheme);
  const refreshUsersBtn = document.getElementById('refreshUsersBtn');
  if (refreshUsersBtn) refreshUsersBtn.addEventListener('click', loadUsers);
  const userTierFilter = document.getElementById('userTierFilter');
  if (userTierFilter) userTierFilter.addEventListener('change', loadUsers);
  const userSearch = document.getElementById('userSearch');
  if (userSearch) userSearch.addEventListener('input', () => {
    clearTimeout(userTimer);
    userTimer = setTimeout(loadUsers, 220);
  });
  switchPanel(panelFromLocation(), { updateUrl: false });
});
