// All-listings table/grid filtering, sorting, pagination, and lazy loading.
let tableSort = { col: 'date', dir: 'desc' };
let completeListingsOnly = false;
let listingsToggleHandlersBound = false;
let loadedListingsQueryKey = '';
let listingsScrollPosition = null;
let listingsRunSeq = 0;
let listingsInFlightKey = '';
let listingsLoadPromise = null;
let renderedListingIds = new Set();
let listingsCacheIdentity = '';
let listingsFailedPage = null;
// Keep one page size for the session so resizing cannot skip or repeat offsets.
const LISTINGS_PAGE_SIZE = window.matchMedia('(max-width: 760px)').matches ? 12 : 50;
window.RadarListingsState = window.RadarListingsState || {};
window.RadarListingsState.isCompleteOnly = () => completeListingsOnly;
window.RadarListingsState.clearCompleteOnly = () => {
  completeListingsOnly = false;
  try { localStorage.removeItem('completeListingsOnly'); } catch (e) {}
  syncCompleteListingsToggle();
};

function listingQueryParams() {
  const params = new URLSearchParams(currentFilters);
  [['tfAreaMin', 'area_min'], ['tfAreaMax', 'area_max'],
    ['tfPriceMin', 'price_min'], ['tfPriceMax', 'price_max']].forEach(([id, key]) => {
    const value = document.getElementById(id)?.value;
    if (value) params.set(key, value);
  });
  if (completeListingsOnly) params.set('complete', '1');
  else params.delete('complete');
  params.set('sort_by', tableSort.col);
  params.set('sort_dir', tableSort.dir);
  params.set('limit', LISTINGS_PAGE_SIZE);
  params.delete('page');
  return params;
}

function listingQueryKey(params) {
  return `${window.USER_TIER || 'guest'}|${window.CURRENT_USER?.id || ''}|${window.RadarFilterRuntime.canonicalize(params)}`;
}

function rememberListingsScroll() {
  listingsScrollPosition = {
    page: window.scrollY,
    panel: document.getElementById('tab-all')?.scrollTop || 0,
    table: document.querySelector('#tab-all .table-scroll')?.scrollTop || 0,
  };
}

function restoreListingsScroll() {
  if (!listingsScrollPosition) return;
  requestAnimationFrame(() => {
    if (activeTabId() !== 'all') return;
    window.scrollTo({ top: listingsScrollPosition.page, behavior: 'instant' });
    const panel = document.getElementById('tab-all');
    const table = document.querySelector('#tab-all .table-scroll');
    if (panel) panel.scrollTop = listingsScrollPosition.panel;
    if (table) table.scrollTop = listingsScrollPosition.table;
  });
}

function syncListingSortControls() {
  const select = document.getElementById('listingSortSelect');
  if (select) {
    const value = `${tableSort.col}:${tableSort.dir}`;
    select.value = value;
    if (select.value !== value) select.value = '';
  }
  document.querySelectorAll('.th-sort').forEach(th => {
    const active = th.dataset.col === tableSort.col;
    th.classList.toggle('sort-asc', active && tableSort.dir === 'asc');
    th.classList.toggle('sort-desc', active && tableSort.dir === 'desc');
    th.setAttribute('aria-sort', active ? (tableSort.dir === 'asc' ? 'ascending' : 'descending') : 'none');
    const icon = th.querySelector('.sort-icon');
    if (icon) icon.textContent = active ? (tableSort.dir === 'asc' ? '↑' : '↓') : '↕';
  });
}

function setListingSort(value) {
  const [col, dir] = String(value || '').split(':');
  if (!['date', 'price', 'price_m2', 'area', 'fair', 'ward', 'prop_type'].includes(col)
      || !['asc', 'desc'].includes(dir)) return Promise.resolve(false);
  if (tableSort.col === col && tableSort.dir === dir) return Promise.resolve(false);
  tableSort = { col, dir };
  syncListingSortControls();
  return loadListings(1);
}

function sortTable(th) {
  const col = th.dataset.col;
  if (tableSort.col === col) {
    tableSort.dir = tableSort.dir === 'asc' ? 'desc' : 'asc';
  } else {
    tableSort.col = col;
    tableSort.dir = 'asc';
  }
  syncListingSortControls();
  loadListings(1);
}

function applyTableFilters() { loadListings(1); }
function resetTableFilters() {
  ['tfAreaMin', 'tfAreaMax', 'tfPriceMin', 'tfPriceMax'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.value = '';
  });
  loadListings(1);
}

function renderListingSkeletonRows(tbody) {
  if (!tbody) return;
  tbody.innerHTML = Array.from({ length: 6 }).map(() => `
    <tr class="listing-skeleton-row" aria-hidden="true">
      <td><span class="skeleton-line short"></span></td>
      <td><span class="skeleton-line"></span></td>
      <td><span class="skeleton-line skeleton-thumb"></span></td>
      <td><span class="skeleton-line short"></span></td>
      <td><span class="skeleton-line"></span></td>
      <td><span class="skeleton-line"></span></td>
      <td><span class="skeleton-line short"></span></td>
      <td><span class="skeleton-line"></span></td>
    </tr>
  `).join('');
}

function renderListingSkeletonCards(grid) {
  if (!grid) return;
  grid.innerHTML = Array.from({ length: 6 }).map(() => `
    <div class="scard" style="min-height:420px; opacity:.65; pointer-events:none;" aria-hidden="true">
      <div class="sc-img-wrap" style="background:var(--border);"></div>
      <div class="sc-body">
        <div style="height:22px; width:85%; background:var(--border); border-radius:6px; margin-bottom:16px;"></div>
        <div class="price-container" style="min-height:96px;"></div>
        <div style="height:14px; width:70%; background:var(--border); border-radius:6px; margin-top:18px;"></div>
        <div style="height:14px; width:55%; background:var(--border); border-radius:6px; margin-top:12px;"></div>
      </div>
    </div>
  `).join('');
}

function listingFairPrice(x) {
  const fairPpm2 = Number(x.fair_ppm2_display || x.fair_ppm2);
  const area = Number(x.area_m2);
  if (!Number.isFinite(fairPpm2) || !Number.isFinite(area) || area <= 0) return '-';
  return (fairPpm2 * area / 1000).toFixed(2);
}

function listingImage(x) {
  return x.primary_img || (x.imgs && x.imgs.length ? x.imgs[0] : PLACEHOLDER_IMG);
}

function listingDataAttrs(x, fair, imgSrc) {
  const priceNum = Number(x.price_ty);
  const fairNum = Number(fair);
  const profit = Number.isFinite(priceNum) && Number.isFinite(fairNum) ? (fairNum - priceNum).toFixed(2) : '';
  return [
    ['id', x.id],
    ['title', x.title || ''],
    ['primary', imgSrc || ''],
    ['price', x.price_ty || ''],
    ['ppm2', x.price_per_m2 || ''],
    ['fair', fair !== '-' ? fair : ''],
    ['fppm2', x.fair_ppm2 || ''],
    ['fair-ppm2-old', x.fair_ppm2_old || ''],
    ['fair-ppm2-new', x.fair_ppm2_new || ''],
    ['mos-pct-old', x.mos_pct_old || ''],
    ['mos-pct-new', x.mos_pct_new || ''],
    ['mos-pct-display', x.mos_pct_display || ''],
    ['area', x.area_m2 || ''],
    ['ward', x.ward || ''],
    ['road', x.road_type || x.road_tier || ''],
    ['time', _timeAgoText(x.days_ago)],
    ['profit', profit],
    ['mos', x.mos_pct_display || x.mos_pct || ''],
    ['source', sourceNames[x.source] || x.source || ''],
    ['drop', x.drop_pct || ''],
    ['score', x.signal_score || ''],
    ['url', x.url || ''],
    ['ptype', x.prop_type || ''],
  ].map(([key, value]) => `data-${key}="${escHtml(value)}"`).join(' ');
}

function listingTableRow(x) {
  const fair = listingFairPrice(x);
  const imgSrc = listingImage(x);
  const dataAttr = listingDataAttrs(x, fair, x.imgs?.[0] || imgSrc);
  const priceLabel = x.price_label || (x.price_ty ? `${x.price_ty} tỷ` : '-');
  return `
    <tr class="clickable-row" onclick="openListingModal(this)" ${dataAttr}>
      <td><span style="font-size:0.75rem; font-weight:700; color:var(--text-muted);">${escHtml(x.prop_type || '-')}</span></td>
      <td><span style="padding:4px 8px; border-radius:6px; font-weight:600; font-size:0.8rem;">${escHtml(x.ward || '-')}</span></td>
      <td><img src="${escHtml(imgSrc)}" data-original-image="${escHtml(x.imgs?.[0] !== imgSrc ? x.imgs?.[0] || '' : '')}" class="td-img" loading="lazy" decoding="async" onerror="RadarSignalCard.useFallbackImage(this)"></td>
      <td style="font-weight:700;">${x.area_m2 ? `${escHtml(x.area_m2)} m²` : '-'}</td>
      <td>
        <div style="color:var(--accent); font-weight:800; font-size:1rem;">${escHtml(priceLabel)}</div>
        <div style="font-size:0.75rem; color:var(--text-muted); margin-top:2px;">${x.price_per_m2 ? `${escHtml(x.price_per_m2)} tr/m²` : '-'}</div>
      </td>
      <td>
        <div style="color:var(--primary); font-weight:800;">${fair !== '-' ? `${fair} tỷ` : '-'}</div>
        <div style="font-size:0.75rem; color:var(--primary); opacity:0.8; margin-top:2px;">${x.fair_ppm2_display || x.fair_ppm2 ? `${escHtml(x.fair_ppm2_display || x.fair_ppm2)} tr/m²` : '-'}</div>
      </td>
      <td style="white-space:nowrap; font-size:0.8rem; color:var(--text-muted);">
        <div>${escHtml(x.posted_at || '-')}</div>
        <div style="font-size:0.72rem; opacity:0.7;">${escHtml(_timeAgoText(x.days_ago))}</div>
      </td>
      <td style="max-width: 300px;">
        <div class="td-title" title="${escHtml(x.title || '')}">${escHtml(x.title || '-')}</div>
        <div class="td-desc" title="${escHtml(x.description || '')}">${renderTextWithContactCta(x.description || '', x.id, 'redacted_description_table')}</div>
      </td>
    </tr>
  `;
}

function listingCard(x) {
  return renderSignalDealCard(x, {
    cardContext: 'all',
    contactContext: 'card_all',
    openHandler: 'openListingModal'
  });
}

function renderListingRows(items, options = {}) {
  const tbody = document.getElementById('listingsTableBody');
  if (!tbody) return;
  if (!options.append) tbody.innerHTML = '';
  tbody.insertAdjacentHTML('beforeend', (items || []).map(listingTableRow).join(''));
}

function renderListingCards(items, options = {}) {
  const grid = document.getElementById('listingsGrid');
  if (!grid) return;
  if (!options.append) grid.innerHTML = '';
  grid.insertAdjacentHTML('beforeend', (items || []).map(listingCard).join(''));
  if (window.RadarFavorites) window.RadarFavorites.load();
}

function renderLoadedListings() {
  if (!loadedListings.length && loadedListingsQueryKey) {
    renderListingsStatus('empty');
    return;
  }
  if (listingsView === 'grid') {
    renderListingCards(loadedListings, { append: false });
  } else {
    renderListingRows(loadedListings, { append: false });
  }
}

function renderListingsStatus(state) {
  const html = window.RadarFilterRuntime.feedStatusHtml(state, 'listings', new URLSearchParams(currentFilters).has('q'));
  const grid = document.getElementById('listingsGrid');
  const tbody = document.getElementById('listingsTableBody');
  if (grid) grid.innerHTML = html;
  if (tbody) tbody.innerHTML = `<tr><td colspan="8">${html}</td></tr>`;
}

function retryListings() {
  if (listingsLoading || !listingsFailedPage) return Promise.resolve(false);
  return loadListings(listingsFailedPage, {retry:true});
}

function setListingsSentinelText(text) {
  ['listingsSentinel', 'listingsGridSentinel'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.textContent = text || '';
  });
}

function setListingsView(view, options = {}) {
  listingsView = view === 'grid' ? 'grid' : 'table';
  const isGrid = listingsView === 'grid';
  document.getElementById('listingsTableView')?.toggleAttribute('hidden', isGrid);
  document.getElementById('listingsGridView')?.toggleAttribute('hidden', !isGrid);
  document.getElementById('tab-all')?.classList.toggle('listings-grid-mode', isGrid);
  document.getElementById('listingsViewTable')?.classList.toggle('active', !isGrid);
  document.getElementById('listingsViewGrid')?.classList.toggle('active', isGrid);
  document.getElementById('listingsViewTable')?.setAttribute('aria-pressed', String(!isGrid));
  document.getElementById('listingsViewGrid')?.setAttribute('aria-pressed', String(isGrid));
  try { localStorage.setItem('listingsViewV2', listingsView); } catch (e) {}
  if (options.render !== false) {
    renderLoadedListings();
    if (activeTabId() === 'all' && loadedListings.length === 0 && !listingsLoading) {
      loadListings(1);
    }
  }
}

function syncCompleteListingsToggle() {
  const btn = document.getElementById('completeListingsOnly');
  if (!btn) return;
  btn.classList.toggle('active', completeListingsOnly);
  btn.setAttribute('aria-pressed', String(completeListingsOnly));
}

function setupListingsViewToggle() {
  syncListingSortControls();
  let savedView = 'grid';
  try { savedView = localStorage.getItem('listingsViewV2') || 'grid'; } catch (e) {}
  setListingsView(savedView, { render: false });
  try {
    const urlComplete = new URLSearchParams(window.location.search).get('complete');
    completeListingsOnly = ['1', 'true', 'yes', 'on'].includes(String(urlComplete || '').toLowerCase())
      || localStorage.getItem('completeListingsOnly') === '1';
  } catch (e) {}
  syncCompleteListingsToggle();
  if (typeof renderActiveFilters === 'function') renderActiveFilters();
  if (listingsToggleHandlersBound) return;
  listingsToggleHandlersBound = true;
  document.querySelectorAll('.listings-view-btn').forEach(btn => {
    btn.addEventListener('click', () => setListingsView(btn.dataset.view || 'table'));
  });
  document.getElementById('completeListingsOnly')?.addEventListener('click', () => {
    completeListingsOnly = !completeListingsOnly;
    try { localStorage.setItem('completeListingsOnly', completeListingsOnly ? '1' : '0'); } catch (e) {}
    syncCompleteListingsToggle();
    if (typeof renderActiveFilters === 'function') renderActiveFilters();
    loadListings(1);
  });
}

function loadListings(page, options = {}) {
  const params = listingQueryParams();
  const queryKey = listingQueryKey(params);
  const identity = `${window.USER_TIER || 'guest'}|${window.CURRENT_USER?.id || ''}`;
  if (listingsCacheIdentity && identity !== listingsCacheIdentity) {
    for (const key of responseCache.keys()) {
      if (key.startsWith('listings|')) responseCache.delete(key);
    }
  }
  listingsCacheIdentity = identity;
  if (options.reuse && !listingsLoading && loadedListingsQueryKey === queryKey) {
    restoreListingsScroll();
    return Promise.resolve(true);
  }
  const requestKey = `${queryKey}|page=${page}`;
  if (listingsLoading && listingsInFlightKey === requestKey) return listingsLoadPromise;
  if (page > 1 && listingsLoading) return Promise.resolve(false);
  if (page > 1 && loadedListingsQueryKey !== queryKey) return loadListings(1);
  if (page > 1 && listingsFailedPage === page && !options.retry) return Promise.resolve(false);
  if (requestControllers.listings) requestControllers.listings.abort();
  const runId = ++listingsRunSeq;
  listingsInFlightKey = requestKey;
  listingsLoading = true;
  listingsFailedPage = null;
  const tbody = document.getElementById('listingsTableBody');
  const grid = document.getElementById('listingsGrid');
  if (page === 1) {
    listingsScrollPosition = null;
    loadedListingsQueryKey = '';
    renderedListingIds = new Set();
    listingsHasMore = false;
    loadedListings = [];
    if (listingsView === 'grid') {
      renderListingSkeletonCards(grid);
    } else {
      renderListingSkeletonRows(tbody);
    }
  }
  if (tbody) tbody.classList.add('loading');
  if (grid) grid.classList.add('is-refreshing');
  setListingsSentinelText('Đang tải...');
  const isCurrent = () => runId === listingsRunSeq && listingQueryKey(listingQueryParams()) === queryKey;
  listingsLoadPromise = (async () => {
    try {
      params.set('page', page);
      const data = await fetchJSONCached('listings', `/api/listings?${window.RadarFilterRuntime.canonicalize(params)}`, !options.retry);
      if (!isCurrent()) return false;
      currentPageNo = page;
      listingsHasMore = (typeof data.has_more === 'boolean') ? data.has_more : ((data.listings || []).length >= LISTINGS_PAGE_SIZE);
      setListingsSentinelText(listingsHasMore ? '' : `Đã hiển thị tất cả ${data.total} tin`);
      const items = (data.listings || []).filter((item) => {
        if (renderedListingIds.has(item.id)) return false;
        renderedListingIds.add(item.id);
        return true;
      });
      loadedListings = page === 1 ? items.slice() : loadedListings.concat(items);
      loadedListingsQueryKey = queryKey;
      if (page === 1 && !items.length) {
        setListingsSentinelText('');
        renderListingsStatus('empty');
        return true;
      }
      if (listingsView === 'grid') {
        renderListingCards(items, { append: page !== 1 });
      } else {
        renderListingRows(items, { append: page !== 1 });
      }
      return true;
    } catch (e) {
      if (!isCurrent() || e.name === 'AbortError') return false;
      console.error(e);
      listingsFailedPage = page;
      if (page === 1) {
        renderListingsStatus('error');
      }
      setListingsSentinelText('');
      if (page > 1) {
        ['listingsSentinel','listingsGridSentinel'].forEach(id => {
          const sentinel = document.getElementById(id);
          if (sentinel) sentinel.innerHTML = window.RadarFilterRuntime.feedStatusHtml('more-error', 'listings');
        });
      }
      return false;
    } finally {
      if (runId === listingsRunSeq) {
        if (tbody) tbody.classList.remove('loading');
        if (grid) grid.classList.remove('is-refreshing');
        listingsLoading = false;
        listingsInFlightKey = '';
      }
    }
  })();
  return listingsLoadPromise;
}

function setupListingsObserver() {
  const tableSentinel = document.getElementById('listingsSentinel');
  const scrollEl = document.querySelector('.table-scroll');
  if (tableSentinel && scrollEl) {
    new IntersectionObserver(entries => {
      if (entries[0].isIntersecting && activeTabId() === 'all' && listingsView === 'table' && listingsHasMore && !listingsLoading) {
        loadListings(currentPageNo + 1);
      }
    }, { root: scrollEl, rootMargin: '100px' }).observe(tableSentinel);
  }

  const gridSentinel = document.getElementById('listingsGridSentinel');
  const gridRoot = window.matchMedia('(max-width: 1024px)').matches
    ? null
    : document.getElementById('tab-all');
  if (!gridSentinel) return;
  new IntersectionObserver(entries => {
    if (entries[0].isIntersecting && activeTabId() === 'all' && listingsView === 'grid' && listingsHasMore && !listingsLoading) {
      loadListings(currentPageNo + 1);
    }
  }, { root: gridRoot, rootMargin: '400px' }).observe(gridSentinel);
}
