(() => {
  'use strict';
  const form = document.querySelector('[data-asking-check]');
  if (!form) return;
  const median = Number(form.dataset.median);
  if (!(median > 0 && Number.isFinite(median))) return;
  const area = form.querySelector('[data-size]');
  const price = form.querySelector('[data-amount]');
  const result = form.querySelector('output');
  const next = form.querySelector('[data-follow-up]');
  const fmt = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 });
  const parse = input => {
    const text = input.value.trim();
    return /^\d+(?:[.,]\d{1,2})?$/.test(text) ? Number(text.replace(',', '.')) : NaN;
  };
  form.hidden = false;
  form.addEventListener('input', () => {
    result.textContent = '';
    next.hidden = true;
  });
  form.addEventListener('submit', event => {
    event.preventDefault();
    const size = parse(area);
    const amount = parse(price);
    next.hidden = true;
    if (!(size >= 1 && amount > 0)) {
      result.textContent = 'Nhập diện tích từ 1 m² và giá lớn hơn 0. Dùng tối đa hai chữ số thập phân, không dùng dấu hàng nghìn.';
      (!(size >= 1) ? area : price).focus();
      return;
    }
    const unit = amount * 1000 / size;
    const diff = Math.round((unit / median - 1) * 1000) / 10;
    const comparison = diff === 0 ? 'ngang trung vị' :
      (diff > 0 ? 'cao hơn' : 'thấp hơn') + ' trung vị ' + fmt.format(Math.abs(diff)) + '%';
    result.textContent = fmt.format(unit) + ' triệu đồng/m², ' + comparison + '.';
    next.hidden = false;
    window.gtag?.('event', 'asking_price_compared');
  });
  next.querySelector('a').addEventListener('click', () => {
    // Keep the visitor's figures out of URLs, referrers and analytics.
    try {
      sessionStorage.setItem('radar:asking-check', JSON.stringify({
        city: form.dataset.city, ward: form.dataset.ward,
        size: parse(area), price: parse(price), at: Date.now()
      }));
    } catch { /* The valuation tool also works without prefill. */ }
  });
})();
