const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const api = require(path.join(
  __dirname,
  '..',
  '..',
  'static',
  'js',
  'main',
  'listing_detail_actions.js',
));

assert.equal(
  api.canonicalListingUrl('https://radarbds.vn/path?secret=1', 42),
  'https://radarbds.vn/listing/42',
);
assert.equal(api.canonicalListingUrl('https://radarbds.vn', '42'), 'https://radarbds.vn/listing/42');
for (const invalid of [0, -1, 1.2, '1.2', 'abc', null, undefined]) {
  assert.equal(api.canonicalListingUrl('https://radarbds.vn', invalid), null);
}
assert.equal(api.canonicalListingUrl('javascript:alert(1)', 42), null);

const history = [{ date: '2026-11-05', price_ty: 4.99, _is_latest: true }];
const historyRows = api.historyRowsWithRelatedAds(history, [
  { id: 87546, date: '2026-11-05', price_ty: 4.3 },
  { id: 87547, date: '2026-11-05', price_ty: 4.99 },
  { id: 'javascript:alert(1)', date: '2026-11-05', price_ty: 4.99 },
  { id: 87548, date: '2026-11-01', price_ty: 5.1 },
]);
assert.deepEqual(historyRows.map(row => row.related_ad_id), [87548, 87546, 87547, undefined]);
assert.equal(historyRows[1]._change_pct, undefined);
assert.equal(historyRows[3]._is_latest, true);
assert.equal(history.length, 1);

async function checkDetailHistoryChart() {
  const template = fs.readFileSync(path.join(__dirname, '../../templates/listing_detail.html'), 'utf8');
  const historyElement = { innerHTML: '' };
  const payload = { history, related_guland_prices: [{ id: 87546, date: '2026-11-05', price_ty: 4.3 }] };
  let chartRows;
  const sandbox = vm.createContext({
    window: { RadarListingDetailActions: api },
    document: { getElementById: () => historyElement },
    fetch: async () => ({ ok: true, json: async () => payload }),
    combinedHistory: (data) => data.history,
    decorateHistoryTimeline: (rows) => rows,
    renderComps() {},
    renderHistoryRows: () => '',
    renderHistoryStats() {},
    renderHistoryChart: (rows) => { chartRows = rows; },
  });
  const loader = template.match(/^async function renderHistoryAndComps\(\) \{[\s\S]*?^}/m)[0];
  await vm.runInContext(`${loader}\nrenderHistoryAndComps()`, sandbox);
  assert.deepEqual(chartRows.map(row => row.price_ty), [4.3, 4.99]);
  assert.equal(chartRows[0].related_ad_id, 87546);
}

assert.equal(api.resolveListingId('42', '99', '100'), 42);
assert.equal(api.resolveListingId('', '99', '100'), 99);
assert.equal(api.resolveListingId('', '', '100'), 100);
assert.equal(api.resolveListingId('bad', '', 0), null);
const canonicalFromModal = api.canonicalListingUrl(
  'https://radarbds.vn/?signal=42',
  api.resolveListingId('', '42', null),
);
assert.equal(canonicalFromModal, 'https://radarbds.vn/listing/42');
assert.equal(
  api.facebookShareUrl(canonicalFromModal),
  'https://www.facebook.com/sharer/sharer.php?u=https%3A%2F%2Fradarbds.vn%2Flisting%2F42',
);
assert.deepEqual(api.normalizeReportPayload(' wrong_location ', '  Sai phường  '), {
  reason: 'wrong_location',
  note: 'Sai phường',
});
assert.equal(api.normalizeReportPayload('unknown', ''), null);
assert.equal(api.normalizeReportPayload('other', 'x'.repeat(501)), null);

(async () => {
  await checkDetailHistoryChart();
  const calls = [];
  const result = await api.submitReport(async (url, options) => {
    calls.push({ url, options });
    return {
      ok: true,
      status: 201,
      json: async () => ({ ok: true, duplicate: false }),
    };
  }, 42, 'wrong_location', '  Sai phường  ');
  assert.equal(result.ok, true);
  assert.equal(calls[0].url, '/api/listings/42/report');
  assert.deepEqual(JSON.parse(calls[0].options.body), {
    reason: 'wrong_location',
    note: 'Sai phường',
  });
  assert.equal(await api.submitReport(async () => {
    throw new Error('must not fetch');
  }, 42, 'unknown', ''), null);

  console.log('listing detail actions contract: ok');
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
