(function initRadarFilterRuntime(root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.RadarFilterRuntime = api;
})(typeof window !== 'undefined' ? window : globalThis, function buildRuntime() {
  'use strict';

  const MULTI_KEYS = new Set([
    'ward', 'ward[]', 'source', 'source[]', 'prop_type', 'prop_type[]',
    'price_range', 'area_range',
  ]);
  const RANGE_KEYS = new Set(['price_range', 'area_range']);
  const DROP_KEYS = new Set(['sigv']);

  function compareValues(key, left, right) {
    if (!RANGE_KEYS.has(key)) return left.localeCompare(right);
    const bounds = (value) => {
      const [low = '', high = ''] = String(value).split(':', 2);
      return [Number(low || 0), Number(high || 0)];
    };
    const [leftLow, leftHigh] = bounds(left);
    const [rightLow, rightHigh] = bounds(right);
    return leftLow - rightLow || leftHigh - rightHigh || left.localeCompare(right);
  }

  function canonicalize(input) {
    const source = input instanceof URLSearchParams
      ? input
      : new URLSearchParams(String(input || ''));
    const grouped = new Map();
    for (const [rawKey, rawValue] of source.entries()) {
      const key = String(rawKey || '').trim();
      if (!key || DROP_KEYS.has(key)) continue;
      const value = String(rawValue || '').trim();
      if (!grouped.has(key)) grouped.set(key, []);
      grouped.get(key).push(value);
    }

    const output = new URLSearchParams();
    for (const key of Array.from(grouped.keys()).sort()) {
      const values = grouped.get(key);
      const normalized = MULTI_KEYS.has(key)
        ? Array.from(new Set(values.filter(Boolean)))
          .sort((left, right) => compareValues(key, left, right))
        : [values[values.length - 1]];
      for (const value of normalized) output.append(key, value);
    }
    return output.toString();
  }

  async function runSignalFirst(
    loadSignals,
    scheduleCounts,
    shouldSchedule = () => true,
  ) {
    try {
      return await loadSignals();
    } finally {
      if (shouldSchedule()) scheduleCounts();
    }
  }

  function feedStatusHtml(state, feed, hasKeyword = false) {
    const empty = state === 'empty';
    const retry = feed === 'listings' ? 'retryListings()' : 'retrySignals()';
    const title = empty ? 'Không có tin phù hợp với bộ lọc hiện tại.'
      : state === 'more-error' ? 'Chưa tải được các tin tiếp theo.' : 'Không tải được danh sách tin.';
    const actions = empty
      ? (hasKeyword ? '<button type="button" onclick="clearActiveFilter(\'keyword\')">Xóa từ khóa</button>' : '')
        + '<button type="button" onclick="window.openAreaScopeFilterSheet()">Chỉnh bộ lọc</button>'
        + '<button type="button" onclick="clearActiveFilter(\'all\')">Xóa bộ lọc</button>'
      : `<button type="button" onclick="${retry}">Thử lại</button>`;
    return `<div class="feed-status" role="status"><p>${title}</p><small>${empty
      ? 'Thử bớt điều kiện, đổi khu vực hoặc mở rộng khoảng giá.'
      : 'Có thể kết nối đang gián đoạn. Bạn có thể thử tải lại.'}</small><div class="feed-status-actions">${actions}</div></div>`;
  }

  return Object.freeze({ canonicalize, runSignalFirst, feedStatusHtml });
});
