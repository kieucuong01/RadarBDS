import pytest

from cleansing.feature_extractor import extract_price, extract_price_per_m2
from cleansing.normalizer import normalize_record


@pytest.mark.parametrize('discount', [
    'hạ giá ngay 1.5 tỉ', 'hạ giá ngay 1,5 tỷ', 'ha gia ngay 1.5 ty',
    'giảm mạnh 1ty2', 'bớt thêm 500tr', 'giảm 1 tỷ 200 triệu',
])
def test_discount_amount_is_never_the_asking_price(discount):
    assert extract_price(f'Cần bán gấp {discount}') is None
    assert extract_price(f'Cần bán gấp {discount}\nGiá 3.8 tỉ thương lượng') == 3.8


@pytest.mark.parametrize('text,expected', [
    ('Chủ hạ giá chỉ còn 1.5 tỷ', 1.5),
    ('Giảm còn 2ty550', 2.55),
    ('Giảm từ 5 tỷ xuống 3 tỷ 8', 3.8),
    ('Hạ giá bán nhanh. Giá 3.8 tỷ', 3.8),
    ('Giảm 400 triệu giá 4,2 tỷ còn 3,8 tỷ', 3.8),
    ('giảm giá 1 tỷ: giá cũ 5 tỷ còn 4 tỷ', 4.0),
    ('Chủ giảm giá chỉ còn 1ty. Giá 1ty350tr thương lượng', 1.35),
    ('Giá giảm 1,2 tỷ còn 6 tỷ', 6.0),
    ('Giảm 1 tỷ còn 2 tỷ 9XX', 2.9),
    ('Giảm còn 1ty 650*****', 1.65),
])
def test_explicit_reduced_asking_prices_are_preserved(text, expected):
    assert extract_price(text) == expected


@pytest.mark.parametrize('description,expected', [
    ('DT 17x50=887 m2 chưa tc. Giá 3.8 tỉ thương lượng', 3.8),
    ('DT 17x50=887 m2 chưa tc. Giá 1.6 tỉ thương lượng', 1.6),
    ('DT 17x50=887 m2 chưa tc. Liên hệ để biết giá', None),
])
def test_normalization_repairs_stale_structured_discount_price(description, expected):
    record = normalize_record({
        'source': 'facebook', 'external_id': 'discount-92330-regression',
        'url': 'https://www.facebook.com/example/posts/discount-92330-regression',
        'title': 'Cần bán gấp hạ giá ngay 1.5 tỉ Tương Bình Hiệp',
        'description': description, 'default_area': 'Thủ Dầu Một',
        'price_ty': 1.5, 'price_per_m2': 1.691, 'area_m2': 887,
    })
    assert record['price_ty'] == expected
    assert record['price_per_m2'] == (pytest.approx(expected * 1000 / 887, abs=.001) if expected else None)
    if expected is None:
        assert 'ambiguous_price_text' in record['extraction_quality_flags']


@pytest.mark.parametrize('text,price', [
    ('Giá giảm 2.7 tỷ', 2.7),
    ('Giá bán giảm 3.95 tỷ chốt', 3.95),
    ('Giảm mạnh 1,2 tỷ. Giá cũ 7,8 tỷ. Giá chốt nhanh 6,6 tỷ', 6.6),
    ('Giá 1tỷ580 giảm còn 1tỷ300tr', 1.3),
    ('Giảm mạnh: 3ty7 còn nói chuyện', 3.7),
    ('Giá 3ty6 kẹt tiền hạ 3ty490 tl', 3.49),
    ('Chủ hạ giá 1 tỷ 9 x bán nhanh', 1.9),
    ('4ty8 hạ 4ty350 bán nhanh', 4.35),
])
def test_live_price_context_does_not_replace_valid_asking_price(text, price):
    record = normalize_record({
        'source':'facebook', 'url':'https://www.facebook.com/example/posts/live-price-context',
        'title':'Bán đất Tương Bình Hiệp', 'description':text + '\nDT 5x20m',
        'price_ty':price, 'area_m2':100, 'default_area':'Thủ Dầu Một',
    })
    assert record['price_ty'] == price


def test_reduced_unit_price_takes_priority_over_previous_unit_price():
    assert extract_price_per_m2('Giá 68 triệu/m2 -> giảm còn 55tr/m2 (giảm 5ty)') == 55
