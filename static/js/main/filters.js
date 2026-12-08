// Sidebar filters, city/ward controls, sorting, and dashboard metadata refresh.
let filterApplyRunSeq = 0;
function syncListingProvince(value) {
  const select = document.getElementById('listingProvince');
  if (!select) return;
  if (value !== undefined) select.value = value;
  if (!select.value) select.value = 'binh-duong';
  const available = select.value === 'binh-duong';
  document.body.dataset.listingProvince = select.value;
  const districts = document.getElementById('listingProvinceDistricts');
  const notice = document.getElementById('listingProvinceNotice');
  if (districts) districts.hidden = !available;
  if (notice) notice.hidden = available;
}

function selectListingProvince(value) {
  syncListingProvince(value);
  const url = new URL(window.location.href);
  url.searchParams.set('province', value);
  if (value !== 'binh-duong') {
    ['city', 'ward', 'ward[]', 'ward_mode'].forEach(key => url.searchParams.delete(key));
  }
  window.history.replaceState(window.history.state, '', url);
  applyFilters();
}

function selectCity(btn) {
  document.querySelectorAll('.city-pill').forEach(p => {
    const active = p === btn;
    p.classList.toggle('active', active);
    p.setAttribute('aria-pressed', active ? 'true' : 'false');
  });
  document.getElementById('cityInput').value = btn.dataset.city;
  if (window.RadarAreaScope && typeof window.RadarAreaScope.setActiveScopeCity === 'function') {
    window.RadarAreaScope.setActiveScopeCity(btn.dataset.city, globalWardsByCity);
  }
  updateWardFilters(globalWardsByCity, [], { preserveScroll: false, preserveSearch: false });
}

function filterWards(query) {
  const q = query.toLowerCase().trim();
  document.querySelectorAll('#wardFilters .filter-option').forEach(label => {
    const text = label.textContent.toLowerCase();
    label.style.display = text.includes(q) ? '' : 'none';
  });
}

function updateWardSelectionSummary() {
  if (window.RadarAreaScope && typeof window.RadarAreaScope.renderCitySelectionBadges === 'function') {
    window.RadarAreaScope.renderCitySelectionBadges(document);
    return;
  }
  const boxes = Array.from(document.querySelectorAll('#wardFilters input[name="ward"]'));
  const countEl = document.getElementById('wardSelectedCount');
  const selectedCount = boxes.filter(b => b.checked).length;
  if (countEl) countEl.textContent = `${selectedCount}/${boxes.length} phường`;
}

function getKeywordSearchValue() {
  const input = document.querySelector('.keyword-search-input');
  return input ? input.value.trim().replace(/\s+/g, ' ').slice(0, 80) : '';
}

function syncCoreFilterVisuals() {
  const mosSlider = document.getElementById('mosSlider');
  const mosValue = document.getElementById('mosValue');
  const mosShell = document.querySelector('.command-mos');
  if (mosSlider) {
    const min = Number(mosSlider.min || 0);
    const max = Number(mosSlider.max || 70);
    const value = Number(mosSlider.value || 0);
    const pct = max > min ? Math.max(0, Math.min(100, ((value - min) / (max - min)) * 100)) : 0;
    mosSlider.style.setProperty('--mos-progress', `${pct}%`);
    if (mosShell) mosShell.dataset.mosLevel = value >= 25 ? 'strong' : value >= 10 ? 'active' : 'open';
    if (mosValue) mosValue.textContent = String(value);
  }

  const onlyDrops = document.querySelector('input[name="only_drops"]');
  const dropShell = onlyDrops ? onlyDrops.closest('.command-drop-toggle') : null;
  if (dropShell) dropShell.classList.toggle('is-active', Boolean(onlyDrops.checked));
}

function syncKeywordSearchInputs(value, source = null) {
  const normalized = String(value || '').slice(0, 80);
  document.querySelectorAll('.keyword-search-input').forEach(input => {
    if (input !== source && input.value !== normalized) input.value = normalized;
    const root = input.closest('.keyword-search');
    if (root) root.classList.toggle('has-value', normalized.length > 0);
  });
}

function onKeywordSearchInput(input) {
  syncKeywordSearchInputs(input.value, input);
  scheduleApplyFilters();
}

function clearKeywordSearch() {
  syncKeywordSearchInputs('');
  scheduleApplyFilters();
  const activeInput = document.querySelector(`#tab-${activeTabId()} .keyword-search-input`) || document.querySelector('.keyword-search-input');
  if (activeInput) activeInput.focus();
}

function setAllWards(checked) {
  document.querySelectorAll('#wardFilters input[name="ward"]').forEach(box => {
    box.checked = checked;
  });
  if (window.RadarAreaScope && typeof window.RadarAreaScope.commitVisibleCitySelection === 'function') {
    window.RadarAreaScope.commitVisibleCitySelection(document, globalWardsByCity);
    window.RadarAreaScope.renderCitySelectionBadges(document);
    if (typeof window.persistCurrentAreaScope === 'function') {
      window.persistCurrentAreaScope({ updateUrl: true });
    }
  } else {
    updateWardSelectionSummary();
  }
  scheduleApplyFilters();
}

function getFilterQuery() {
  const form = document.getElementById('filterForm');
  const fd = new FormData(form);
  const params = new URLSearchParams();
  for (let [k, v] of fd.entries()) {
    params.append(k, v);
  }
  params.delete('city');
  params.delete('ward');
  params.delete('ward[]');
  params.delete('ward_mode');
  if (window.RadarAreaScope && typeof window.RadarAreaScope.applyScopeToParams === 'function') {
    window.RadarAreaScope.applyScopeToParams(
      params,
      window.RadarAreaScope.getCurrentScope(),
      globalWardsByCity
    );
  }
  const province = document.getElementById('listingProvince');
  if (province) {
    params.set('province', province.value);
    if (province.value !== 'binh-duong') {
      ['city', 'ward', 'ward[]'].forEach(key => params.delete(key));
      params.set('ward_mode', 'none');
    }
  }
  const hideGulandReposts = document.getElementById('hideGulandReposts');
  if (hideGulandReposts) {
    params.set(
      'hide_guland_reposts',
      hideGulandReposts.checked ? '1' : '0'
    );
  }
  selectedRangeTokens('price').forEach(token => params.append('price_range', token));
  selectedRangeTokens('area').forEach(token => params.append('area_range', token));
  // Command-bar controls live outside #filterForm, so append them explicitly.
  const mosSlider = document.getElementById('mosSlider');
  if (mosSlider) {
    params.set('mos_min', mosSlider.value || '0');
  }
  const onlyDrops = document.querySelector('input[name="only_drops"]');
  if (onlyDrops && onlyDrops.checked) {
    params.set('only_drops', '1');
  }
  const keyword = getKeywordSearchValue();
  if (keyword) {
    params.set('q', keyword);
  }
  params.append('trend_period', trendPeriod);
  return window.RadarFilterRuntime.canonicalize(params);
}

function rangeToken(btn) {
  const min = btn?.dataset.min ?? '';
  const max = btn?.dataset.max ?? '';
  return `${min}:${max}`;
}

function selectedRangeTokens(kind) {
  return Array.from(document.querySelectorAll(`.range-chip.active[data-range-kind="${kind}"]`))
    .map(rangeToken)
    .filter(token => token !== ':');
}

function applyRangeParamsFromUrl(kind, tokens) {
  const selectedTokens = new Set((tokens || []).map(String).filter(Boolean));
  document.querySelectorAll(`.range-chip[data-range-kind="${kind}"]`).forEach(btn => {
    const selected = selectedTokens.has(rangeToken(btn));
    btn.classList.toggle('active', selected);
    btn.setAttribute('aria-pressed', selected ? 'true' : 'false');
  });
  if (selectedTokens.size) {
    setRangeInputs(kind, '', '');
  }
}

function setRangeInputs(kind, min = '', max = '') {
  const prefix = kind === 'price' ? 'price' : 'area';
  const minEl = document.getElementById(`${prefix}Min`);
  const maxEl = document.getElementById(`${prefix}Max`);
  if (minEl) minEl.value = min === null || min === undefined ? '' : String(min);
  if (maxEl) maxEl.value = max === null || max === undefined ? '' : String(max);
}

function clearRangeFilters(kind) {
  document.querySelectorAll(`.range-chip[data-range-kind="${kind}"]`).forEach(btn => {
    btn.classList.remove('active');
    btn.setAttribute('aria-pressed', 'false');
  });
  setRangeInputs(kind, '', '');
  scheduleApplyFilters();
}

function onManualRangeInput(kind) {
  document.querySelectorAll(`.range-chip[data-range-kind="${kind}"]`).forEach(btn => {
    btn.classList.remove('active');
    btn.setAttribute('aria-pressed', 'false');
  });
  scheduleApplyFilters();
}

function toggleRangePreset(btn, kind) {
  if (!btn) return;
  btn.classList.toggle('active');
  btn.setAttribute('aria-pressed', btn.classList.contains('active') ? 'true' : 'false');
  setRangeInputs(kind, '', '');
  scheduleApplyFilters();
}

function activateSuperSignal() {
  const mosSlider = document.getElementById('mosSlider');
  const mosValue = document.getElementById('mosValue');
  const onlyDrops = document.querySelector('input[name="only_drops"]');
  if (mosSlider) mosSlider.value = 25;
  if (mosValue) mosValue.textContent = '25';
  if (onlyDrops && !onlyDrops.checked) {
    onlyDrops.checked = true;
    onlyDrops.dispatchEvent(new Event('change', { bubbles: true }));
  }
  syncCoreFilterVisuals();
  scheduleApplyFilters();
}

document.addEventListener('input', (e) => {
  if (e.target && e.target.id === 'mosSlider') syncCoreFilterVisuals();
});

document.addEventListener('change', (e) => {
  if (e.target && (e.target.id === 'mosSlider' || e.target.name === 'only_drops')) syncCoreFilterVisuals();
});

function syncSignalSortSelect() {
  const select = document.getElementById('signalSortSelect');
  if (select && select.value !== signalSort) {
    select.value = signalSort;
  }
}

function setSignalSort(sortKey) {
  signalSort = sortKey || 'newest';
  syncSignalSortSelect();
  loadSignals(1, { reset: true });
}

function updateTrendPeriod(p, btn) {
  trendPeriod = p;
  document.querySelectorAll('.p-pill').forEach((button) => {
    button.classList.remove('active');
    button.setAttribute('aria-pressed', 'false');
  });
  btn.classList.add('active');
  btn.setAttribute('aria-pressed', 'true');

  currentFilters = getFilterQuery();
  ensureDashboardScript('market').then(() => loadTrendData(false)).catch((err) => console.error(err));
}

function deferCountsRefresh(useCache = false, shouldRun = () => true) {
  const snapshot = currentFilters;
  const run = () => {
    if (currentFilters === snapshot && shouldRun()) refreshCounts(useCache);
  };
  if (typeof window.requestIdleCallback === 'function') {
    window.requestIdleCallback(run, { timeout: 1200 });
  } else {
    setTimeout(run, 100);
  }
}

function activeFilterParts(query = currentFilters, feed = 'signals') {
  const params = new URLSearchParams(query);
  const scopeApi = window.RadarAreaScope;
  const scope = scopeApi?.getCurrentScope?.();
  const parts = (scopeApi?.scopeStatusParts?.(scope, params) || []).map(part => ({
    ...part, removable: part.kind !== 'location' || scope?.mode !== 'city_all',
  }));
  if (params.get('province') && params.get('province') !== 'binh-duong') {
    const select = document.getElementById('listingProvince');
    const label = select?.selectedOptions?.[0]?.textContent || params.get('province');
    return [{kind:'location',label,removable:false}, ...parts.filter(p=>p.kind !== 'location'),
      ...activeFeedFilterParts(params, feed)];
  }
  return parts.concat(activeFeedFilterParts(params, feed));
}

function activeFeedFilterParts(params, feed) {
  const parts = [];
  const dateLabels = {'1w':'1 tuần','1m':'1 tháng','3m':'3 tháng','6m':'6 tháng','1y':'1 năm',all:'Toàn bộ'};
  if (params.get('date_range') && params.get('date_range') !== 'all') {
    const lastDate = Array.from(document.querySelectorAll('input[name="date_range"]')).at(-1);
    parts.push({kind:'date',label:dateLabels[params.get('date_range')] || params.get('date_range'), removable:params.get('date_range') !== lastDate?.value});
  }
  if (params.get('q')) parts.push({kind:'keyword',label:`Từ khóa: ${params.get('q')}`});
  const mos = document.getElementById('mosSlider');
  if (feed === 'signals' && Number(params.get('mos_min')) > 0 && mos && !mos.disabled) {
    parts.push({kind:'mos',label:`Rẻ hơn ≥ ${params.get('mos_min')}%`});
  }
  if (feed === 'signals' && params.get('only_drops') === '1') parts.push({kind:'drops',label:'Có giảm giá'});
  if (feed === 'all' && window.RadarListingsState?.isCompleteOnly?.()) parts.push({kind:'complete',label:'Tin đủ thông tin'});
  const sources = params.getAll('source');
  if (sources.length === 1) parts.push({kind:'source',label:sources[0] === 'facebook' ? 'Facebook' : 'Guland'});
  return parts;
}

function renderActiveFilters(query = currentFilters) {
  document.querySelectorAll('[data-active-filters]').forEach(root => {
    const parts = activeFilterParts(query, root.getAttribute('data-active-filters'));
    root.innerHTML = parts.map(part => part.removable === false
      ? `<span class="active-filter-context">${escHtml(part.label)}</span>`
      : `<button type="button" class="active-filter-chip" onclick="clearActiveFilter('${part.kind}')" aria-label="Bỏ lọc ${escHtml(part.label)}">${escHtml(part.label)} <span aria-hidden="true">×</span></button>`
    ).join('') + '<button type="button" class="active-filter-edit" onclick="window.openAreaScopeFilterSheet()">Chỉnh bộ lọc</button>'
      + (parts.some(part => part.removable !== false) ? '<button type="button" class="active-filter-reset" onclick="clearActiveFilter(\'all\')">Xóa bộ lọc</button>' : '');
  });
}

function clearActiveFilter(kind) {
  clearTimeout(filterDebounceTimer);
  const all = kind === 'all';
  if (all || kind === 'price' || kind === 'area') {
    (all ? ['price','area'] : [kind]).forEach(range => {
      applyRangeParamsFromUrl(range, []);
      setRangeInputs(range, '', '');
    });
  }
  if (all || kind === 'type' || kind === 'source') {
    (all ? ['prop_type','source'] : [kind === 'type' ? 'prop_type' : 'source']).forEach(name => {
      document.querySelectorAll(`input[name="${name}"]`).forEach(input => { input.checked = true; });
    });
  }
  if (all || kind === 'keyword') syncKeywordSearchInputs('');
  if (all || kind === 'date') {
    const dates = Array.from(document.querySelectorAll('input[name="date_range"]'));
    dates.forEach((input, index) => { input.checked = index === dates.length - 1; });
  }
  if (all || kind === 'mos') {
    const mos = document.getElementById('mosSlider');
    if (mos && !mos.disabled) mos.value = mos.min || '0';
  }
  if (all || kind === 'drops') {
    const drops = document.querySelector('input[name="only_drops"]');
    if (drops && !drops.disabled) drops.checked = false;
  }
  if ((all || kind === 'complete') && window.RadarListingsState?.clearCompleteOnly) window.RadarListingsState.clearCompleteOnly();
  if (all || kind === 'location') {
    const api = window.RadarAreaScope;
    const scope = api?.getCurrentScope?.();
    const city = scope?.activeCity;
    if (city) api.applyDashboardScope({version:2,activeCity:city,mode:'city_all',selections:{[city]:globalWardsByCity[city] || []}}, {apply:false,updateUrl:false});
  }
  syncCoreFilterVisuals();
  applyFilters();
}

function applyFilters() {
  const applyRunId = ++filterApplyRunSeq;
  currentFilters = getFilterQuery();
  if (window.RadarAreaScope && window.RADAR_AREA_SCOPE_SKIP_PERSIST_ONCE) {
    window.RADAR_AREA_SCOPE_SKIP_PERSIST_ONCE = false;
    if (typeof window.RadarAreaScope.refreshCurrentScopeUi === 'function') {
      window.RadarAreaScope.refreshCurrentScopeUi();
    }
  } else if (window.RadarAreaScope && typeof window.persistCurrentAreaScope === 'function') {
    window.persistCurrentAreaScope({ updateUrl: false });
  } else if (window.RadarAreaScope && typeof window.RadarAreaScope.refreshCurrentScopeUi === 'function') {
    window.RadarAreaScope.refreshCurrentScopeUi();
  }
  syncListingProvince();
  renderActiveFilters();
  const filterSnapshot = currentFilters;
  const tab = activeTabId();
  const mapIsOpen = Boolean(
    window.RadarListingMap
    && typeof window.RadarListingMap.isOpen === 'function'
    && window.RadarListingMap.isOpen()
  );

  if (mapIsOpen && (tab === 'signals' || tab === 'all')) {
    const snapshot = getListingMapFilterSnapshot();
    const mapRefresh = window.RadarListingMap.refresh(snapshot, {
      markDashboardDirty: true,
    });
    if (tab === 'signals') {
      Promise.resolve(mapRefresh)
        .then(() => deferCountsRefresh(false))
        .catch((err) => {
          if (err && err.name !== 'AbortError') console.error(err);
        });
    } else {
      Promise.resolve(mapRefresh)
        .then(() => refreshCounts(false))
        .catch((err) => {
          if (err && err.name !== 'AbortError') console.error(err);
        });
    }
    return;
  }

  if (tab === 'signals') {
    window.RadarFilterRuntime.runSignalFirst(
      () => loadSignals(1, { reset: true }),
      () => deferCountsRefresh(false),
      () => currentFilters === filterSnapshot,
    ).catch((err) => {
      if (err && err.name !== 'AbortError') console.error(err);
    });
  } else if (tab !== 'all') {
    refreshCounts(false);
    refreshDashboardMeta(false);
  }

  if (tab === 'market') {
    ensureDashboardScript('market')
      .then(() => {
        loadMarketIndicators(false);
        loadMarketCharts(false);
        loadTrendData(false);
      })
      .catch((err) => console.error(err));
  }
  if (tab === 'insights') {
    loadInsights(false);
  }
  if (tab === 'all') {
    const isCurrent = () => applyRunId === filterApplyRunSeq && currentFilters === filterSnapshot && activeTabId() === 'all';
    ensureDashboardScript('listings')
      .then(() => {
        if (!isCurrent()) return false;
        initializeListingsUi();
        return loadListings(1);
      })
      .then((loaded) => {
        if (!loaded || !isCurrent()) return;
        deferCountsRefresh(false, isCurrent);
        refreshDashboardMeta(false);
      })
      .catch((err) => console.error(err));
  }
}

function scheduleApplyFilters() {
  clearTimeout(filterDebounceTimer);
  filterDebounceTimer = setTimeout(applyFilters, 200);
}

async function initDashboard() {
  refreshCounts(false);
  return refreshDashboardMeta(false);
}

function applyStatsCounts(stats = {}) {
  const statTotal = document.getElementById('statTotal');
  const statSignals = document.getElementById('statSignals');
  const statNewRecent = document.getElementById('statNewRecent');
  const badgeSignals = document.getElementById('badgeSignals');
  const badgeTotal = document.getElementById('badgeTotal');

  if (Number.isInteger(stats.total)) {
    const total = stats.total;
    if (statTotal) statTotal.innerText = total;
    if (badgeTotal) badgeTotal.innerText = total;
  }
  if (Object.prototype.hasOwnProperty.call(stats, 'signals')) {
    const signals = Number(stats.signals || 0);
    if (statSignals) statSignals.innerText = signals;
    if (badgeSignals) badgeSignals.innerText = signals;
  }
  if (Number.isInteger(stats.new_recent_days_7) && statNewRecent) {
    statNewRecent.innerText = stats.new_recent_days_7;
  }
  if (Number.isInteger(stats.total) && Number.isInteger(stats.new_recent_days_7)) {
    document.getElementById('statsLoading').hidden = true;
    document.getElementById('statsReady').hidden = false;
  }
  if (typeof syncMobileBadges === 'function') syncMobileBadges();
}

async function refreshCounts(useCache = false) {
  const snapshot = currentFilters;
  const runId = ++countsRunSeq;
  try {
    const data = await fetchJSONCached('counts', `/api/counts?${currentFilters}`, useCache);
    if (runId !== countsRunSeq || currentFilters !== snapshot) return;
    applyStatsCounts(data.stats || {});
  } catch (err) {
    if (err.name === 'AbortError') return;
    console.error(err);
  }
}

async function refreshDashboardMeta(useCache = false) {
  const dashboardKey = currentFilters;
  if (inflightDashboardQueryKey === dashboardKey) return;
  inflightDashboardQueryKey = dashboardKey;
  const runId = ++dashboardRunSeq;
  try {
    const data = await fetchJSONCached('dashboard', `/api/dashboard?${currentFilters}`, useCache);
    if (runId !== dashboardRunSeq || currentFilters !== dashboardKey) return;

    applyStatsCounts(data.stats || {});

    // Update Wards based on City
    globalWardsByCity = data.wards_by_city;
    updateWardFilters(data.wards_by_city, data.active_wards, { preserveScroll: true });
    syncSignalSortSelect();

  } catch (err) {
    if (err.name === 'AbortError') return;
    console.error(err);
  } finally {
    if (runId === dashboardRunSeq) {
      inflightDashboardQueryKey = '';
    }
  }
}

function setSortPill(btn) {
  if (!btn) return;
  setSignalSort(btn.dataset.sort || 'newest');
}

function sortAndRenderSignals() {
  loadSignals(1, { reset: true });
}
