"""Public, rounded statistics from the same frozen cohorts as the HTML."""
from calendar import monthrange

from services.report_buyer_snapshot import MIN_SAMPLES


def _measure(statistic, label, display, n, sentence):
    # Match the published precision, including Vietnamese decimal separators.
    amount = display.split()[0].replace('.', '').replace(',', '.')
    return {
        '@type': 'PropertyValue', 'name': f'{statistic} giá rao {label}',
        'value': float(amount), 'unitText': 'triệu đồng/m²',
        'description': sentence,
        'valueReference': {'@type': 'PropertyValue', 'name': f'Số mẫu {label} đủ giá/m²',
                           'value': n, 'unitText': 'mẫu'},
    }


def _dataset(url, location, start, end, measures, source):
    return {
        '@context': 'https://schema.org', '@type': 'Dataset',
        '@id': url + '#gia-rao', 'url': url, 'inLanguage': 'vi-VN',
        'name': f'Giá rao tại {location} từ {start} đến {end} · {source}',
        'creator': {'@type': 'Organization', 'name': 'Radar BDS', 'url': 'https://radarbds.vn/'},
        'spatialCoverage': {'@type': 'Place', 'name': location},
        'temporalCoverage': f'{start}/{end}',
        'description': ' '.join(m['description'] for m in measures) + ' Dữ liệu tin rao, chưa xác nhận giao dịch.',
        'variableMeasured': measures,
    }


def price_dataset(snapshot, slug, location):
    scope = snapshot['scopes'][slug]
    if not scope['eligible']:
        return None
    start, end = snapshot['period_start'], snapshot['period_end']
    url = f'https://radarbds.vn/gia-dat/{slug}'
    measures = []
    for key, label in [('median', 'Trung vị'), ('mean', 'Trung bình')]:
        fact = scope['facts'][key]
        display, n = fact['display'], fact['sample_count']
        sentence = (f'{label} giá rao đất nền tại {location} từ {start} đến {end} '
                    f'là {display} triệu đồng/m², tính từ {n} mẫu đất nền.')
        measures.append(_measure(label, 'đất nền', display, n, sentence))
    result = _dataset(url, location, start, end, measures, 'Bảng giá rao Radar BDS')
    result['version'] = snapshot['snapshot_id']
    result['isBasedOn'] = f"{url}/ban-luu/{snapshot['snapshot_id']}"
    counts = scope['source_counts']
    result['description'] += f" Mẫu gồm {counts['facebook']} tin Facebook và {counts['guland']} tin Guland."
    return result


def add_web_report_citations(page, url, year, month):
    """Annotate the prepared web copy only. Never change PDF inputs or stored reports."""
    buyer, report = page['buyer'], page['report']
    period = report.get('period')
    if not period or not year or not 1 <= month <= 12:
        return
    segments = {s['label']: s for s in buyer['segments']}
    comparisons = {c['scope']: c for c in buyer['comparisons']}
    for key in ('area_rows', 'comparison_rows'):
        for row in report.get(key, []):
            area = row.get('area')
            if area in segments:
                label, n = area.lower(), segments[area]['n']
            elif area in comparisons:
                label, n = 'đất nền', comparisons[area]['land_n']
                row['new_listings'] = f"{row['new_listings']} (mọi loại)"
            else:
                continue
            row['median_price'] = f"{row['median_price']} · {n} mẫu {label} · {period.lower()}"

    measures = []
    for segment in segments.values():
        if segment['median_value'] is None or segment['n'] < MIN_SAMPLES:
            continue
        measures.append(_measure('Trung vị', segment['label'].lower(), segment['median_display'],
                                 segment['n'], segment['summary']))
    if measures:
        ym = f'{year:04d}-{month:02d}'
        page['price_dataset'] = _dataset(
            url, page['scope_label'], ym + '-01', f'{ym}-{monthrange(year, month)[1]}',
            measures, 'Báo cáo tháng Radar BDS')
        page['description'] = ' '.join(m['description'] for m in measures)
