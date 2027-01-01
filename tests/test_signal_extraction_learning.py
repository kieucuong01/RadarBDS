"""Source-backed parser learning; no raw queue, contacts, or DB access."""

import pytest

from cleansing.feature_extractor import classify_property_type, extract_dimensions, parse_facebook_post
from config.location_aliases import resolve_post_merger_location
from cleansing.normalizer import extract_road_name, normalize_record


# Exact redacted excerpt: 20261020-150022:83150:frontage_m.
FRONTAGE_EXCERPT = "Diện tích 109m2 thổ cư 100m ngang 8m8 dài 13,6m"


def test_reviewed_83150_compact_frontage_before_labeled_depth():
    assert extract_dimensions(FRONTAGE_EXCERPT) == {
        "frontage_m": 8.8,
        "depth_m": 13.6,
    }


def test_facebook_parser_preserves_reviewed_compact_frontage():
    parsed = parse_facebook_post(FRONTAGE_EXCERPT)
    assert parsed["frontage_m"] == 8.8
    assert parsed["depth_m"] == 13.6
    assert parsed["area_m2"] == 109.0


def test_normalizer_preserves_reviewed_compact_frontage():
    record = normalize_record({
        "source": "facebook",
        "url": "https://example.invalid/synthetic-extraction-83150",
        "title": FRONTAGE_EXCERPT,
        "description": "",
    })
    assert record is not None
    assert record["frontage_m"] == 8.8
    assert record["depth_m"] == 13.6
    assert record["area_m2"] == 109.0


@pytest.mark.parametrize("text, frontage, depth", [
    ("ngang 5m40 dài 18m", 5.4, 18.0),
    ("NGANG 8M8 SÂU 13,6M", 8.8, 13.6),
    ("ngang 8m08 dai 13.6m", 8.08, 13.6),
])
def test_labeled_compact_frontage_variants(text, frontage, depth):
    assert extract_dimensions(text) == {
        "frontage_m": frontage,
        "depth_m": depth,
    }


@pytest.mark.parametrize("text", [
    "ngang 8m2 dài 13,6m",
    "ngang 8m² dài 13,6m",
])
def test_square_meter_marker_is_not_a_compact_decimal_frontage(text):
    # These unit-bearing near misses do not establish an 8.2m frontage.
    assert extract_dimensions(text)["frontage_m"] != 8.2


@pytest.mark.parametrize("text, frontage, depth", [
    ("Diện tích 109m2 thổ cư 100m", None, None),
    ("đường nhựa rộng 8m8", None, None),
    ("ngang 8m, dài 13,6m", 8.0, 13.6),
    ("ngang 8,8m dài 13,6m", 8.8, 13.6),
    ("DT 9m2 x 12,6m", 9.0, 12.6),
    ("ngang 8m²", None, None),
    ("ngang 8m8abc", None, None),
])
def test_compact_frontage_does_not_reinterpret_near_misses(text, frontage, depth):
    assert extract_dimensions(text) == {
        "frontage_m": frontage,
        "depth_m": depth,
    }


# Four reviewed road-name cases; 83111/83103 are identical excerpts, not
# independent source patterns. Synthetic controls below are not extra listings.
ROAD_CASES = [
    (83111, "Đất mặt tiền DT7A (Hùng Vương) gần vòng xoay An Điền", "DT7A"),
    (83103, "Đất mặt tiền DT7A (Hùng Vương) gần vòng xoay An Điền", "DT7A"),
    (83142, "MẶT TIỀN LÊ HỒNG PHONG PHÚ LỢI", "Le Hong Phong"),
    (83114, "trục chính đường Hồng Hà; Đường nhựa 6m thông từ DT744 xuống DH609", "Hong Ha"),
]


@pytest.mark.parametrize("listing_id,text,expected", ROAD_CASES)
def test_reviewed_road_name_cases(listing_id, text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("listing_id,text,expected", ROAD_CASES)
def test_reviewed_road_cases_through_normalization(listing_id, text, expected):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/unit-road-case",
        "title": text, "description": "",
    })
    assert record is not None and record["road_name"] == expected


@pytest.mark.parametrize("text,expected", [
    ("Mặt tiền ĐT744, đường nhựa 12m", "DT744"),
    ("Mặt tiền đường ĐT7A", "DT7A"),
    ("Nhánh DT7A, đường bê tông", "DT7A"),
    ("Mặt tiền dt 007a", "DT7A"),
    ("DT 160 m2 thổ cư", None),
    ("Diện tích DT 160 giá 2 tỷ", None),
    ("Đất gần đường ĐT7A", None),
    ("Đất cách DT744 100m", None),
    ("Mặt tiền DT7ABC", None),
    ("Mặt tiền DH609, cách đường DT744 50m", "DH609"),
    ("Nhà mặt tiền DX072, gần DT7A", "DX72"),
])
def test_provincial_road_codes_do_not_become_areas_or_nearby_roads(text,expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("Mặt tiền Lê Hồng Phong Phú Lợi chủ đang kẹt tiền cần bán gấp", "Le Hong Phong"),
    ("Mặt tiền Nguyễn Chí Thanh Hiệp An", "Nguyen Chi Thanh"),
    ("Nhà đường Bùi Ngọc Thu Tân An", "Bui Ngoc Thu"),
    ("Đường Nguyễn Tri Phương Chánh Nghĩa", "Nguyen Tri Phuong"),
    ("Đường Phú Lợi", "Phu Loi"),
    ("Đường Phú Lợi Phú Hòa", "Phu Loi Phu Hoa"),
    ("Đường Lê Hồng Phong nối dài", "Le Hong Phong Noi Dai"),
    ("Hẻm 232 Nguyễn Đức Thuận Hiệp Thành", "Hem 232 Nguyen Duc Thuan"),
    ("Gần đường Lê Hồng Phong Phú Lợi", None),
])
def test_known_street_locality_boundary_preserves_unknown_street_names(text,expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("Trục chính đường Hồng Hà; thông từ ĐT744 xuống ĐH609", "Hong Ha"),
    ("Mặt tiền đường Hồng Hà; thông từ ĐT744 xuống ĐH609", "Hong Ha"),
    ("Đường nhựa 6m thông từ DT744 xuống DH609", None),
    ("Gần đường Hồng Hà; đường thông từ DT744 xuống DH609", None),
    ("Mặt tiền DH609; đường thông từ DT744 xuống DH609", "DH609"),
    ("Mặt tiền ĐT744; thông xuống DH609", "DT744"),
    ("Đường Bùi Quốc Khánh; gần QL13", "Bui Quoc Khanh"),
    ("Cách QL13 50m; mặt tiền đường Hồng Hà", "Hong Ha"),
])
def test_connection_endpoints_are_not_fronting_streets(text,expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("text", [
    "thanh lý đất thành phố mới Thủ Dầu Một; Diện tích: 160m² thổ cư",
    "Duy nhất 1 lô ... 5x23 ... Có 80m thổ cư",
])
def test_reviewed_property_excerpts_already_parse_as_land(text):
    # Excerpt-only controls, NOT proof that the full original raw record is fixed.
    record=normalize_record({"source":"facebook", "url":"https://example.invalid/control", "title":text,"description":""})
    assert record is not None and record["property_type"]=="dat_nen"


# Supplemented from the existing offline review queue, exact selected IDs only.
# Reduced, PII-free fixtures preserve the actual triggering language omitted
# from the initial excerpt; synthetic variants below are not extra real cases.
REMAINING_PROPERTY_CASES = [
    (83249, "guland", "Thanh lý đất tp. thủ dầu một cho vay 80% giá trị",
     "Thấp hơn cả chung cư - ngân hàng thanh lý đất thành phố mới Thủ Dầu Một. Diện tích: 160m² thổ cư"),
    (83155, "facebook", "Duy nhất 1 lô rẻ nhát Tân An 1/ Mạc Đĩnh Chi cách 100m giá 1.33tỷ - 5x23 đường oto",
     "Có 80m thổ cư. Xem nhà ngay"),
]


@pytest.mark.parametrize("listing_id,source,title,description", REMAINING_PROPERTY_CASES)
def test_remaining_reviewed_property_cases_classify_as_land(listing_id,source,title,description):
    assert classify_property_type(title,description,160 if listing_id==83249 else 115,80)=="dat_nen"


@pytest.mark.parametrize("listing_id,source,title,description", REMAINING_PROPERTY_CASES)
def test_remaining_reviewed_property_cases_normalize_as_land(listing_id,source,title,description):
    record=normalize_record({"source":source,"url":"https://example.invalid/case","title":title,"description":description})
    assert record is not None and record["property_type"]=="dat_nen"


@pytest.mark.parametrize("title,description,expected", [
    ("Thanh lý đất thổ cư", "Giá thấp hơn cả chung cư, DT 160m2", "dat_nen"),
    ("Thanh lý đất thổ cư", "Giá rẻ hơn căn hộ, DT 160m2", "dat_nen"),
    ("Thanh ly dat", "Gia thap hon chung cu. DT 160m2", "dat_nen"),
    ("Căn hộ chung cư 2PN", "Giá thấp hơn cả chung cư bên cạnh", "chung_cu"),
    ("Bán căn hộ 2PN", "Giá rẻ hơn đất nền", "chung_cu"),
    ("Bán chung cư", "Giá rẻ hơn căn hộ bên cạnh, có thang máy", "chung_cu"),
    ("Thanh lý đất", "Giá thấp hơn cả chung cư; có căn hộ 2PN đang cho thuê", "chung_cu"),
    ("Bán nhà cấp 4", "Giá rẻ hơn cả chung cư, 2 phòng ngủ, bếp", "nha_dat"),
])
def test_comparison_targets_do_not_replace_actual_asset_type(title,description,expected):
    assert classify_property_type(title,description,160,None)==expected


@pytest.mark.parametrize("title,description,expected", [
    ("Duy nhất 1 lô 5x23 Tân An", "Có 80m thổ cư. Xem nhà ngay", "dat_nen"),
    ("Bán đất nền 5x20", "Liên hệ xem nhà ngay", "dat_nen"),
    ("Ban lo 5x20", "Lien he xem nha ngay", "dat_nen"),
    ("Giảm bán nhanh mặt tiền đường nhựa nhà Phú Mỹ", "LH xem nhà", "nha_dat"),
    ("Chính chủ bán nhà", "Liên hệ xem nhà ngay", "nha_dat"),
    ("Bán đất có nhà cấp 4", "Liên hệ xem nhà ngay", "nha_dat"),
    ("Duy nhất 1 lô 5x23", "Nhà mới, 3PN 2WC. Xem nhà ngay", "nha_dat"),
    ("Bán căn hộ chung cư", "Xem nhà ngay", "chung_cu"),
])
def test_land_viewing_cta_does_not_remove_real_house_evidence(title,description,expected):
    assert classify_property_type(title,description,115,80)==expected


AN_DIEN_REVIEWED_ADDRESS = "An Điền - Bình Dương cũ ( Phường Long Nguyên - TP.HCM )"


def test_reviewed_an_dien_old_address_is_strong_not_new_ward_guess():
    result=resolve_post_merger_location("NHÀ AN ĐIỀN MỚI ĐẸP",AN_DIEN_REVIEWED_ADDRESS,intended_city="Bến Cát")
    assert result.ward=="An Điền" and result.new_ward=="Long Nguyên"
    assert result.has_strong_old_ward


def test_reviewed_an_dien_survives_broad_new_ward_outside_keyword():
    record=normalize_record({"source":"facebook","url":"https://example.invalid/case","default_area":"Bến Cát",
                            "title":"NHÀ AN ĐIỀN MỚI ĐẸP","description":AN_DIEN_REVIEWED_ADDRESS})
    assert record is not None and record["ward"]=="An Điền" and record["area"]=="An Điền"


@pytest.mark.parametrize("text", [
    "An Điền cũ nay là phường Long Nguyên TP.HCM",
    "An Dien Binh Duong cu, phuong Long Nguyen TP HCM",
    "An Điền - Bình Dương cũ nay thuộc phường Long Nguyên",
])
def test_explicit_old_an_dien_mapping_variants(text):
    assert resolve_post_merger_location(text).has_strong_old_ward
    record=normalize_record({"source":"facebook","url":"https://example.invalid/case","title":"Nhà","description":text})
    assert record is not None and record["ward"]=="An Điền"


@pytest.mark.parametrize("text", [
    "Phường Long Nguyên TP.HCM",
    "Long Nguyên, đất 20x37 có thổ cư",
    "Phường Long Nguyên, gần An Điền cũ",
    "Phường Long Nguyên, cách 2km đến An Điền cũ",
    "Gần An Điền - Bình Dương cũ (Phường Long Nguyên TP.HCM)",
])
def test_broad_new_ward_or_nearby_an_dien_does_not_manufacture_old_ward(text):
    result=resolve_post_merger_location(text)
    assert not result.has_strong_old_ward
    record=normalize_record({"source":"facebook","url":"https://example.invalid/case","default_area":"Bến Cát",
                            "title":"Bán đất","description":text})
    assert record is not None and record["ward"] is None and record["area"]=="Other"


@pytest.mark.parametrize("text,expected", [
    ("CHÁNH HIỆP\nNHÀ MẶT TIỀN DX072\nVị trí: DX072 thông MPTV, Quốc lộ 13", "DX72"),
    ("Nhà mặt tiền DX072, vị trí thông MPTV, Quốc lộ 13", "DX72"),
    ("Quốc lộ 13, nhà mặt tiền DX072", "DX72"),
    ("Mặt tiền QL13, gần DX072", "QL13"),
    ("Gần nhà mặt tiền DX072, cách QL13 50m", None),
    ("Giá cho lô mặt tiền đẹp\nMẶT TIỀN Bùi Ngọc Thu", "Bui Ngoc Thu"),
    ("Mặt Tiền Nguyễn Chí Thanh Tân An Thủ Dầu Một (P Phú An Tp HCM)", "Nguyen Chi Thanh"),
    ("Hẻm 232 Nguyễn Đức Thuận (Hiệp Thành)", "Hem 232 Nguyen Duc Thuan"),
    ("Đất 2 mặt tiền tân phước khánh\nDt 15x25 thổ cư 150m", None),
    ("Đất hai mặt tiền Phú Lợi", None),
    ("Đất 2 mặt tiền đường Phú Lợi", "Phu Loi"),
    ("Mặt tiền đường Tân Phước Khánh", "Tan Phuoc Khanh"),
])
def test_review19_fronting_road_and_locality_cases(text,expected):
    assert extract_road_name(text)==expected


@pytest.mark.parametrize("listing_id,title", [
    (82948,"Nhà tại Phú An"),
    (82949,"Lô đất hẻm Thanh Bình Phú An"),
])
def test_review19_old_phu_an_has_ben_cat_profile_evidence(listing_id,title):
    description="Phú An - Bình Dương cũ (Phường Phú An - TP.HCM)"
    result=resolve_post_merger_location(title,description,intended_city="Bến Cát")
    assert result.ward=="Phú An" and result.has_strong_old_ward
    record=normalize_record({"source":"facebook","url":"https://example.invalid/case","default_area":"Bến Cát",
                            "title":title,"description":description})
    assert record is not None and record["ward"]=="Phú An"


@pytest.mark.parametrize("description,profile", [
    ("Phường Phú An TP.HCM","Bến Cát"),
    ("Gần Phú An - Bình Dương cũ (Phường Phú An TP.HCM)","Bến Cát"),
    ("Phú An - Bình Dương cũ (Phường Phú An TP.HCM)",None),
])
def test_old_phu_an_needs_real_location_and_city_evidence(description,profile):
    assert not resolve_post_merger_location("Bán đất",description,intended_city=profile).has_strong_old_ward


def test_review19_dx072_uses_old_canonical_ward_not_broad_review_label():
    # Signal's historical Chánh Hiệp override is NOT canonical ground truth.
    record=normalize_record({"source":"facebook","url":"https://example.invalid/case","default_area":"Thủ Dầu Một",
                            "title":"🧨 CHÁNH HIỆP 🧨\nNHÀ MẶT TIỀN DX072","description":"DX072 thông MPTV, Quốc lộ 13"})
    assert record is not None and record["ward"]=="Định Hòa" and record["road_name"]=="DX72"


@pytest.mark.parametrize("title,description", [
    ("CHÁNH HIỆP","Nhà mặt tiền Lê Văn Tách"),
    ("Nhà vườn Mặt tiền Lê Văn Tách. P Chánh Hiệp - TP Hồ Chí Minh",""),
    ("Gần Chánh Hiệp","Đất mặt tiền DX072"),
])
def test_unknown_old_ward_is_not_replaced_with_new_admin_ward(title,description):
    record=normalize_record({"source":"facebook","url":"https://example.invalid/case","default_area":"Thủ Dầu Một",
                            "title":title,"description":description})
    assert record is not None and record["ward"] is None


# 20261022-150007:83537:{frontage_m,depth_m}; 83563:frontage_m.
# Two independent source phrases, not two copies of the same listing.
REVIEW22_DIMENSION_CASES = [
    (83537, "Diện tích: 185m²; Ngang 8,53 × dài 22m", 8.53, 22.0, 185.0),
    (83563, "Dt : 339m thổ cư 184m ( ngang 11)", 11.0, None, 339.0),
]


@pytest.mark.parametrize("listing_id,text,frontage,depth,area", REVIEW22_DIMENSION_CASES)
def test_review22_explicit_dimension_phrases(listing_id, text, frontage, depth, area):
    assert extract_dimensions(text) == {"frontage_m": frontage, "depth_m": depth}


@pytest.mark.parametrize("listing_id,text,frontage,depth,area", REVIEW22_DIMENSION_CASES)
def test_review22_dimensions_preserve_declared_area_through_normalization(listing_id, text, frontage, depth, area):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/dimension-control",
        "title": text, "description": "",
    })
    assert record is not None
    assert record["frontage_m"] == frontage
    assert record["measurement_provenance"]["frontage_m"] == "source_text"
    assert record["area_m2"] == area
    assert record["measurement_provenance"]["area_m2"] == "declared_text"
    if depth is not None:
        assert record["depth_m"] == depth
        assert record["measurement_provenance"]["depth_m"] == "source_text"
    else:
        # Existing display-only inference remains separate from extracted text.
        # The source does NOT declare a depth; do not mark a quotient source_text.
        assert record["depth_m"] == round(area / frontage, 1)
        assert record["measurement_provenance"]["depth_m"] == "derived_area_frontage"
        assert record["tho_cu_m2"] == 184.0


@pytest.mark.parametrize("text,expected", [
    ("ngang 8,53 × dài 22m", {"frontage_m": 8.53, "depth_m": 22.0}),
    ("NGANG 8.53M × SÂU 22M", {"frontage_m": 8.53, "depth_m": 22.0}),
    ("ngang 8,53 x dài 22m", {"frontage_m": 8.53, "depth_m": 22.0}),
    ("ngang 8,53 dài 22m", {"frontage_m": 8.53, "depth_m": 22.0}),
    ("DT 185m2 (ngang 8,53)", {"frontage_m": 8.53, "depth_m": None}),
    ("DT 339m2 ( NGANG 11 )", {"frontage_m": 11.0, "depth_m": None}),
    ("(ngang 11m)", {"frontage_m": 11.0, "depth_m": None}),
    ("ngang 11m", {"frontage_m": 11.0, "depth_m": None}),
])
def test_review22_labeled_dimension_separator_and_parenthesis_controls(text, expected):
    assert extract_dimensions(text) == expected


@pytest.mark.parametrize("text", [
    "(ngang 11%)", "(ngang 11m2)", "(ngang 11m²)",
    "(ngang 11abc)", "(ngang 11,5abc)", "(ngang 11 phòng)",
    "(ngang 110)", "(ngang 1)", "đường ngang 11 lô đất",
    "(đường ngang 11)", "diện tích 185m², đường rộng 11m",
    "ngang 8,53 × đường dài 22m",
])
def test_review22_unitless_frontage_requires_unambiguous_dimension_context(text):
    assert extract_dimensions(text) == {"frontage_m": None, "depth_m": None}


# Seven independent exact-ID source patterns from the 22/24 October snapshots.
# Short supplemental clauses retain the parser trigger; no raw descriptions/PII.
REVIEW24_ROAD_CASES = [
    (83455, "guland", "BÁN GẤP NHÀ CẤP 4 MẶT TIỀN PHAN ĐĂNG LƯU – HIỆP AN",
     "Chợ Bưng Cầu, QL13: 400m", "", "Phan Dang Luu"),
    (83648, "guland", "Bán nhà", "Kết nối thuận tiện với Quốc lộ 13",
     "Đường Hồ Văn Cống, Phường Tương Bình Hiệp", "Ho Van Cong"),
    (83458, "guland", "Bán nhà Chánh Nghĩa Bình Dương", "Chủ cần bán căn nhà p. Chánh Nghĩa",
     "", None),
    (83320, "facebook", "bán nhà gác lửng và 6 phòng trọ mặt tiền Nguyễn hữu Cảnh _gần chợ Búng",
     "", "", "Nguyen Huu Canh"),
    (84029, "facebook", "2ty3 giảm chỉ còn 1ty5x thôi  nhanh mới kịp",
     "2ty3 giảm chỉ còn 1ty5x thôi  nhanh mới kịp\nĐất Phú Mỹ ngang 7 dài 15", "", None),
    (84003, "facebook", "TÂN PHƯỚC KHÁNH 07– NHÀ ĐẸP",
     "Khách thiện chí, nhanh gọn bớt lộc may; Đường 6m thông thoáng", "", None),
    (83998, "facebook", "BÁN NHÀ LÁI THIÊU ĐƯỜNG XE OTO",
     "BÁN NHÀ LÁI THIÊU ĐƯỜNG XE OTO\nDt 120m2 Nhà lầu trệt 4 phòng ngủ", "", None),
]


@pytest.mark.parametrize("listing_id,source,title,description,address,expected", REVIEW24_ROAD_CASES)
def test_review24_road_name_source_fragments(listing_id, source, title, description, address, expected):
    assert extract_road_name(" ".join((title, description, address))) == expected


@pytest.mark.parametrize("listing_id,source,title,description,address,expected", REVIEW24_ROAD_CASES)
def test_review24_road_name_full_normalization(listing_id, source, title, description, address, expected):
    record = normalize_record({"source": source, "url": "https://example.invalid/road-control",
                               "title": title, "description": description, "address": address})
    assert record is not None and record["road_name"] == expected


@pytest.mark.parametrize("text,expected", [
    ("Đường Phan Đăng Lưu Phường Hiệp An Thành phố Thủ Dầu Một Bình Dương", "Phan Dang Luu"),
    ("QL13: 400m; Mặt tiền Phan Đăng Lưu", "Phan Dang Luu"),
    ("Quốc lộ 13: 400m; Đường Hồ Văn Cống", "Ho Van Cong"),
    ("Kết nối thuận tiện với QL13; Đường Hồ Văn Cống", "Ho Van Cong"),
    ("Kết nối với Quốc lộ 13", None),
    ("Đất cách QL13: 400m", None),
    ("Mặt tiền QL13; diện tích 400m2", "QL13"),
    ("Mặt tiền Quốc lộ 13, đường rộng 20m", "QL13"),
    ("Nhánh Nguyễn Đức Thuận, đường ô tô 4m", "Nguyen Duc Thuan"),
    ("Nhanh Nguyen Duc Thuan, duong o to 4m", "Nguyen Duc Thuan"),
    ("Đường xe ô tô", None),
    ("Đường xe oto vào tận nhà", None),
    ("Nhanh gọn bớt lộc; đường Nguyễn Tri Phương", "Nguyen Tri Phuong"),
    ("Chủ cần bán nhà mặt tiền đường Nguyễn Hữu Cảnh_gần chợ", "Nguyen Huu Canh"),
    ("Gần đường Nguyễn Hữu Cảnh_gần chợ", None),
    ("Mặt tiền đường Lê Hồng Phong nối dài_gần chợ", "Le Hong Phong Noi Dai"),
    ("Đường Phú Lợi Phú Hòa", "Phu Loi Phu Hoa"),
])
def test_review24_road_prose_proximity_and_real_street_controls(text, expected):
    assert extract_road_name(text) == expected


# Five reviewed records, three independent measurement phrases (two repost pairs).
REVIEW25_DECLARED_AREA_CASES = [
    (84125, "DT 5,8x20,8m – 130m²; NỞ HẬU 7M", 130.0, 5.8, 20.8),
    (83877, "DT 5,8x20,8m – 130m²", 130.0, 5.8, 20.8),
    (84056, "DT: 6x146m, 866 m2 có 100 m2 thổ cư, 2 mặt tiền đường", 866.0, 6.0, 146.0),
    (83842, "DT: 6x146m, 866 m2 có 100 m2 thổ cư", 866.0, 6.0, 146.0),
    (83865, "DT: 5x30,9 : 153m2 : TC: 75m2", 153.0, 5.0, 30.9),
]


@pytest.mark.parametrize("listing_id,text,area,frontage,depth", REVIEW25_DECLARED_AREA_CASES)
@pytest.mark.parametrize("text_field", ["title", "description"])
def test_review25_declared_area_after_dimensions(listing_id, text, area, frontage, depth, text_field):
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/area-control",
                               "title": "Bán đất", text_field: text, "price_ty": 3.0})
    assert record is not None
    assert record["area_m2"] == area
    assert record["frontage_m"] == frontage
    assert record["depth_m"] == depth
    assert record["measurement_provenance"]["area_m2"] == "declared_text"
    assert record["price_per_m2"] == round(3000 / area, 3)


@pytest.mark.parametrize("text,expected", [
    ("Diện tích: 5,8 × 20,8m — 130 m²", 130.0),
    ("DT: 5.8m*20.8m, 130mv", 130.0),
    ("DT: 5x20 : 96 mét vuông", 96.0),
    ("DT: 5x20m - 96 m2", 96.0),
    ("DT: 5x20m = 96 m2", 96.0),
    ("DT: 5x20m; Tổng 96 m2", 96.0),
    ("DT: 5x20m (96 m2)", 96.0),
    ("DT: 5x20m", 100.0),
    ("DT: 5x20m, 60m2 thổ cư", 100.0),
    ("DT: 5x20m, 60m2 TC", 100.0),
    ("DT: 5x20m, 60m2 ODT", 100.0),
    ("DT: 5x20m, 160m2 sàn", 100.0),
    ("DT: 5x20m, 160m2 sử dụng", 100.0),
    ("DT: 5x20m, 160m2 xây dựng", 100.0),
    ("DT: 5x20m, thổ cư 60m2", 100.0),
    ("DT: 5x20m, đường rộng 6m", 100.0),
    ("DT: 5x20m, cách chợ 96m", 100.0),
    ("DT: 5x20m, 96m", 100.0),
    ("DT: 5x20m, 96m2 x 2 lô", 100.0),
    ("DT: 5x20m, 96m2abc", 100.0),
    ("DT: 5x20m, 100000m2", 100.0),
    # Unselected differential controls: these change provenance only, not area.
    ("Diện tích: 5×24m – 120m², full thổ cư", 120.0),
    ("DT: 5 x 22, 110m2, TC: 80m2", 110.0),
    ("DT: 5x46m, 100 m2 thổ c", 230.0),
])
def test_review25_post_dimension_total_requires_land_area_context(text, expected):
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/area-control",
                               "title": "Bán đất", "description": text})
    assert record is not None and record["area_m2"] == expected
    if text in ("Diện tích: 5×24m – 120m², full thổ cư", "DT: 5 x 22, 110m2, TC: 80m2"):
        assert record["measurement_provenance"]["area_m2"] == "declared_text"


def test_review25_truncated_title_residential_unit_does_not_override_land_dimensions():
    # Exact cause-bearing clauses from historical #83103, not a new reviewed fix.
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/area-control",
                               "title": "DT: 5x46m, 100 m2 thổ c",
                               "description": "DT: 5x46m, 100 m2 thổ cư."})
    assert record is not None and record["area_m2"] == 230.0
    assert record["tho_cu_m2"] == 100.0
    assert record["measurement_provenance"]["area_m2"] == "derived_dimensions"


def test_review25_explicit_total_replaces_structured_rectangular_estimate():
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/area-control",
                               "title": "Bán đất", "description": "DT 5,8x20,8m – 130m²",
                               "area_m2": 120.6})
    assert record is not None and record["area_m2"] == 130.0
    assert record["measurement_provenance"]["area_m2"] == "declared_text"


# Four reviewed field-cases, TWO independent patterns: each pair is a repost.
REVIEW27_PROPERTY_CONTEXT_CASES = [
    (84188, "CÓ NGAY CĂN TRỌ CHO THUÊ", "Trọ xây kiêng cố, chắc chắn bao gồm 1 kiot và 7 phòng trọ", "nha_tro"),
    (84407, "CÓ NGAY CĂN TRỌ CHO THUÊ", "Trọ xây kiêng cố, chắc chắn bao gồm 1 kiot và 7 phòng trọ", "nha_tro"),
    (84120, "Cần bán gấp đất góc mặt tiền đường Vành Đai", "DT: 292m², 2 mặt tiền; Thích hợp xây căn hộ dịch vụ, nhà ở, kinh doanh…", "dat_nen"),
    (84608, "Cần bán gấp đất góc mặt tiền đường Vành Đai", "DT: 292m², 2 mặt tiền; Thích hợp xây căn hộ dịch vụ, nhà ở, kinh doanh…", "dat_nen"),
]


@pytest.mark.parametrize("listing_id,title,description,expected", REVIEW27_PROPERTY_CONTEXT_CASES)
def test_review27_existing_rental_vs_future_building_use(listing_id, title, description, expected):
    assert classify_property_type(title, description, 292, 100) == expected


@pytest.mark.parametrize("listing_id,title,description,expected", REVIEW27_PROPERTY_CONTEXT_CASES)
def test_review27_property_context_full_normalization(listing_id, title, description, expected):
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/property-control",
                               "title": title, "description": description})
    assert record is not None and record["property_type"] == expected


@pytest.mark.parametrize("title,description,expected", [
    ("Bán đất", "Thích hợp xây căn trọ cho thuê", "dat_nen"),
    ("Bán đất", "Có thể xây căn trọ, thu nhập dự kiến", "dat_nen"),
    ("Bán đất", "Thích hợp xây căn hộ dịch vụ, nhà ở, kinh doanh", "dat_nen"),
    ("Bán đất", "Phù hợp xây căn hộ dịch vụ, nhà ở", "dat_nen"),
    ("Bán đất", "Thích hợp xây căn hộ dịch vụ. Nhà ở hiện hữu 3PN, 2WC", "nha_dat"),
    ("Bán đất", "Thích hợp xây căn hộ dịch vụ, nhà ở 3PN hiện hữu", "nha_dat"),
    ("Bán căn hộ dịch vụ", "Nhà ở, kinh doanh, đang cho thuê", "chung_cu"),
    ("Bán nhà cấp 4", "Phù hợp xây căn hộ dịch vụ, nhà ở, kinh doanh", "nha_dat"),
    ("Bán căn trọ đang cho thuê", "1 kiot, thu nhập hàng tháng", "nha_tro"),
    ("Bán căn trọ", "Trọ xây kiên cố bao gồm 1 kiot và 7 phòng trọ", "nha_tro"),
    ("Bán nhà", "Nhà trong khu dân cư, 2PN", "nha_dat"),
    ("Bán dãy trọ", "12 phòng trọ đang cho thuê", "nha_tro"),
])
def test_review27_property_context_controls(title, description, expected):
    assert classify_property_type(title, description, 292, 100) == expected


# Two independent reviewed price patterns, not duplicate repost evidence.
REVIEW29_PRICE_CASES = [
    (85002, "GIẢM 1 tỷ 200tr MỘT Siêu phẩm nhà phố có HOÀN CÔNG; Giá Chỉ Còn 6tỷ 600 triệu làm việc chủ (Giá cũ 7tỷ8)", 6.6),
    (84608, "Giá bán gấp: 8 ,5 ty", 8.5),
]


@pytest.mark.parametrize("listing_id,text,expected", REVIEW29_PRICE_CASES)
def test_review29_source_backed_asking_prices(listing_id, text, expected):
    assert parse_facebook_post(text)["price_total"] == expected


@pytest.mark.parametrize("listing_id,text,expected", REVIEW29_PRICE_CASES)
def test_review29_asking_price_full_normalization(listing_id, text, expected):
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/price-control",
                               "title": "Bán nhà đất", "description": text, "area_m2": 100.0})
    assert record is not None and record["price_ty"] == expected
    assert record["price_per_m2"] == round(expected * 1000 / 100.0, 3)


@pytest.mark.parametrize("text,expected", [
    ("Giảm 1 tỷ 200tr", None),
    ("Giam gia 1ty200tr; gia chi con 6ty600tr", 6.6),
    ("Hạ 1 tỷ 200 triệu; giá bán 6 tỷ 600", 6.6),
    ("Bớt 1 tỷ 200; giá 6 tỷ 600", 6.6),
    ("Giảm còn 1ty350tr, mô tả còn 1ty3xx", 1.35),
    ("Giảm 400 triệu giá 4,2 tỷ chỉ còn 3,8 tỷ", 3.8),
    ("Giá 1 tỷ 200tr", 1.2),
    ("Giảm giá, bán 1 tỷ 200tr", 1.2),
    ("Giảm 1 tỷ 200tr; giá thỏa thuận", None),
    ("Giảm còn 1 tỷ 200tr", 1.2),
    ("Giá 8 ,5 tỷ", 8.5),
    ("Giá 8, 5 ty", 8.5),
    ("Giá 8 . 5 ti", 8.5),
    ("Giá 8 , 05 tỷ", 8.05),
    ("Giá 8,5 tỷ", 8.5),
    ("DT 8 ,5m; Giá 3 tỷ", 3.0),
    ("Giá >1 ,5 tỷ", None),
    ("Giá 8 ,x tỷ", None),
])
def test_review29_price_grammar_controls(text, expected):
    assert parse_facebook_post(text)["price_total"] == expected


# Two independent residential-label spellings, not repost evidence.
# Newline after the phun label is preserved from the exact-ID offline snapshot:
# excerpt-only text ending at the label can accidentally pass a bare-full rule.
REVIEW31_RESIDENTIAL_CASES = [
    (85253, "Diện tích 245m2 tcư 68.6m2\nĐường nhựa 12m", 245.0, 68.6, 0.28),
    (85053, "Diện tích 5 x 30 tổng 150m phun thổ cư\n- Giá 2 tỷ 9", 150.0, 150.0, 1.0),
]


@pytest.mark.parametrize("listing_id,text,area,residential,ratio", REVIEW31_RESIDENTIAL_CASES)
def test_review31_residential_spelling_parser(listing_id, text, area, residential, ratio):
    parsed = parse_facebook_post(text)
    assert parsed["tho_cu_m2"] == residential
    assert parsed["tho_cu_ratio"] == ratio
    assert parsed["area_m2"] == area


@pytest.mark.parametrize("listing_id,text,area,residential,ratio", REVIEW31_RESIDENTIAL_CASES)
def test_review31_residential_spelling_full_normalization(listing_id, text, area, residential, ratio):
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/residential-control",
                               "title": "Bán đất", "description": text})
    assert record is not None
    assert record["tho_cu_m2"] == residential
    assert record["tho_cu_ratio"] == ratio
    assert record["area_m2"] == area
    assert record["measurement_provenance"]["tho_cu_m2"] == "source_text"


@pytest.mark.parametrize("text,area,residential,ratio", [
    ("TCƯ 68,6m2", 245.0, 68.6, 0.28),
    ("tcu 68.6m2", 245.0, 68.6, 0.28),
    ("68.6m2 tcư", 245.0, 68.6, 0.28),
    ("không tcư 68.6m2", 245.0, None, None),
    ("chưa tcư 68.6m2", 245.0, None, None),
    ("tcuong 68.6m2", 245.0, None, None),
    ("PHUN THỔ CƯ\nGiá 2 tỷ 9", 150.0, 150.0, 1.0),
    ("phun tho cu\nGia 2 ty 9", 150.0, 150.0, 1.0),
    ("không phun thổ cư", 150.0, None, None),
    ("chưa phun thổ cư", 150.0, None, None),
    ("phun thuốc; thổ cư 60m2", 150.0, 60.0, 0.4),
    ("phun thổ cư", None, None, None),
    ("thổ cư 68.6m2", 245.0, 68.6, 0.28),
    ("tc 60m2", 150.0, 60.0, 0.4),
    ("full thổ cư", 150.0, 150.0, 1.0),
    ("150m2 đất vườn", 150.0, None, None),
])
def test_review31_residential_spelling_controls(text, area, residential, ratio):
    from cleansing.feature_extractor import extract_tho_cu

    assert extract_tho_cu(text, area) == {"tho_cu_m2": residential, "tho_cu_ratio": ratio}


# Four reviewed records, TWO independent patterns (each pair is a repost).
# Exact cause-bearing, PII-free fragments from the bound offline snapshots.
REVIEW_NOV01_AREA_SUFFIX_CASES = [
    (85527, "Dt: 21,5 x 117👉2517m2. CLN", 2517.0, 21.5, 117.0),
    (85432, "Dt: 21,5 x 117👉2517m2. CLN", 2517.0, 21.5, 117.0),
    (85590, "Dt 5 * 32; 147m; Tc 60m", 147.0, 5.0, 32.0),
    (85364, "Dt 5 * 32; 147m; Tc 60m", 147.0, 5.0, 32.0),
]


@pytest.mark.parametrize("listing_id,text,area,frontage,depth", REVIEW_NOV01_AREA_SUFFIX_CASES)
@pytest.mark.parametrize("text_field", ["title", "description"])
@pytest.mark.parametrize("structured_area", [False, True])
def test_review_nov01_declared_area_suffix_wins_over_rectangle(
        listing_id, text, area, frontage, depth, text_field, structured_area):
    raw = {"source": "facebook", "url": "https://example.invalid/area-suffix-control",
           "title": "Bán đất", text_field: text, "price_ty": 3.0}
    if structured_area:
        raw["area_m2"] = round(frontage * depth, 1)
    record = normalize_record(raw)
    assert record is not None
    assert record["area_m2"] == area
    assert record["frontage_m"] == frontage
    assert record["depth_m"] == depth
    assert record["price_per_m2"] == round(3000 / area, 3)
    assert record["measurement_provenance"]["area_m2"] == "declared_text"
    if area == 147.0:
        assert record["tho_cu_m2"] == 60.0
        assert record["tho_cu_ratio"] == round(60 / 147, 3)


@pytest.mark.parametrize("text,expected", [
    ("DT 5 x 32👉147m²", 147.0),
    ("DIỆN TÍCH 5 x 32; 147m; TC 60m", 147.0),
    ("DT 5 x 32; 147mv", 147.0),
    ("DT 5 x 32; 147 mét vuông", 147.0),
    ("DT 5 x 32; 147m", 147.0),
    ("DT 5 x 32; 147,5m; TC 60m", 147.5),
    ("DT 5 x 32; TC 60m", 160.0),
    ("DT 5 x 32👉60m2 thổ cư", 160.0),
    ("DT 5 x 32; 60m2 TC", 160.0),
    ("DT 5 x 32; 60m2 ODT", 160.0),
    ("DT 5 x 32; 147m2 sàn", 160.0),
    ("DT 5 x 32👉147m2 sử dụng", 160.0),
    ("DT 5 x 32; 147m2 xây dựng", 160.0),
    ("DT 5 x 32; 147m ngang", 160.0),
    ("DT 5 x 32; 147m3", 160.0),
    # Existing m2-as-frontage typo policy selects the later 6 x 20 pair;
    # this must not be reinterpreted as a declared total of 6 square meters.
    ("DT 5 x 32; 6m2 x 20m", 120.0),
    ("Đường 5 x 32; 147m", 160.0),
    ("DT 5 x 32; đường rộng 12m", 160.0),
    ("DT 5 x 32; cách chợ 147m", 160.0),
    ("DT 5 x 32, 147m2", 147.0),
    ("DT 5 x 32 = 147m2", 147.0),
    ("DT 5 x 32 (147m2)", 147.0),
])
def test_review_nov01_area_suffix_controls(text, expected):
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/area-suffix-control",
                               "title": "Bán đất", "description": text})
    assert record is not None and record["area_m2"] == expected


# Two independent reviewed phrases, not duplicated repost evidence.
REVIEW_NOV02_FUTURE_ASPHALT = [
    (85676, "Đường 7m thông chuẩn bị rải nhựa"),
    (85725, "Đường sắp đổ nhựa nhựa 6m, dân cư đông"),
]


@pytest.mark.parametrize("listing_id,text", REVIEW_NOV02_FUTURE_ASPHALT)
def test_review_nov02_future_asphalt_is_not_existing_surface(listing_id, text):
    from cleansing.feature_extractor import extract_road_type

    assert extract_road_type(text) == "unknown"


@pytest.mark.parametrize("listing_id,text", REVIEW_NOV02_FUTURE_ASPHALT)
@pytest.mark.parametrize("text_field", ["title", "description"])
def test_review_nov02_future_asphalt_full_normalization(listing_id, text, text_field):
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/road-control",
                               "title": "Bán đất", "area_m2": 100.0, "price_ty": 2.0,
                               text_field: text})
    assert record is not None
    assert record["road_type"] == "unknown"
    assert record["area_m2"] == 100.0
    assert record["price_ty"] == 2.0


@pytest.mark.parametrize("text,expected", [
    ("Duong 7m thong chuan bi rai nhua", "unknown"),
    ("Đường chuẩn bị đổ nhựa", "unknown"),
    ("Đường sắp rải nhựa 6m", "unknown"),
    ("Đường SẮP ĐỔ NHỰA NHỰA 6m", "unknown"),
    ("Đường sắp đổ asphalt", "unknown"),
    ("Đường đã rải nhựa 7m", "duong_nhua"),
    ("Đường vừa đổ nhựa 6m", "duong_nhua"),
    ("Đường nhựa 6m, sắp xây nhà", "duong_nhua"),
    ("Đường nhựa hiện hữu; đường khác sắp đổ nhựa", "duong_nhua"),
    ("Đường sắp đổ nhựa; đường nhựa hiện hữu", "duong_nhua"),
    ("Đường bê tông 7m thông chuẩn bị rải nhựa", "be_tong"),
    ("Đường đất 7m chuẩn bị rải nhựa", "duong_dat"),
    ("Đường sắp mở; đường nhựa thông 6m", "duong_nhua"),
    ("Đường 7m thông; chuẩn bị xây nhà. Đường nhựa", "duong_nhua"),
    ("Đường nhựa 6m gần chợ", "duong_nhua"),
    ("Cách đường nhựa 100m", "unknown"),
])
def test_review_nov02_future_asphalt_controls(text, expected):
    from cleansing.feature_extractor import extract_road_type

    assert extract_road_type(text) == expected


# Source-backed non-road usages: Bình Dương, nghỉ dưỡng, bán nhanh,
# đèn đường and accessibility descriptions are not street names.
# 85898/85711/85705 share a repost pattern, not independent evidence.
REVIEW_NOV03_NON_ROAD_NAMES = [
    (85813, "An Tây Bến Cát Bình Dương giáp ranh KCN Rạch Bắp", "", None),
    (85840, "đường bê tông ô tô tới đất, điện nước đèn đường tới đất", "", None),
    (85898, "nhà vườn nghỉ dưỡng hoặc đầu tư lâu dài", "", None),
    (85841, "Nhà cấp 4 Chánh Mỹ Thủ Dầu Một Bình Dương Vị trí gần trường Nguyễn Văn Cừ , Cầu Phú Cường , đường bê tông 4m", "", None),
    (85711, "nhà vườn nghỉ dưỡng hoặc đầu tư lâu dài", "", None),
    (85705, "nhà vườn nghỉ dưỡng hoặc đầu tư lâu dài", "", None),
    (85788, "Thủ Dầu Một Bình Dương Đất Chánh Mỹ cũ", "", None),
    (85792, "Đất Phú Cường sát bên Huỳnh Văn Cù gần cầu Phú Cường; đường xe ba gác", "", None),
    (85666, "Thủ Dầu Một Bình Dương Vị trí\n\nNhà nằm trong khu dân cư", "Đường Hồ Văn Cống, Phường Tương Bình Hiệp", "Ho Van Cong"),
    (85667, "Thủ Dầu Một Bình Dương Ngân hàng VIB thanh lý bán đấu giá", "", None),
    (85573, "GIẢM GIÁ BÁN NHANH LÔ ĐẤT; Đường bê tông 4,5m ô tô", "", None),
    (85527, "Vườn nghỉ dưỡng Phú An, P. Phú An; Đất mặt tiền đường đất xe ô tô", "", None),
]


@pytest.mark.parametrize("listing_id,text,address,expected", REVIEW_NOV03_NON_ROAD_NAMES)
def test_review_nov03_non_road_phrases_do_not_name_a_street(listing_id, text, address, expected):
    assert extract_road_name(" ".join(filter(None, [text, address]))) == expected


@pytest.mark.parametrize("listing_id,text,address,expected", REVIEW_NOV03_NON_ROAD_NAMES)
def test_review_nov03_non_road_phrases_full_normalization(listing_id, text, address, expected):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/non-road-phrase-control",
        "title": text, "address": address, "area_m2": 100.0, "price_ty": 2.0,
    })
    assert record is not None
    assert record["road_name"] == expected
    assert record["area_m2"] == 100.0
    assert record["price_ty"] == 2.0


@pytest.mark.parametrize("text,expected", [
    ("Binh   Duong Vi tri gan cho; Duong be tong", None),
    ("NHA VUON NGHI DUONG HOAC DAU TU LAU DAI", None),
    ("Dien nuoc den duong toi dat", None),
    ("Ban nhanh lo dat gia re", None),
    ("Đường xe ba gác", None),
    ("Đường xe 3 gác", None),
    ("Đường đất xe ô tô", None),
    ("Đường tới đất", None),
    ("Đường Dương Quảng Hàm", "Duong Quang Ham"),
    ("Đường Bình Dương", "Binh Duong"),
    ("Mặt tiền đường Bình Dương", "Binh Duong"),
    ("Đường Đất Đỏ", "Dat Do"),
    ("Đường Lò Đất", "Lo Dat"),
    ("Nhánh Hồ Văn Cống", "Ho Van Cong"),
    ("Bình Dương Đường Hồ Văn Cống", "Ho Van Cong"),
    ("Bán nhanh nhánh Hồ Văn Cống", "Ho Van Cong"),
    ("Bán nhanh; Đường Nguyễn Văn Trỗi", "Nguyen Van Troi"),
    ("Nghỉ dưỡng; Mặt tiền đường Hồ Văn Cống", "Ho Van Cong"),
    ("Đèn đường; Hẻm 232 Nguyễn Đức Thuận", "Hem 232 Nguyen Duc Thuan"),
    ("Bình Dương; cách đường Hồ Văn Cống 100m", None),
    ("Bình Dương; mặt tiền DX072, gần QL13", "DX72"),
])
def test_review_nov03_non_road_phrase_controls(text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("description,expected", [
    ("Đất Phú Cường sát bên Huỳnh Văn Cù gần cầu Phú Cường; đường xe ba gác", None),
    ("Mặt tiền đường Huỳnh Văn Cù", "Huynh Van Cu"),
    ("Bán đất thổ cư", "Huynh Van Cu"),
    ("Gần đường Huỳnh Văn Cù; mặt tiền đường Huỳnh Văn Cù", "Huynh Van Cu"),
])
def test_review_nov03_nearby_road_is_not_promoted_from_source_address(description, expected):
    # Full 85792 replay exposes a structured address naming the nearby road.
    record = normalize_record({
        "source": "guland", "url": "https://example.invalid/nearby-address-control",
        "title": "Bán đất", "description": description,
        "address": "Đường Huỳnh Văn Cù, Phường Thủ Dầu Một, TP. HCM\nĐường Huỳnh Văn Cù, Phường Phú Cường, Thành phố Thủ Dầu Một",
    })
    assert record is not None
    assert record["road_name"] == expected


@pytest.mark.parametrize("listing_id,text", [
    (83427, "Vị trí đẹp có đèn đường ban đêm"),
    (84620, "biệt thự sân vườn nghỉ dưỡng bao đẹp Khu biệt thự"),
    (84711, "GIẢM GIÁ BÁN NHANH LÔ ĐẤT"),
    (84911, "An Tây Bến Cát Bình Dương giáp ranh KCN Rạch Bắp"),
    (84913, "GIẢM GIÁ BÁN NHANH LÔ ĐẤT"),
    (86003, "Đất Phú Cường sát bên Huỳnh Văn Cù gần cầu Phú Cường; đường xe ba gác"),
    (85432, "Vườn nghỉ dưỡng Phú An, P. Phú An; Đất mặt tiền đường đất xe ô tô"),
])
def test_review_nov03_offline_collateral_non_road_phrases(listing_id, text):
    assert extract_road_name(text) is None


def test_review_nov03_85786_source_address_does_not_promote_a_road_30m_away():
    record = normalize_record({
        "source": "guland", "url": "https://example.invalid/nearby-85786-control",
        "title": "đường oto sát bên Hồ Văn Cống cách chỉ 30m",
        "description": "giá 2ty550 TL cách hồ văn cống 30m",
        "address": "Đường Hồ Văn Cống, Phường Chánh Hiệp, TP. HCM\nĐường Hồ Văn Cống, Phường Tương Bình Hiệp, Thành phố Thủ Dầu Một",
    })
    assert record is not None
    assert record["road_name"] is None


@pytest.mark.parametrize("text,expected", [
    # Redacted source clauses from 85782/85649, 85511, 85450 and 85023.
    ("Mặt tiền Nguyễn Văn Trỗi thông ra Đại Lộ Bình Dương", "Nguyen Van Troi"),
    ("Đất Mặt Tiền Đường lớn.", None),
    ("Phú Lợi nhánh Nguyễn Bình đường nhựa thông", "Nguyen Binh"),
    ("ĐẤT MẶT TIỀN ĐƯỜNG ĐX-008, PHƯỜNG PHÚ MỸ", "DX8"),
    ("Đường Nguyễn Văn Trỗi thông tới chợ", "Nguyen Van Troi"),
    ("Đường Nguyễn Văn Trỗi nối ra đại lộ", "Nguyen Van Troi"),
    ("Đường Dương Quảng Hàm", "Duong Quang Ham"),
    ("Đường Bình Dương", "Binh Duong"),
    ("Đường Nguyễn Bình", "Nguyen Binh"),
    ("Bình Dương Đường Hồ Văn Cống", "Ho Van Cong"),
    ("Gần đường ĐX-008", None),
    ("Mặt tiền ĐT-7A", "DT7A"),
    ("Đường DT-160m2", None),
    ("Đường Lớn Nguyễn Văn Trỗi", None),
])
def test_review_nov04_road_names_preserve_boundaries_and_hyphenated_codes(text, expected):
    assert extract_road_name(text) == expected
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/road-nov04",
        "title": text, "price_ty": 2.0, "area_m2": 100.0,
    })
    assert record is not None and record["road_name"] == expected


# 2026-11-04 road_type: independent source patterns 85840 and 85788.
# The latter needs the exact locality/title boundary absent from its issue excerpt.
NOV04_ROAD_SURFACE_CASES = [
    (85840, "đường bê tông ô tô tới đất", "be_tong"),
    (85788, "Chánh Mỹ Thành phố Thủ Dầu Một Bình Dương Đất Chánh Mỹ cũ; Đường nhựa thông; Cách chợ Chánh Mỹ 300m", "duong_nhua"),
]


@pytest.mark.parametrize("listing_id,text,expected", NOV04_ROAD_SURFACE_CASES)
def test_review_nov04_explicit_road_surface_wins_false_access_or_locality(listing_id, text, expected):
    from cleansing.feature_extractor import extract_road_type
    assert extract_road_type(text) == expected
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/road-surface-nov04",
        "title": text, "description": "", "price_ty": 2.0, "area_m2": 100.0,
    })
    assert record is not None and record["road_type"] == expected


@pytest.mark.parametrize("text,expected", [
    ("Bình Dương đất Chánh Mỹ", "unknown"),
    ("BINH DUONG DAT CHANH MY; duong nhua thong", "duong_nhua"),
    ("Bình Dương Đất mặt tiền đường đất 4m", "duong_dat"),
    ("đường đất 4m chuẩn bị rải nhựa", "duong_dat"),
    ("Đường bê tông 4m ô tô vào tận đất", "be_tong"),
    ("Đường bê tông, xe hơi vào tận đất", "be_tong"),
    ("duong betong o to toi dat", "be_tong"),
    ("Đường ô tô tới đất", "hem_xe_hoi"),
    ("Hẻm xe hơi; đường bê tông", "hem_xe_hoi"),
    ("Tường bê tông; ô tô tới đất", "hem_xe_hoi"),
    ("Gần đường bê tông; ô tô tới đất", "hem_xe_hoi"),
    ("Cách đường bê tông 30m; ô tô tới đất", "hem_xe_hoi"),
    ("Đường bê tông, hẻm xe máy", "hem_xe_may"),
    ("Đường bê tông xe ba gác", "hem_ba_gac"),
    ("Đường nhựa thông", "duong_nhua"),
    ("Đường bê tông", "be_tong"),
    ("Mặt tiền kinh doanh đường nhựa", "mat_tien_kinh_doanh"),
])
def test_review_nov04_road_surface_negative_near_miss_and_positive_controls(text, expected):
    from cleansing.feature_extractor import extract_road_type
    assert extract_road_type(text) == expected


# Differential cohort: every additional changed record has explicit concrete
# access-road evidence. 83941/84229, 84075/84347 and 85898/85711/85705
# are repost families, not independent confirmations.
@pytest.mark.parametrize("listing_id,text", [
    (83701, "duong be tong 4m, o to vao tan noi"),
    (83941, "duong be tong 5m o to toi dat"),
    (84229, "duong be tong 5m o to toi dat"),
    (84075, "duong be tong 4,5m o to toi nha"),
    (84347, "duong be tong 4,5m o to toi nha"),
    (85898, "duong be tong, xe hoi vao tan dat, di lai vi vu thoai mai"),
    (85711, "duong be tong, xe hoi vao tan dat, di lai vi vu thoai mai"),
    (85705, "duong be tong, xe hoi vao tan dat, di lai vi vu thoai mai"),
])
def test_review_nov04_road_surface_differential_source_controls(listing_id, text):
    from cleansing.feature_extractor import extract_road_type
    assert extract_road_type(text) == "be_tong"
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/concrete-surface-cohort",
        "title": text, "description": "", "price_ty": 2.0, "area_m2": 100.0,
    })
    assert record is not None and record["road_type"] == "be_tong"


# 2026-11-05: exact PII-free measurement fragments from 86216, 85902, 86003.
@pytest.mark.parametrize("text,expected", [
    ("Diện tích: 20m x 60m tổng 1.275m²_ thổ cư 460m2", 1275.0),
    ("Diện tích 4.5x 26.5. thổ cư 70m. Tổng diện tích sổ hồng  118m2", 118.0),
    ("DT 132m2; tổng diện tích 132.3m2 , thổ cư 90m2", 132.3),
])
def test_review_nov05_explicit_land_total_beats_dimensions_or_rounded_label(text, expected):
    from cleansing.feature_extractor import extract_area
    assert extract_area(text) == expected
    assert parse_facebook_post(text)["area_m2"] == expected


@pytest.mark.parametrize("title,description,structured,expected", [
    ("BÁN BIỆT THỰ 1.275M²_ HIỆP THÀNH",
     "Diện tích: 20m x 60m tổng 1.275m²_ thổ cư 460m2. Giá 9,4triệu/m.",
     {}, 1275.0),
    ("Diện tích 4.5x 26.5. thổ cư 70m. Tổng",
     "Diện tích 4.5x 26.5. thổ cư 70m. Tổng diện tích sổ hồng  118m2",
     {}, 118.0),
    ("DT 132m2", "tổng diện tích 132.3m2 , thổ cư 90m2; Giá chủ cần bán giảm còn 1,6tỷ",
     {"area_m2": 132.0, "price_ty": 1.6, "price_per_m2": 12.12}, 132.3),
])
def test_review_nov05_normalizer_uses_explicit_land_total(title, description, structured, expected):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/declared-land-total",
        "title": title, "description": description, **structured,
    })
    assert record is not None
    assert record["area_m2"] == expected
    assert record["measurement_provenance"]["area_m2"] == "declared_text"


def test_review_nov05_unit_asking_price_uses_final_land_total_86216():
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/declared-total-unit-price",
        "title": "BÁN BIỆT THỰ 1.275M²_ HIỆP THÀNH",
        "description": "Diện tích: 20m x 60m tổng 1.275m²_ thổ cư 460m2. Giá 9,4triệu/m.",
    })
    assert record is not None
    assert record["price_ty"] == pytest.approx(11.985)
    assert record["price_per_m2"] == 9.4
    assert record["frontage_m"] == 20.0
    assert record["depth_m"] == 60.0
    assert record["tho_cu_m2"] == 460.0


@pytest.mark.parametrize("text,expected", [
    ("DT 5x20; tổng diện tích sổ hồng 98m2", 98.0),
    ("DT 5x20; TỔNG DIỆN TÍCH SỔ HỒNG: 98M²", 98.0),
    ("DT 5x20; tong dien tich so hong 98m2", 98.0),
    ("DT 5x20; tổng 98m2_ thổ cư 60m2", 98.0),
    ("DT 5x20; tổng diện tích sàn 240m2", 100.0),
    ("DT 5x20; tổng diện tích xây dựng 80m2", 100.0),
    ("DT 5x20; tổng diện tích sử dụng 240m2", 100.0),
    ("DT 5x20; tổng thổ cư 60m2", 100.0),
    ("DT 5x20; đường bê tông 6m", 100.0),
    ("DT 5x20; tổng diện tích sổ hồng 5m x 20m", 100.0),
    ("DT 5x20; tổng diện tích sổ hồng 98m2abc", 100.0),
    ("DT 5x20; tổng diện tích sổ hồng 0m2", 100.0),
    ("DT 5x20; tổng diện tích sổ hồng 100000m2", 100.0),
    ("DT 5x20; tổng 98m2 thổ cư", 100.0),
    ("DT 5x20; tổng 98m2 sàn", 100.0),
    ("DT 5x20; tổng dt 98m2", 98.0),
    ("DT 5x20; tổng diện tích 98,5m2", 98.5),
])
def test_review_nov05_total_land_area_positive_negative_near_miss_controls(text, expected):
    from cleansing.feature_extractor import extract_explicit_land_total
    # This gate recognizes only an explicit LAND total, not every old fallback.
    # Missing title made the original normalization fixture invalid; the new
    # helper's near-miss contract must not test unrelated pre-existing fallbacks.
    assert extract_explicit_land_total(text) == (None if expected == 100.0 else expected)


@pytest.mark.parametrize("title,description,structured,area,price,ppm,ratio", [
    ("BÁN BIỆT THỰ 1.275M²_ HIỆP THÀNH",
     "Diện tích: 20m x 60m tổng 1.275m²_ thổ cư 460m2. Giá 9,4triệu/m.",
     {}, 1275.0, 11.985, 9.4, 0.361),
    ("Diện tích 4.5x 26.5. thổ cư 70m. Tổng",
     "Diện tích 4.5x 26.5. thổ cư 70m. Tổng diện tích sổ hồng  118m2",
     {"price_ty": 2.45}, 118.0, 2.45, 20.763, 0.593),
    ("DT 132m2", "tổng diện tích 132.3m2 , thổ cư 90m2; Giá chủ cần bán giảm còn 1,6tỷ",
     {"area_m2": 132.0, "price_ty": 1.6, "price_per_m2": 12.12}, 132.3, 1.6, 12.094, 0.680),
])
def test_review_nov05_land_total_dependent_values_stay_consistent(title, description, structured, area, price, ppm, ratio):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/land-total-dependent-values",
        "title": title, "description": description, **structured,
    })
    assert record is not None
    assert record["area_m2"] == area
    assert record["price_ty"] == pytest.approx(price)
    assert record["price_per_m2"] == pytest.approx(ppm)
    assert record["tho_cu_ratio"] == pytest.approx(ratio)


@pytest.mark.parametrize("text,expected", [
    ("DT 5x20; tổng diện tích sổ hồng 98m2", 98.0),
    ("DT 5x20; tổng diện tích sàn 240m2", 100.0),
    ("DT 5x20; tổng diện tích xây dựng 80m2", 100.0),
    ("DT 5x20; tổng diện tích sử dụng 240m2", 100.0),
    ("DT 5x20; tổng thổ cư 60m2", 100.0),
    ("DT 5x20; đường bê tông 6m", 100.0),
])
def test_review_nov05_land_total_full_normalization_controls(text, expected):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/land-total-full-controls",
        "title": "Bán đất", "description": text,
    })
    assert record is not None and record["area_m2"] == expected


# 2026-11-06: two distinct source patterns, not duplicate repost evidence.
NOV06_EXPLICIT_ASPHALT_CASES = [
    (86035, "Đất Tân Định gần Trường Thỏ Ngọc. 1/đường Babanxi Cầu Mắm; Đường nhựa 6m", "be_tong"),
    (86343, "Bán đất Chánh Mỹ. Thủ Dầu Một. Đường nhựa xe oto thông", "hem_xe_hoi"),
]


@pytest.mark.parametrize("listing_id,text,before", NOV06_EXPLICIT_ASPHALT_CASES)
def test_review_nov06_explicit_asphalt_beats_weak_access_in_parser(listing_id, text, before):
    from cleansing.feature_extractor import extract_road_type
    assert extract_road_type(text) == "duong_nhua"
    assert parse_facebook_post(text)["road_type"] == "duong_nhua"


@pytest.mark.parametrize("listing_id,text,before", NOV06_EXPLICIT_ASPHALT_CASES)
@pytest.mark.parametrize("placement", ["title", "description", "repeated"])
def test_review_nov06_explicit_asphalt_full_normalization(listing_id, text, before, placement):
    raw = {
        "source": "facebook", "url": "https://example.invalid/asphalt-evidence-control",
        "title": "Bán đất", "description": "", "default_area": "Thủ Dầu Một",
        "price_ty": 2.0, "area_m2": 100.0,
    }
    if placement == "repeated":
        raw.update(title=text, description=text)
    else:
        raw[placement] = text
    record = normalize_record(raw)
    assert record is not None
    assert record["road_type"] == "duong_nhua"
    assert record["area_m2"] == 100.0
    assert record["price_ty"] == 2.0
    assert record["price_per_m2"] == 20.0
    assert record["road_tier"] == 3  # Surface evidence does not promote road tier.
    assert record["ward"] == ("Tân Định" if listing_id == 86035 else "Chánh Mỹ")


@pytest.mark.parametrize("text,expected", [
    ("1/đường Babanxi; đường nhựa 6m", "duong_nhua"),
    ("1/DX072; DUONG NHUA 6M", "duong_nhua"),
    ("Đường nhựa 6m ô tô vào tận đất", "duong_nhua"),
    ("DUONG NHUA XE HOI THONG", "duong_nhua"),
    ("Đường ô tô tới đất; đường nhựa 6m", "duong_nhua"),
    ("Đường bê tông ô tô tới đất", "be_tong"),
    ("1/DX072 đường oto", "be_tong"),
    ("1/đường Babanxi; gần đường nhựa 6m", "be_tong"),
    ("1/đường Babanxi; cách đường nhựa 30m", "be_tong"),
    ("1/đường Babanxi; sát đường nhựa 6m", "be_tong"),
    ("1/đường Babanxi; đường sắp đổ nhựa", "be_tong"),
    ("1/đường Babanxi; mái nhựa", "be_tong"),
    ("Đường ô tô tới đất", "hem_xe_hoi"),
    ("Đường ô tô tới đất; gần đường nhựa 6m", "hem_xe_hoi"),
    ("Đường ô tô tới đất; cách đường nhựa 30m", "hem_xe_hoi"),
    ("Đường ô tô tới đất; sát đường nhựa 6m", "hem_xe_hoi"),
    ("Đường ô tô tới đất; đường sắp đổ nhựa", "hem_xe_hoi"),
    ("Đường ô tô tới đất; mái nhựa", "hem_xe_hoi"),
    ("Hẻm xe hơi; đường nhựa 6m", "hem_xe_hoi"),
    ("Đường nhựa; hẻm ô tô", "hem_xe_hoi"),
    ("Đường nhựa; hẻm xe máy", "hem_xe_may"),
    ("Đường nhựa xe ba gác", "hem_ba_gac"),
    ("Mặt tiền kinh doanh đường nhựa", "mat_tien_kinh_doanh"),
    ("Đường nhựa thông", "duong_nhua"),
    ("Đường đất 4m chuẩn bị lên nhựa", "duong_dat"),
    ("Đường bê tông 6m", "be_tong"),
])
def test_review_nov06_explicit_asphalt_controls(text, expected):
    from cleansing.feature_extractor import extract_road_type
    assert extract_road_type(text) == expected
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/asphalt-near-miss-control",
        "title": "Bán đất", "description": text, "price_ty": 2.0, "area_m2": 100.0,
    })
    assert record is not None and record["road_type"] == expected
    assert record["area_m2"] == 100.0 and record["price_ty"] == 2.0


# Synthetic frontage/access-road scope controls; no contact/source identifiers.
@pytest.mark.parametrize("text,expected", [
    ("1/DX072; đường nhựa 6m xe ô tô thông", "duong_nhua"),
    ("ĐƯỜNG NHỰA 6M, Ô TÔ VÀO TẬN ĐẤT", "duong_nhua"),
    ("1/DX072; đường bê tông 4m; đường nhựa lớn bên ngoài", "be_tong"),
    ("Đường bê tông ô tô tới đất; đường nhựa lớn bên ngoài", "be_tong"),
    ("Đường ô tô tới đất; từ đường nhựa đi vào 30m", "hem_xe_hoi"),
    ("Đường ô tô tới đất; ra đường nhựa 30m", "hem_xe_hoi"),
    ("1/DX072; nhánh đường nhựa", "be_tong"),
    ("1/DX072; đường vào gần đường nhựa", "be_tong"),
    ("1/DX072; kế bên đường nhựa", "be_tong"),
    ("Đường ô tô tới đất; sát bên đường nhựa", "hem_xe_hoi"),
    ("1/đường nhựa 6m", "be_tong"),
    ("Đường ô tô tới đất; đường nhựa cách 30m", "hem_xe_hoi"),
    ("1/DX072; dự kiến đường nhựa 6m", "be_tong"),
    ("Đường ô tô tới đất; đường nhựa dự kiến 6m", "hem_xe_hoi"),
    ("1/DX072; đường nhựa; hẻm xe máy", "be_tong"),
    ("1/DX072; đường nhựa; hẻm ô tô", "be_tong"),
    ("1/DX072; đường đất hiện hữu, đường nhựa quy hoạch", "be_tong"),
    ("Đường ô tô tới đất; đường nhựa quy hoạch", "hem_xe_hoi"),
])
def test_review_nov18_asphalt_frontage_scope_controls(text, expected):
    from cleansing.feature_extractor import extract_road_type
    assert extract_road_type(text) == expected
    assert parse_facebook_post(text)["road_type"] == expected
    record = normalize_record({
        "url": "synthetic-asphalt-frontage-control",
        "source": "facebook", "title": "Bán đất", "description": text,
        "price_ty": 2.0, "area_m2": 100.0,
    })
    assert record is not None and record["road_type"] == expected
    assert record["price_ty"] == 2.0 and record["area_m2"] == 100.0


@pytest.mark.parametrize("placement", ["title", "description", "repeated"])
def test_review_nov18_clean_85405_explicit_frontage_replay(placement):
    # Offline differential: historical "ok" review missed this surface/access mix.
    text = "ĐƯỜNG NHỰA 4M. Trước đất nhựa 4m, xe hơi vào tận nơi."
    raw = {
        "source": "facebook", "url": "synthetic-clean-frontage-control",
        "title": "Bán đất", "description": "", "price_ty": 2.0, "area_m2": 100.0,
    }
    if placement == "repeated":
        raw.update(title=text, description=text)
    else:
        raw[placement] = text
    record = normalize_record(raw)
    assert record is not None and record["road_type"] == "duong_nhua"
    assert record["price_ty"] == 2.0 and record["area_m2"] == 100.0
    assert record["price_per_m2"] == 20.0


@pytest.mark.parametrize("text,expected", [
    ("1/DX072; cách mặt tiền đường nhựa 30m", "be_tong"),
    ("Đường ô tô tới đất; gần trục đường nhựa 6m", "hem_xe_hoi"),
    ("Đường ô tô tới đất; đường nhựa lớn cách đất 30m", "hem_xe_hoi"),
])
def test_review_nov18_asphalt_main_road_distance_controls(text, expected):
    from cleansing.feature_extractor import extract_road_type
    assert extract_road_type(text) == expected
    record = normalize_record({
        "source": "facebook", "url": "synthetic-main-road-distance-control",
        "title": "Bán đất", "description": text, "price_ty": 2.0, "area_m2": 100.0,
    })
    assert record is not None and record["road_type"] == expected


# Reviewed 20261120/21: 88811/88661 repeat one CTA pattern, not independent
# evidence. 88737 includes the whole short candidate chain from its offline
# snapshot: rejecting only the first false name exposes the later candidates.
NOV21_NON_NAME_CASES = [
    (88811, "Nhanh tay còn kịp .\nBán nhà 1ty8 tại trung tâm Thành Phố mới Bình Dương"),
    (88661, "Nhanh tay còn kịp .\nBán nhà 1ty8 tại trung tâm Thành Phố mới Bình Dương"),
    (88737, "Bán lỗ luôn nhanh thì còn\nDT 7x13=81 m2 tc fun\n"
     "Đường xe tải vào tận nơi, đèn đường điên nước đầy đủ\n"
     "Giá 1 tỷ 100 triệu (nhanh gọn có bớt)"),
    (88676, "đường đất rộng 8m, đường thông vô kho lúa\n"
     "Gần nhiều công ty, đường sắp lên nhựa."),
    (88442, "Đường đất xe oto 4m cách ngã tư Phú Thứ chỉ hơn 400m.\n"
     "Đất mặt tiền rạch phù hợp làm nhà vườn nghỉ dưỡng."),
]


@pytest.mark.parametrize("listing_id,text", NOV21_NON_NAME_CASES)
def test_review_nov21_descriptions_are_not_road_names(listing_id, text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("placement", ["title", "description", "repeated"])
@pytest.mark.parametrize("listing_id,text", NOV21_NON_NAME_CASES)
def test_review_nov21_non_name_chain_through_normalization(listing_id, text, placement):
    raw = {
        "source": "facebook", "url": "synthetic-nov21-road-non-name",
        "title": "Bán đất", "description": "", "price_ty": 2.0, "area_m2": 100.0,
    }
    if placement == "repeated":
        raw.update(title=text, description=text)
    else:
        raw[placement] = text
    record = normalize_record(raw)
    assert record is not None and record["road_name"] is None


@pytest.mark.parametrize("text,expected", [
    ("Nhanh tay còn kịp", None),
    ("Bán lỗ nhanh thì còn", None),
    ("Giá 1 tỷ 100 triệu (nhanh gọn có bớt)", None),
    ("Đường xe tải vào tận nơi", None),
    ("Đường sắp lên nhựa", None),
    ("Mặt tiền rạch phù hợp làm nhà vườn", None),
    # Near misses: branch-road labels and real street names must survive.
    ("Nhánh Tây Côn", "Tay Con"),
    ("Nhánh Thi Sách", "Thi Sach"),
    ("Đường Rạch Bùng Binh", "Rach Bung Binh"),
    ("Đường Xe Tải", "Xe Tai"),
    ("Đường Bình Dương", "Binh Duong"),
    ("Nhánh đường Hồng Hà", "Hong Ha"),
    ("Đường Nguyễn Bình đường nhựa", "Nguyen Binh"),
    ("Nhanh tay còn kịp. Mặt tiền đường Hồng Hà", "Hong Ha"),
    ("Đường sắp lên nhựa. Mặt tiền DX072", "DX72"),
    ("Mặt tiền rạch phù hợp làm nhà vườn. Đường Hồng Hà", "Hong Ha"),
    ("Đường Hồng Hà. Nhanh gọn có bớt", "Hong Ha"),
])
def test_review_nov21_non_name_boundaries_preserve_named_roads(text, expected):
    assert extract_road_name(text) == expected


# 20261122 non-asking-price batch: duplicate 89043/88874 is one pattern.
NON_ASKING_NOV22_CASES = [
    (89043, "Rồi lô 750 triệu đã bay màu\n còn lại 850 triệu . Chỉ cần sẵn 250 triệu mua được", 0.85),
    (88874, "Rồi lô 750 triệu đã bay màu\n còn lại 850 triệu . Chỉ cần sẵn 250 triệu mua được", 0.85),
    (89023, "Mua 2ty bán 950tr để sửa lý công việc\nBạn nhờ bán lô đất bằng giá đang vay gan hàng", 0.95),
    (88737, "Chủ vừa mua 1.2 tỉ cần mua lô lớn hơn\nGiá 1 tỷ 100 triệu (nhanh gọn có bớt)", 1.1),
]


@pytest.mark.parametrize("listing_id,text,expected", NON_ASKING_NOV22_CASES)
def test_nov22_non_asking_amounts_before_current_price(listing_id, text, expected):
    from cleansing.feature_extractor import extract_price
    assert extract_price(text) == expected


@pytest.mark.parametrize("listing_id,text,expected", NON_ASKING_NOV22_CASES)
def test_nov22_non_asking_amounts_through_facebook_title(listing_id, text, expected):
    # Facebook's visible title may duplicate the full post or end at first line.
    assert parse_facebook_post(text)["price_total"] == expected


@pytest.mark.parametrize("listing_id,text,expected", NON_ASKING_NOV22_CASES)
def test_nov22_non_asking_amounts_through_normalization(listing_id, text, expected):
    title = text.split("\n", 1)[0]
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/non-asking-price",
        "title": title, "description": text,
    })
    assert record is not None and record["price_ty"] == expected


@pytest.mark.parametrize("text,expected", [
    ("Chủ đã mua 2 tỷ, nay bán 950 triệu", 0.95),
    ("Chu vua mua 1.2 ty\nGia 1 ty 100 trieu", 1.1),
    ("MUA 2TỶ BÁN 950TR", 0.95),
    ("Mua 2 tỷ 500 triệu bán 950 triệu", 0.95),
    ("Mua 850 triệu bán 950 triệu", 0.95),
    ("Lo 750 trieu da bay mau\ncon lai 850 trieu", 0.85),
    ("Lô 750 triệu đã bán, lô còn lại giá 850 triệu", 0.85),
    ("Nền 750 triệu bán rồi; còn lại 850 triệu", 0.85),
    ("Căn 2 tỷ 500 triệu đã bán; căn còn lại 950 triệu", 0.95),
    ("Lô 750 triệu đã bán", None),
    ("Chủ vừa mua 1.2 tỷ", None),
    ("Mua 2 tỷ bán 950 triệu; trả trước 250 triệu", 0.95),
])
def test_nov22_explicit_historical_and_sold_price_variants(text, expected):
    from cleansing.feature_extractor import extract_price
    assert extract_price(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("Lô 750 triệu đang bán, còn lại 850 triệu", 0.75),
    ("Lô 750 triệu chưa bán; còn lại 850 triệu", 0.75),
    ("Lô 750 triệu bán nhanh", 0.75),
    ("Mua 2 tỷ", 2.0),
    ("Cần mua 2 tỷ, bán kính 950m", 2.0),
    ("Mua 2 tỷ, bán hàng thuận tiện", 2.0),
    ("Giá 2 tỷ; chủ vừa mua xe 950 triệu", 2.0),
    ("Giá 750 triệu, lô bên cạnh đã bán 850 triệu", 0.75),
    ("Giá 750 triệu, đã bán nhiều lô", 0.75),
    ("Giá 7 tỷ 2", 7.2),
    ("Giá 1 tỷ 100 triệu", 1.1),
    ("Giá 850 triệu, trả trước 250 triệu", 0.85),
    ("Giảm còn 1 tỷ 100 triệu", 1.1),
    ("Lô 750 triệu sắp bay màu", 0.75),
])
def test_nov22_non_asking_price_near_misses_keep_current_offer(text, expected):
    from cleansing.feature_extractor import extract_price
    assert extract_price(text) == expected


# Two independent reviewed road-name patterns, not repost evidence.
ROAD_NOV23_CASES = [
    (89167, "từ 3ty6 giảm còn 2ty8 nhanh mới còn ạ\nNgộp Bank - Rẻ Nhất Khu\n"
     "Bán Đất Tặng Nhà C4 Mặt Tiền Phan Bội Châu P Thủ Dầu Một Tp HCM", "Phan Boi Chau"),
    (88781, "Bán Đất 150m2 có sẵn 150 m2 thổ cư giá 2.9 tỷ tại Đường DC 82 "
     "Phường Phú Tân Thành phố Thủ Dầu Một Bình Dương", "DC82"),
]


@pytest.mark.parametrize("listing_id,text,expected", ROAD_NOV23_CASES)
def test_nov23_reviewed_street_not_sale_cta_or_missing_code(listing_id, text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("listing_id,text,expected", ROAD_NOV23_CASES)
def test_nov23_reviewed_street_through_full_normalization(listing_id, text, expected):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/road-nov23",
        "title": text.split("\n", 1)[0], "description": text,
    })
    assert record is not None and record["road_name"] == expected


@pytest.mark.parametrize("text,expected", [
    ("nhanh mới còn ạ", None),
    ("nhanh moi con a\nMặt tiền Phan Bội Châu", "Phan Boi Chau"),
    ("NHANH MỚI CÒN Ạ\nĐường Lê Hồng Phong", "Le Hong Phong"),
    ("Nhanh mới còn ạ\nGần đường Phan Bội Châu", None),
    ("Nhánh Hồng Hà", "Hong Ha"),
    ("Nhánh Mới Phú Lợi", "Moi Phu Loi"),
    ("Đường Mới Phú Lợi", "Moi Phu Loi"),
    ("Mặt tiền Phan Bội Châu P Thủ Dầu Một Tp HCM", "Phan Boi Chau"),
    ("Nhánh Phan Bội Châu", "Phan Boi Chau"),
])
def test_nov23_sale_cta_boundary_preserves_real_branch_names(text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("Đường DC82", "DC82"),
    ("Mặt tiền DC 82", "DC82"),
    ("MT đường dc-0082", "DC82"),
    ("Nhánh DC 82", "DC82"),
    ("Gần đường DC82", None),
    ("Cách DC 82 50m", None),
    ("Đường thông từ DC82 xuống ĐH609", None),
    ("DC82: 400m", None),
    ("DC82", None),
    ("Lô DC82 diện tích 150m2", None),
    ("DC 82m2", None),
    ("Mặt tiền DC82abc", None),
    ("Đường DC 82m2", None),
    ("Đường Hồng Hà; gần DC82", "Hong Ha"),
    ("Mặt tiền D12; gần đường DC82", "D12"),
    ("Đường ĐT7A", "DT7A"),
    ("Nhánh DH609", "DH609"),
])
def test_nov23_dc_code_requires_road_label_not_proximity_or_lot_code(text, expected):
    assert extract_road_name(text) == expected


# 20261122-150048:89070:price_ty; #88625 is the same repost pattern,
# not independent evidence. The source title is a prefix cut at #7tỷ.
NOV24_PRICE_DESCRIPTION = (
    "600m2 đất trung tâm Hiệp Thành ( Phú Lợi , Tp HCM mới ) "
    "đường nhựa 6m thông luôn mà giá chỉ có  #7tỷ2 . Chỉ có #7tỷ2 thôi\n"
    "Tính ra chỉ #12tr/m2"
)
NOV24_PRICE_TITLE = NOV24_PRICE_DESCRIPTION.split("2 . Chỉ có", 1)[0]


def test_nov24_reviewed_89070_truncated_title_preserves_complete_price():
    from cleansing.feature_extractor import extract_all

    assert NOV24_PRICE_TITLE.endswith("#7tỷ")
    assert extract_all(NOV24_PRICE_TITLE, NOV24_PRICE_DESCRIPTION)["price_total"] == 7.2


def test_nov24_reviewed_89070_full_normalization_repairs_dependent_unit_price():
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/nov24-price",
        "title": NOV24_PRICE_TITLE, "description": NOV24_PRICE_DESCRIPTION,
    })
    assert record is not None
    assert record["price_ty"] == 7.2
    assert record["area_m2"] == 600
    assert record["price_per_m2"] == 12


@pytest.mark.parametrize("title,description,expected", [
    ("Đất giá #7tỷ", "Đất giá #7tỷ2 . Chỉ có #7tỷ2 thôi", 7.2),
    ("DAT GIA #7TY", "DAT GIA #7TY2 . CHI CO #7TY2 THOI", 7.2),
    ("Đất giá 7tỉ", "Đất giá 7tỉ2 chốt", 7.2),
    ("Đất giá 7ty", "Đất giá 7ty25 chốt", 7.25),
    ("Đất giá 7ty", "Đất giá 7ty250tr chốt", 7.25),
    ("Đất giá 7 tỷ", "Đất giá 7 tỷ05 chốt", 7.05),
    ("Đất giá 7 tỷ", "Đất giá 7 tỷ0 chốt", 7.0),
    ("  Đất giá #7tỷ  ", " Đất giá #7tỷ2 chốt", 7.2),
    # Different surrounding content or a distinct amount is not truncation.
    ("Đất giá 7 tỷ", "Giá 7 tỷ 2", 7.0),
    ("Đất giá 7 tỷ", "Đất giá 7 tỷ. Nay giá 7 tỷ 2", 7.0),
    ("Đất giá 7 tỷ", "Đất giá 7 tỷ 2 phòng ngủ. Giá 7 tỷ 2", 7.0),
    ("Đất giá 7 tỷ", "Đất giá 7 tỷ2m2. Giá 7 tỷ 2", 7.0),
    ("Đất giá 7 tỷ", "Đất giá 7 tỷ2 m2. Giá 7 tỷ 2", 7.0),
    ("Đất giá 7 tỷ", "Đất giá 7 tỷ2xx", 7.0),
    ("Đất giá 7 tỷ", "Đất giá 7 tỷ2abc. Giá 7 tỷ 2", 7.0),
    ("Đất giá 7 tỷ", "Đất giá 7 tỷ2500 chốt", 7.0),
    ("Đất giá 7 tỷ", "Đất giá 7 tỷ. Chỉ có 8 tỷ", 7.0),
    ("Đất giá 7 tỷ", "Đất giá 7 tỷ. Chỉ có 9 tỷ", 7.0),
    ("Đất giá 7 tỷ", "Giá 9 tỷ", 9.0),
    ("Đất giá 7 tỷ", "Đất giá 7 tỷ", 7.0),
    ("Đất giá 7.2 tỷ", "Đất giá 7.2 tỷ5 chốt", 7.2),
    ("Đất giá 7 tỷ", "", 7.0),
    ("", "Đất giá 7 tỷ 2", 7.2),
])
def test_nov24_compact_price_continuation_requires_exact_prefix(title, description, expected):
    from cleansing.feature_extractor import extract_all

    assert extract_all(title, description)["price_total"] == expected


def test_nov24_complete_price_does_not_override_explicit_source_badge():
    from cleansing.feature_extractor import extract_all

    assert extract_all(
        NOV24_PRICE_TITLE, NOV24_PRICE_DESCRIPTION, source_price_str="7 tỷ",
    )["price_total"] == 7.0


# Two independent 20261127 reviewed descriptor patterns. Fragments are
# contact-redacted; no seller name from the original generic-name capture.
NOV27_ROAD_DESCRIPTOR_CASES = [
    (89745, "Đường bagac qu", "Đường bagac quá rẻ luôn"),
    (89923, "Bán nhà c4 MT 385 Phu Hoa. đường nhựa 6m thông - 5x20 - 3tỷ hơn xíu",
     "Mt kd nhỏ lẻ ok"),
]


@pytest.mark.parametrize("listing_id,title,description", NOV27_ROAD_DESCRIPTOR_CASES)
def test_nov27_reviewed_access_or_sales_descriptor_is_not_street_name(listing_id, title, description):
    assert extract_road_name(title + "\n" + description) is None


@pytest.mark.parametrize("listing_id,title,description", NOV27_ROAD_DESCRIPTOR_CASES)
def test_nov27_reviewed_descriptors_through_full_normalization(listing_id, title, description):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/nov27-road-descriptor",
        "title": title, "description": description,
    })
    assert record is not None and record["road_name"] is None


@pytest.mark.parametrize("text", [
    "Đường bagac quá rẻ luôn",
    "Đường ba gác thông",
    "Đường BA GAC",
    "Hẻm bagac thông",
    "MT kd nhỏ lẻ ok",
    "Mặt tiền kinh doanh nhỏ lẻ tốt",
])
def test_nov27_descriptor_spelling_and_access_variants_are_not_names(text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("text,expected", [
    ("Đường bagac quá rẻ luôn; đường Hồng Hà", "Hong Ha"),
    ("Mt kd nhỏ lẻ ok; đường Lê Hồng Phong", "Le Hong Phong"),
    ("Đường bagac thông; cách đường Hồng Hà 50m", None),
    ("Mt kd nhỏ lẻ ok; gần đường Lê Hồng Phong", None),
    ("Đường Kinh Bắc", "Kinh Bac"),
    ("Đường Nguyễn Văn Tài", "Nguyen Van Tai"),
    ("Đường Ba Cu", "Ba Cu"),
    ("Nhánh Tài Lộc", "Tai Loc"),
    ("Đường Lê Hồng Phong", "Le Hong Phong"),
    ("Mặt tiền DT744", "DT744"),
])
def test_nov27_descriptor_guard_preserves_real_and_proximity_only_roads(text, expected):
    assert extract_road_name(text) == expected


# 20261128-150045:90072/90070/90087:road_name. Independent redacted
# local numbered-street patterns; padded codes are not area measurements.
AN_TAY_ROAD_CASES = [
    (90072, "Vị trí đường An Tây 046 ra chợ An Tây", "An Tay 046"),
    (90070, "Vị trí đất nằm đường An Tây 020 cách ĐT744 chỉ 100m", "An Tay 020"),
    (90087, "Bán đất An Tây 047, Bến Cát sau chợ An Tây mới.", "An Tay 047"),
]


@pytest.mark.parametrize("listing_id,text,expected", AN_TAY_ROAD_CASES)
def test_reviewed_an_tay_numbered_road_names(listing_id, text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("listing_id,text,expected", AN_TAY_ROAD_CASES)
def test_reviewed_an_tay_roads_through_normalization(listing_id, text, expected):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/unit-an-tay-road",
        "title": text, "description": "",
    })
    assert record is not None and record["road_name"] == expected


@pytest.mark.parametrize("text,expected", [
    ("ĐƯỜNG AN TÂY 046", "An Tay 046"),
    ("Mặt tiền An Tây 020, cách DH609 100m", "An Tay 020"),
    ("Bán đất An Tây 047. DT 150m2", "An Tay 047"),
    ("Gần đường An Tây 046", None),
    ("Cách An Tây 020 100m", None),
    ("Đường thông ra An Tây 047", None),
    ("Đất An Tây 046m2", None),
    ("Bán đất An Tây 020 m²", None),
    ("Bán đất An Tây 047 m", None),
    ("Bán đất An Tây 0460", None),
    ("Bán đất An Tây 046A", None),
    ("Bán đất An Tây 046,5m2", None),
    ("Bán đất An Tây 046.5m2", None),
    ("Bán đất An Tây 46m2", None),
    ("Mặt tiền DT744; gần đường An Tây 020", "DT744"),
    ("Gần đường An Tây 020; mặt tiền DH609", "DH609"),
    ("Đường An Tây 046, cách DT744 chỉ 100m", "An Tay 046"),
    ("Gần đường An Tây 020; đường An Tây 047", "An Tay 047"),
    ("Đường An Lạc", "An Lac"),
    ("Đường An Tây", "An Tay"),
])
def test_an_tay_numbered_streets_preserve_proximity_and_measurement_guards(text, expected):
    assert extract_road_name(text) == expected


# Offline replay discoveries; repeated phrases are not independent evidence.
@pytest.mark.parametrize("listing_id,text,expected", [
    (83839, "Bán đất An Tây 047, Bến Cát sau chợ An Tây mới.", "An Tay 047"),
    (84680, "Vị trí đường An Tây 047 thông thẳng chợ An Tây", "An Tay 047"),
    (86120, "Nhà nằm trên trục đường nhựa An Tây 048, cách DH609 chỉ 150m.", "An Tay 048"),
    (86050, "Trên trục đường bê tông 4m ( An Tây 047 ), gần chợ An Tây", "An Tay 047"),
    (88021, "Vị trí đường An Tây 046 ra chợ An Tây", "An Tay 046"),
    (88008, "Vị trí đường An Tây 047 thông thẳng chợ An Tây", "An Tay 047"),
    (88505, "Nhà nằm trên trục đường nhựa An Tây 048, cách DH609 chỉ 150m.", "An Tay 048"),
])
def test_offline_an_tay_road_replay_discoveries(listing_id, text, expected):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/unit-an-tay-offline",
        "title": text, "description": "",
    })
    assert record is not None and record["road_name"] == expected


@pytest.mark.parametrize("text", [
    "Cách trục đường nhựa An Tây 048 150m",
    "Đường bê tông 4m (gần An Tây 047)",
    "Đất An Tây 046 km",
    "Đất An Tây 046 m2",
])
def test_an_tay_replay_context_does_not_promote_nearby_roads_or_units(text):
    assert extract_road_name(text) is None


# Two independent source phrases from the completed 20261129 Signal review.
CODED_ROAD_CASES = [
    (90329, "Bán Nhà Cấp 4 . Đường NA9 Mỹ Phước 2", "NA9"),
    (90409, "Bán nhà 1 trệt 1 lầu tại Lô C22, đường D4B, phường Thới Hòa. Kcn mỹ phước 4", "D4B"),
]


@pytest.mark.parametrize("listing_id,text,expected", CODED_ROAD_CASES)
def test_reviewed_letter_bearing_road_codes(listing_id, text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("listing_id,text,expected", CODED_ROAD_CASES)
def test_reviewed_letter_bearing_road_codes_normalize(listing_id, text, expected):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/unit-road-code",
        "title": text, "description": "",
    })
    assert record is not None and record["road_name"] == expected


@pytest.mark.parametrize("text,expected", [
    ("Đường na09 Mỹ Phước 2", "NA9"),
    ("Mặt tiền đường D04B, Thới Hòa", "D4B"),
    ("Mặt tiền DH3A; gần DT744", "DH3A"),
    ("Đường NL5, Mỹ Phước 3", "NL5"),
    ("Mặt tiền NA9; đường QL13 gần đó", "NA9"),
    ("Gần đường NA9; mặt tiền D4B", "D4B"),
    ("Gần đường D4B; đường NA9", "NA9"),
    ("Đường D12", "D12"),
    ("Đường DX072", "DX72"),
    ("Đường DB12", "DB12"),
    ("Mặt tiền ĐT7A", "DT7A"),
    ("Đường 5C", "5C"),
    ("Đường D4B", "D4B"),
    ("Đường NA9", "NA9"),
])
def test_letter_bearing_road_code_boundaries_and_precedence(text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("text", [
    "Gần đường NA9 Mỹ Phước 2",
    "Cách đường D4B 100m",
    "Sát NA9",
    "NA9: 400m",
    "D4B: 100m",
    "Đường NA9ABC",
    "Đường D4BXYZ",
    "Đường NA9m2",
    "Đường D4B2",
    "Lô NA9, diện tích 150m2",
    "Lô D4B, diện tích 150m2",
    "DT 150m2",
])
def test_letter_bearing_road_codes_reject_nearby_units_and_lot_labels(text):
    assert extract_road_name(text) is None


# Independent reviewed total-area dialects, not duplicate/repost evidence:
# 20261129-150045:90365:area_m2 and 20261130-150045:90598:area_m2.
@pytest.mark.parametrize("text,expected,frontage,depth", [
    ("DT: 5mx18.5m / 91m2- thổ cư 70m2", 91.0, 5.0, 18.5),
    ("Dt: 24 x 39(tdt: 896,4m2) Có 92m2 thổ cư", 896.4, 24.0, 39.0),
])
def test_reviewed_declared_area_dialects_outrank_rectangular_product(text, expected, frontage, depth):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/declared-area-dialects",
        "title": text, "description": "", "price_ty": 2.0,
        "area_m2": frontage * depth,
    })
    assert record is not None
    assert record["area_m2"] == expected
    assert record["frontage_m"] == frontage
    assert record["depth_m"] == depth
    assert record["measurement_provenance"]["area_m2"] == "declared_text"
    assert record["price_per_m2"] == pytest.approx(round(2000 / expected, 3))


@pytest.mark.parametrize("text,expected", [
    ("Dt: 24 x 39(TDT: 896,4m²)", 896.4),
    ("Diện tích 5x20, tdt=91mv", 91.0),
    ("DT:5x20; TDT 91 mét vuông", 91.0),
    ("DT 5x20 / 91m²", 91.0),
    ("diện tích: 5m x 20m/91mv", 91.0),
    ("DT:5*20 / 91 mét vuông", 91.0),
])
def test_declared_area_dialect_square_units(text, expected):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/total-area-controls",
        "title": text, "description": "",
    })
    assert record is not None and record["area_m2"] == expected


@pytest.mark.parametrize("text", [
    "DT: 5x20 / 70m2 thổ cư",
    "DT: 5x20 / 70m2 TC",
    "DT: 5x20 / 70m2 sàn",
    "DT: 5x20 / 70m2 sử dụng",
    "DT: 5x20 / 70m2 xây dựng",
    "DT: 5x20 / 70m",
    "DT: 5x20 / 70m2 x 2",
    "DT: 5x20 / 70m2abc",
    "DT: 5x20; tdt: 70m2 thổ cư",
    "DT: 5x20; tdt: 70m2 sàn",
    "DT: 5x20; tdt: 70m2 sử dụng",
    "DT: 5x20; tdt: 70m2 xây dựng",
    "DT: 5x20; tdt: 70m",
    "DT: 5x20; xtdt: 70m2",
    "DT: 5x20; tdt: 70m2abc",
    "DT: 5x20; tdt: 70m2 x 2",
])
def test_declared_area_dialects_reject_non_total_near_misses(text):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/non-total-area-controls",
        "title": text, "description": "", "area_m2": 100.0,
    })
    assert record is not None and record["area_m2"] == 100.0


@pytest.mark.parametrize("text,expected", [
    ("DT: 5x20, tổng 91m2", 91.0),
    ("DT: 5x20; 91m", 91.0),
    ("DT: 5x20 👉 91m2", 91.0),
    ("DT: 5x20, 70m2 thổ cư", 100.0),
    ("DT: 5x20", 100.0),
])
def test_declared_area_dialects_preserve_existing_controls(text, expected):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/existing-total-controls",
        "title": text, "description": "",
    })
    assert record is not None and record["area_m2"] == expected


# Independent dimension-label patterns reviewed 20261203-150046:
# 91113 frontage/depth and 91355 frontage. Older identical repost phrases are
# regression coverage, not additional independent evidence.
@pytest.mark.parametrize("text,frontage,depth", [
    ("DT: ngan 6m x dài 9m có 40mv TC", 6.0, 9.0),
    ("Tổng DT:560m - thổ cư 200m\nMẶT TIỀN rộng 47,5m - đường bê tông 3m xe tải vô tận nơi.", 47.5, None),
])
def test_reviewed_dimension_labels_extract_source_values(text, frontage, depth):
    assert extract_dimensions(text) == {"frontage_m": frontage, "depth_m": depth}


@pytest.mark.parametrize("text,frontage,depth,area", [
    ("DT: ngan 6m x dài 9m có 40mv TC", 6.0, 9.0, 54.0),
    ("Tổng DT:560m - thổ cư 200m\nMẶT TIỀN rộng 47,5m - đường bê tông 3m xe tải vô tận nơi.", 47.5, round(560 / 47.5, 1), 560.0),
])
def test_reviewed_dimension_labels_full_normalization(text, frontage, depth, area):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/dimension-labels",
        "title": text, "description": "",
    })
    assert record is not None
    assert record["frontage_m"] == frontage
    assert record["depth_m"] == depth
    assert record["area_m2"] == area
    assert record["measurement_provenance"]["frontage_m"] == "source_text"
    assert record["measurement_provenance"]["depth_m"] == (
        "source_text" if frontage == 6.0 else "derived_area_frontage"
    )
    if frontage == 47.5:
        assert record["road_width_m"] == 3.0
        assert record["measurement_provenance"]["road_width_m"] == "source_text"


@pytest.mark.parametrize("text,frontage,depth", [
    ("DT: ngan 6m x dài 9m", 6.0, 9.0),
    ("DIỆN TÍCH: ngan 5,5m × sâu 20m", 5.5, 20.0),
    ("dt ngan 5m x dai 20m", 5.0, 20.0),
    ("DT: ngang 6m x dài 9m", 6.0, 9.0),
    ("ngang 6m x dài 9m", 6.0, 9.0),
    ("DT: 6m x 9m", 6.0, 9.0),
    ("MẶT TIỀN rộng 47,5m", 47.5, None),
    ("mat tien rong 6m; duong be tong 3m", 6.0, None),
    ("Mặt tiền rộng 6m, diện tích 120m2", 6.0, None),
    ("Mặt tiền 6m", 6.0, None),
])
def test_dimension_label_dialects_and_positive_controls(text, frontage, depth):
    assert extract_dimensions(text) == {"frontage_m": frontage, "depth_m": depth}


@pytest.mark.parametrize("text", [
    "ngan 6m x dài 9m",  # Typo recovery needs a primary dimension label.
    "DT: ngan hàng 6m x dài 9m",
    "DT: ngan 6m2 x dài 9m",
    "DT: ngan 6m x dài 9m2",
    "DT: ngan 6m x dài 9mabc",
    "DT: ngan 6m x dài 9",  # Do not expand incomplete typo notation.
    "DT: ngan 6m; đường dài 9m",
    "Mặt tiền rộng 47,5m2",
    "Mặt tiền rộng 47,5m²",
    "Mặt tiền rộng 47,5mabc",
    "Mặt tiền rộng 47,5 mét vuông",
    "Mặt tiền rộng 60m",  # Outside supported lot-frontage bounds.
    "Mặt tiền rộng 1m",
    "Đường mặt tiền rộng 6m",
    "Đường nhựa mặt tiền rộng 6m",
    "Hẻm mặt tiền rộng 6m",
    "Đường bê tông rộng 3m",
    "Nhà mặt tiền, đường rộng 6m",
    "Mặt tiền đường rộng 6m",
])
def test_dimension_label_near_misses_do_not_invent_lot_dimensions(text):
    assert extract_dimensions(text) == {"frontage_m": None, "depth_m": None}


@pytest.mark.parametrize("text,expected", [
    ("Mặt tiền rộng 47,5m - đường bê tông 3m", 3.0),
    ("Mặt tiền rộng 6m; đường nhựa rộng 4m", 4.0),
    ("Mặt tiền rộng 6m", None),
    ("ngang 6m", None),
    ("Đường bê tông 3m", 3.0),
])
def test_dimension_frontage_guard_does_not_hide_a_later_road_width(text, expected):
    from cleansing.feature_extractor import extract_road_width
    assert extract_road_width(text) == expected


# Three independent reviewed area patterns (03/12 and 04/12), PII-free.
UNLABELED_TOTAL_CASES = [
    (90885, "Phú An, Bến Cát gần ngã tư Phú Thứ 634 m2 giá 1ty800\nDT: 16x38m, ctc", 608.0, 634.0),
    (90902, "An Điền đường nhựa thông gần vòng xoay An Điền, 10x110m, 1.107 m2 có 100 m2 thổ cư giá chỉ 3ty3.", 1100.0, 1107.0),
    (91334, "Đất Phú Thọ dt 5.5x32 177m² Tc 80m² Đường ô tô tránh nhau — nhánh Lê Hồng Phong", 176.0, 177.0),
]


@pytest.mark.parametrize("listing_id,text,cached_area,total", UNLABELED_TOTAL_CASES)
def test_reviewed_unlabeled_square_total_extractor(listing_id, text, cached_area, total):
    from cleansing.feature_extractor import extract_explicit_land_total, extract_area
    assert extract_explicit_land_total(text) == total
    assert extract_area(text) == total
    assert parse_facebook_post(text)["area_m2"] == total


@pytest.mark.parametrize("listing_id,text,cached_area,total", UNLABELED_TOTAL_CASES)
@pytest.mark.parametrize("use_cached_area", [False, True])
def test_reviewed_unlabeled_square_total_normalization(listing_id, text, cached_area, total, use_cached_area):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/unlabeled-square-total",
        "title": text, "description": "", "price_ty": 2.0,
        "area_m2": cached_area if use_cached_area else None,
    })
    assert record is not None
    assert record["area_m2"] == total
    assert record["measurement_provenance"]["area_m2"] == "declared_text"
    assert record["price_per_m2"] == pytest.approx(round(record["price_ty"] * 1000 / total, 3))


@pytest.mark.parametrize("text,total", [
    ("Bán đất 5x20 101m2", 101.0),
    ("Đất 101m², DT 5x20", 101.0),
    ("DT: 5x20; 101 mét vuông, TC 60m2", 101.0),
    ("DT 5x20 101mv có 60m2 thổ cư", 101.0),
    ("Đất 5x20 101,5m2 thổ cư 60m2", 101.5),
    ("Đất 10x110 1.107m2 có 100m2 TC", 1107.0),
    ("Đất 5x20 101m2, thổ cư 60m2", 101.0),
    ("Đất 5x20 thổ cư 60m2, 101m2", 101.0),
    ("Đất 5x20 101m2; diện tích sàn 200m2", 101.0),
    ("Đất 5x20 101m2; giá 20 triệu/m2", 101.0),
])
def test_unlabeled_square_total_positive_controls(text, total):
    from cleansing.feature_extractor import extract_explicit_land_total
    assert extract_explicit_land_total(text) == total


@pytest.mark.parametrize("text", [
    "DT:5x20, thổ cư 70m2",
    "DT:5x20, TC 70m2",
    "DT:5x20, 70m2 thổ cư",
    "DT:5x20, 70m2 TC",
    "DT:5x20, 70m2 ODT",
    "DT:5x20, diện tích sàn 200m2",
    "DT:5x20, 200m2 sàn",
    "DT:5x20, xây dựng 70m2",
    "DT:5x20, 70m2 xây dựng",
    "DT:5x20, sử dụng 200m2",
    "DT:5x20, 200m2 sử dụng",
    "DT:5x20, DTSĐ 200m2",
    "DT:5x20, giá 20 triệu/m2",
    "DT:5x20, 101m2 x 2",
    "DT:5x20, 101m2abc",
    "DT:5x20, 101m",
    "DT:5x20, 101m2 hoặc 102m2",
    "DT:5x20, 101m2 và 101m2",
    "2 lô đất 5x20 101m2 và 5x22 111m2",
    "101m2 không có kích thước",
    "Đất ngang 5m, đường 20m, 101m2",
    "DT:5m2 x 20m, thổ cư 70m2",
])
def test_unlabeled_square_total_rejects_non_total_and_ambiguous_candidates(text):
    from cleansing.feature_extractor import extract_explicit_land_total
    assert extract_explicit_land_total(text) is None


@pytest.mark.parametrize("text,total", [
    ("DT: 5x20, tổng 99m2, 101m2", 99.0),
    ("DT đất 99m2; 5x20 101m2", 99.0),
    ("Đất 99m2, kích thước 5x20 101m2", 99.0),
    ("DT:5x20, 70m2 thổ cư", 100.0),
    ("DT:5x20, 200m2 sàn", 100.0),
    ("DT:5x20", 100.0),
])
def test_unlabeled_square_total_preserves_explicit_and_dimension_controls(text, total):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/unlabeled-total-controls",
        "title": text, "description": "",
    })
    assert record is not None and record["area_m2"] == total


@pytest.mark.parametrize("listing_id,text,cached_area,total", UNLABELED_TOTAL_CASES)
def test_unlabeled_total_truncated_title_is_not_a_second_offer(listing_id, text, cached_area, total):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/repeated-title",
        "title": text[:45], "description": text, "area_m2": cached_area,
    })
    assert record is not None and record["area_m2"] == total
    assert record["measurement_provenance"]["area_m2"] == "declared_text"


def test_unlabeled_total_identical_title_and_description_are_one_offer():
    text = "Đất 5x20 101m2, thổ cư 60m2"
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/identical-title", "title": text, "description": text})
    assert record is not None and record["area_m2"] == 101.0


@pytest.mark.parametrize("text", [
    "DT: 5x46m, 100m2 thổ c",
    "DT: 5x20; xtdt: 70m2",
    "Diện tích 17.29x39 nở hậu 19.97 __thổ cư 160m2",
    "Đất 4.1x10 bán kính 500m2 đầy đủ tiện ích",
    "Đất 4.7x15 gần đại học, vào 200m2",
    "Đất 15x70 diện tích hơn 1000m2",
    "Đất 15x70 diện tích khoảng 1000m2",
    "Bán nhà 146m2; DT 5.5x27=146,6m (thổ cư 60m2)",
    "Diện tích 41m (4.1x10); bán kín 500m2",
    "Diện tích 70,5m (4.7x15); gần trường vào 200m2",
])
def test_unlabeled_total_excludes_differential_non_land_candidates(text):
    from cleansing.feature_extractor import extract_explicit_land_total
    assert extract_explicit_land_total(text) is None


@pytest.mark.parametrize("text,total", [
    ("Diện tích 41m (4.1x10); bán kín 500m2", 41.0),
    ("Diện tích 70,5m (4.7x15); gần trường vào 200m2", 70.5),
    ("Bán nhà 146m2; DT 5.5x27=146,6m (thổ cư 60m2)", 146.0),
])
def test_unlabeled_total_preserves_existing_declared_measurements(text, total):
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/declared-controls", "title": text})
    assert record is not None and record["area_m2"] == total


@pytest.mark.parametrize("listing_id,text,total,frontage,depth", [
    (83745, "6x24m – 144m² | Thổ cư 80m²", 144.0, 6.0, 24.0),
    (85504, "5×33m | 165m² – Thổ cư 80m²", 165.0, 5.0, 33.0),
    (85785, "120m² (4x30m)", 120.0, 4.0, 30.0),
    (87956, "Bán nhà cấp 4 mới 150m2\nDiện tích 5x30 Sổ Hồng", 150.0, 5.0, 30.0),
    (89805, "diện tích 5 x 30 150 m², thổ cư 100% đường nhựa 8 m", 150.0, 5.0, 30.0),
    (89878, "6m x 42m, 253m2 có sẵn 72m2 thổ cư", 253.0, 6.0, 42.0),
])
def test_unlabeled_total_differential_cohort_source_and_provenance(listing_id, text, total, frontage, depth):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/differential-controls",
        "title": text, "area_m2": frontage * depth, "price_ty": 2.0,
    })
    assert record is not None and record["area_m2"] == total
    assert record["frontage_m"] == frontage and record["depth_m"] == depth
    assert record["measurement_provenance"]["area_m2"] == "declared_text"
    assert record["price_per_m2"] == pytest.approx(round(2000 / total, 3))


# Completed REVIEWED handoffs 05/06 December 2026, contact-redacted fragments.
# 91680/91704 share a spelling pattern; not two independent root causes.
@pytest.mark.parametrize("listing_id,text,total,residential", [
    (91680, "Nhà cấp bốn mới hiện đại tại KCN mỹ phước 4 thới hòa; Diện tích 5*30 fun thổ cư đường nhựa", 150.0, 150.0),
    (91704, "Bán nhà 1 trệt 1 lầu tại Lô C22, đường D4B, phường Thới Hòa. Kcn mỹ phước 4; Diện tích 5*30 fun thổ cư giá chỉ 2 tỷ 4 x.", 150.0, 150.0),
    (91819, "An Điền, Bến Cát đất đẹp gần KCN phù hợp xây trọ. DT: 6x146m, 866 m2 có 100 m2 thổ cư, 2 mặt tiền đường.", 866.0, 100.0),
])
def test_residential_dec06_reviewed_normalization(listing_id, text, total, residential):
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/residential-controls", "title": text})
    assert record is not None
    assert record["area_m2"] == total
    assert record["tho_cu_m2"] == residential
    assert record["tho_cu_ratio"] == round(residential / total, 3)


@pytest.mark.parametrize("text,expected", [
    ("150m2 fun thổ cư đường nhựa", 150.0),
    ("150m2 FUN THỔ CƯ", 150.0),
    ("150m2 không fun thổ cư", None),
    ("150m2 chưa fun thổ cư", None),
    ("150m2 ko fun thổ cư", None),
    ("150m2 xfun thổ cư đường nhựa", None),
    ("150m2 funhouse thổ cư đường nhựa", None),
    ("150m2 fun nội thất thổ cư đường nhựa", None),
    ("150m2 fun thổ cưới", None),
    ("150m2 full thổ cư", 150.0),
    ("150m2 thổ cư fun", 150.0),
    ("150m2 phun thổ cư", 150.0),
])
def test_residential_dec06_fun_phrase_controls(text, expected):
    from cleansing.feature_extractor import extract_tho_cu
    assert extract_tho_cu(text, 150.0)["tho_cu_m2"] == expected


@pytest.mark.parametrize("text,total,expected", [
    ("866m2 có 100m2 thổ cư, 2 mặt tiền đường", 866.0, 100.0),
    ("866m2 có 100m2 thổ cư, 3 mặt thoáng", 866.0, 100.0),
    ("866m2 có 100m2 thổ cư, 2 phòng ngủ", 866.0, 100.0),
    ("866m2 có 100m2 thổ cư, 2 mặt ti", 866.0, 100.0),
    ("125m2 thổ cư 60m2", 125.0, 60.0),
    ("125m2 thổ cư 60", 125.0, 60.0),
    ("866m2 có 100m2 thổ cư", 866.0, 100.0),
    ("866m2 chưa 100m2 thổ cư, 2 mặt tiền", 866.0, None),
])
def test_residential_dec06_suffix_count_controls(text, total, expected):
    from cleansing.feature_extractor import extract_tho_cu
    assert extract_tho_cu(text, total)["tho_cu_m2"] == expected


# REVIEWED 05 December: four distinct sale-address fragments, no contacts.
NUMBERED_ROADS_DEC07 = [
    (91669, "BÁN ĐẤT – ĐƯỜNG LÁI THIÊU 20 | P. LÁI THIÊU | TP. HCM; Kích thước: 6,22 × 26 m; Diện tích: 163 m²", "Lai Thieu 20"),
    (91670, "Nhà cấp 4 sân xe tải mặt tiền Lái Thiêu 13 khu chợ nhỏ Bình Hoà - Lái Thiêu; Dt: 154m2 ( 5 nở hậu 5,2 x 30,2 ), thổ cư: 100%", "Lai Thieu 13"),
    (91671, "NHÀ CẤP 4 – BÌNH NHÂM, LÁI THIÊU TP.HCM; Vị trí đường Bình Nhâm 68, gần Ngã 4 Nhà Đỏ.", "Binh Nham 68"),
    (91642, "Bán đất đường Bc 20. Củ . nay thuộc thuận giao hcm.mới . DT .5 x 20 thổ cư 100%. 2 mặt tiền trước sau", "BC20"),
]


@pytest.mark.parametrize("listing_id,text,expected", NUMBERED_ROADS_DEC07)
def test_numbered_roads_dec07_reviewed_names(listing_id, text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("listing_id,text,expected", NUMBERED_ROADS_DEC07)
def test_numbered_roads_dec07_reviewed_normalization(listing_id, text, expected):
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/numbered-road-controls", "title": text})
    assert record is not None and record["road_name"] == expected


@pytest.mark.parametrize("text,expected", [
    ("Mặt tiền đường Lái Thiêu 020", "Lai Thieu 20"),
    ("ĐƯỜNG BÌNH NHÂM 068; diện tích 100m2", "Binh Nham 68"),
    ("Nhánh đường Lái Thiêu 13", "Lai Thieu 13"),
    ("Mặt tiền BC020", "BC20"),
    ("Đường bc20; 5x20m", "BC20"),
    ("Nhánh đường BC20", "BC20"),
    ("Đường DX072; gần Lái Thiêu 20", "DX72"),
    ("Gần đường Lái Thiêu 20; mặt tiền đường Hồng Hà", "Hong Ha"),
    ("Đường An Tây 030", "An Tay 030"),
    ("Đường Nguyễn Bình", "Nguyen Binh"),
])
def test_numbered_roads_dec07_positive_controls(text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("text", [
    "Lái Thiêu 20; đất bán",
    "Bình Nhâm 68; đất bán",
    "BC20; đất bán",
    "Lô BC20; đất bán",
    "Block BC20",
    "Gần đường BC20",
    "Cách đường BC20 100m",
    "Đường thông ra BC20",
    "Gần đường Lái Thiêu 20",
    "Cách đường Bình Nhâm 68 100m",
    "Đường Lái Thiêu 20m",
    "Đường Lái Thiêu 20 m2",
    "Đường Bình Nhâm 68,5m",
    "Đường Lái Thiêu 20A",
    "Đường BC20A",
    "Đường BC20m",
    "Đường BC20,5m",
    "Đường Bình Nhâm 68000",
])
def test_numbered_roads_dec07_measurements_and_landmarks_are_not_streets(text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("listing_id,text,expected", [
    (84645, "Vị trí đường BC12, cạnh trường Tiểu học", "BC12"),
    (84620, "đường mặt tiền Bình Nhâm 30", "Binh Nham 30"),
    (88719, "mặt tiền Lái Thiêu 13 khu chợ nhỏ Bình Hoà", "Lai Thieu 13"),
])
def test_numbered_roads_dec07_collateral_source_controls(listing_id, text, expected):
    # Exact-ID bounded snapshot fragments; 88719/91670 share sale copy.
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/numbered-road-cohort", "title": text})
    assert record is not None and record["road_name"] == expected


# Source-backed house-context cluster. 92310/92062 share the same lot copy:
# they are two reviewed IDs, not independent evidence. Leading sale decorators
# are retained because they expose the full-record house-keyword fallback.
NONASSET_VILLAS_DEC09 = [
    (92687, "Gần 400m2 đất xây biệt thự nhà vườn Chánh Mỹ cũ (phường Chánh Hiệp-TP.HCM) sát bên Khu Đô Thị Chánh Mỹ", "", 377.5, 160),
    (92310, "❌ Đất Mt Dx043 Phú mỹ đường nhựa 8m thông, khu toàn biệt thự, đối diện KDC Hiệp Thành 3.", "Diện tích : 4,5x18,7 = 84m2 (thổ cư 60m2)", 84, 60),
    (92062, "📣📣 Cần bán lô Đất MT Kinh doanh Dx43 Phú Mỹ", "Đường nhựa 8m thông suốt , khu toàn biệt thự, đối diện KDC Hiệp Thành 3. Diện tích 84m2 thổ cư 60m2.", 84, 60),
]


@pytest.mark.parametrize("listing_id,title,description,area,tho_cu", NONASSET_VILLAS_DEC09)
def test_nonasset_villas_dec09_classify_reviewed_land(listing_id, title, description, area, tho_cu):
    assert classify_property_type(title, description, area, tho_cu) == "dat_nen"


@pytest.mark.parametrize("listing_id,title,description,area,tho_cu", NONASSET_VILLAS_DEC09)
def test_nonasset_villas_dec09_full_normalization(listing_id, title, description, area, tho_cu):
    record = normalize_record({"source": "facebook", "url": "https://example.invalid/nonasset-villa", "title": title, "description": description, "area_m2": area})
    assert record is not None and record["property_type"] == "dat_nen"
    assert record["area_m2"] == area


@pytest.mark.parametrize("title,description,expected", [
    ("Gần 400m2 đất xây biệt thự nhà vườn", "", "dat_nen"),
    ("❌ Đất xây biệt thự nhà vườn", "", "dat_nen"),
    ("❌ Dat xay biet thu nha vuon", "", "dat_nen"),
    ("❌ Đất mặt tiền DX43", "Khu toàn biệt thự", "dat_nen"),
    ("❌ Dat mat tien DX43", "KHU TOAN BIET THU", "dat_nen"),
    ("❌ Đất mặt tiền DX43", "Khu toàn villa", "dat_nen"),
    ("Bán biệt thự nhà vườn", "", "nha_dat"),
    ("Bán nhà cấp 4", "Khu toàn biệt thự", "nha_dat"),
    ("❌ Đất có nhà cấp 4 mới", "Khu toàn biệt thự", "nha_dat"),
    ("❌ Đất xây biệt thự nhà vườn", "Có nhà cấp 4 mới, 2PN, 1WC", "nha_dat"),
    ("❌ Đất mặt tiền DX43", "Khu toàn biệt thự. Trên đất có nhà cấp 4", "nha_dat"),
    ("Biệt thự gần khu toàn nhà ở", "3PN, bếp, sân ô tô", "nha_dat"),
    ("Bán biệt thự nhà vườn mới xây", "Sân ô tô, 3PN, 2WC", "nha_dat"),
    ("Bán căn hộ chung cư", "Gần khu toàn biệt thự", "chung_cu"),
    ("Bán dãy nhà trọ", "Khu toàn biệt thự", "nha_tro"),
])
def test_nonasset_villas_dec09_positive_and_existing_asset_controls(title, description, expected):
    assert classify_property_type(title, description, 377.5, 160) == expected


# Reviews 12-13/12/2026: 92998 and 93479 repeat one source pattern,
# not independent evidence. Only short PII-free cause-bearing excerpts.
NON_NAME_ROAD_CASES_20261213 = [
    (93268, "ĐẤT MẶT TIỀN BÌNH MỸ 48! Cách chợ Bình Mỹ chỉ 600m, mặt tiền kinh doanh cực tốt."),
    (92998, "gần ql13 thuộc lai hưng bầu bàng; Mặt tiền buôn bán kinh doanh đa ngành nghề"),
    (93479, "gần ql13 thuộc lai hưng bầu bàng; Mặt tiền buôn bán kinh doanh đa ngành nghề"),
    (93185, "Nhà Trệt Lầu Hoàn Thiện Mặt Tiền Dx tại Định Hoà gần Võ Văn Kiệt , Trường cấp 2"),
]


@pytest.mark.parametrize("listing_id,text", NON_NAME_ROAD_CASES_20261213)
def test_reviewed_20261213_sales_or_incomplete_dx_are_not_road_names(listing_id, text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("listing_id,text", NON_NAME_ROAD_CASES_20261213)
def test_reviewed_20261213_non_name_road_through_normalization(listing_id, text):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/non-name-road",
        "title": text, "description": "",
    })
    assert record is not None
    assert record["road_name"] is None


@pytest.mark.parametrize("text", [
    "Mặt tiền kinh doanh thuận tiện",
    "Đường kinh doanh cực tốt",
    "Mặt tiền buôn bán đa ngành nghề",
    "Mặt tiền DX tại Định Hòa",
])
def test_non_name_20261213_description_prefix_variants(text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("text,expected", [
    ("Mặt tiền DX072 tại Định Hòa", "DX72"),
    ("Mặt tiền đường Lê Hồng Phong, kinh doanh cực tốt", "Le Hong Phong"),
    ("Đường Doanh Trại", "Doanh Trai"),
    ("Mặt tiền kinh doanh cực tốt; mặt tiền đường Hồng Hà", "Hong Ha"),
    ("Mặt tiền buôn bán đa ngành nghề; đường Nguyễn Chí Thanh", "Nguyen Chi Thanh"),
    ("Mặt tiền DX tại Định Hòa; đường Võ Văn Kiệt", "Vo Van Kiet"),
    ("Mặt tiền DX tại Định Hòa; gần đường Võ Văn Kiệt", None),
])
def test_non_name_20261213_preserves_real_or_later_road_candidates(text, expected):
    assert extract_road_name(text) == expected


# 20261214: two neighbouring-rental source patterns across four reviewed IDs.
# 93352/93340 and 93450/93298 are repost pairs, not independent evidence.
# The exact-ID offline supplement supplies the neighbourhood phrase omitted
# from the land cases' condensed future-use excerpt.
NEIGHBOUR_RENTAL_CASES = [
    (93352, "Nhà cấp 4 Phường Phú An ngay lô góc",
     "Nhà cấp 4 sân trước sau, 2p ngủ, 1 bếp, 1 phòng khách. "
     "Khu vực dân cư đông, nhiều cty và nhà trọ liền kề cách DT744 300m", "nha_dat"),
    (93340, "Nhà cấp 4 Phường Phú An ngay lô góc",
     "Nhà cấp 4 sân trước sau, 2p ngủ, 1 bếp, 1 phòng khách. "
     "Khu vực dân cư đông, nhiều cty và nhà trọ liền kề cách DT744 300m", "nha_dat"),
    (93450, "Cần bán lô đất đẹp đường nhựa Phú An 024",
     "Xung quanh nhiều công ty, nhà trọ, khu dân cư đông đúc. "
     "Thích hợp xây nhà, xây trọ", "dat_nen"),
    (93298, "LÔ ĐẤT ĐẸP ĐƯỜNG NHỰA THÔNG PHÚ AN",
     "Xung quanh nhiều công ty, nhà trọ, khu dân cư đông đúc. "
     "Thích hợp xây nhà, xây trọ", "dat_nen"),
]


@pytest.mark.parametrize("listing_id,title,description,expected", NEIGHBOUR_RENTAL_CASES)
def test_reviewed_neighbour_rental_is_not_offered_asset(listing_id, title, description, expected):
    assert classify_property_type(title, description) == expected


@pytest.mark.parametrize("listing_id,title,description,expected", NEIGHBOUR_RENTAL_CASES)
def test_reviewed_neighbour_rental_full_normalization(listing_id, title, description, expected):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/neighbour-rental-control",
        "title": title, "description": description,
    })
    assert record is not None
    assert record["property_type"] == expected


@pytest.mark.parametrize("description", [
    "Xung quanh nhiều công ty, nhà trọ, khu dân cư đông đúc",
    "Khu vực dân cư đông, nhiều cty và nhà trọ liền kề",
    "XUNG QUANH NHIỀU CÔNG TY, NHÀ TRỌ, KHU DÂN CƯ ĐÔNG ĐÚC",
    "Xung quanh nhiều công ty, phòng trọ, khu dân cư đông đúc",
    "Xung quanh nhiều công ty, dãy trọ liền kề",
])
def test_neighbour_rental_context_keeps_land_offer(description):
    assert classify_property_type("Bán lô đất", description) == "dat_nen"


@pytest.mark.parametrize("title,description", [
    ("Bán nhà trọ liền kề", "Có 6 phòng đang cho thuê"),
    ("Bán dãy trọ", "Xung quanh nhiều công ty, nhà trọ, khu dân cư đông đúc"),
    ("Bán nhà cấp 4 và 6 phòng trọ", "Khu vực dân cư đông, nhiều cty và nhà trọ liền kề"),
    ("Bán lô đất có nhà trọ", "Xung quanh nhiều công ty"),
    ("Bán tài sản", "Khu vực dân cư đông, bán dãy trọ 8 phòng đang cho thuê"),
    ("Bán tài sản", "Xung quanh nhiều công ty. Có 6 phòng trọ đang cho thuê"),
    ("Bán tài sản", "Xung quanh nhiều công ty, nhà trọ. Tài sản có 8 phòng trọ hiện hữu"),
    ("Bán nhà trọ", "Thích hợp xây nhà, xây trọ"),
    ("Bán nhà", "Khu vực dân cư đông, có nhà và 6 phòng trọ cho thuê"),
    ("Bán tài sản", "Xung quanh nhiều công ty, kinh doanh trọ thu nhập 15 triệu/tháng"),
])
def test_neighbour_rental_filter_preserves_existing_rental_assets(title, description):
    assert classify_property_type(title, description) == "nha_tro"


def test_future_rental_use_without_neighbour_phrase_remains_land():
    assert classify_property_type("Cần bán lô đất đẹp", "Thích hợp xây nhà, xây trọ") == "dat_nen"


# 15/12: named streets with numeric suffixes. 93723/93515 repeat the same
# Hùng Vương source pattern; four IDs are three independent source patterns.
NUMBERED_NAMED_ROAD_CASES_20261215 = [
    (93723, "Bán đất mặt tiền đường Hùng Vương 7A đối diện chợ An Điền. DT: 5x33m, 100 m2 thổ cư.", "Hung Vuong 7A"),
    (93515, "Bán đất mặt tiền đường Hùng Vương 7A đối diện chợ An Điền.", "Hung Vuong 7A"),
    (93450, "Cần bán lô đất đẹp đường nhựa Phú An 024, đường thông; Thông từ DT744 qua DH609, gần ngã tư phú thứ", "Phu An 024"),
    (93842, "Bán đất đường Vĩnh Tân 11. dt 15x50 có 180 thổ cư. Giá: 4ty5", "Vinh Tan 11"),
]


@pytest.mark.parametrize("listing_id,text,expected", NUMBERED_NAMED_ROAD_CASES_20261215)
def test_reviewed_numbered_named_roads_20261215(listing_id, text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("listing_id,text,expected", NUMBERED_NAMED_ROAD_CASES_20261215)
def test_normalized_numbered_named_roads_20261215(listing_id, text, expected):
    result = normalize_record({"source": "facebook", "title": text, "description": "",
                               "url": "https://example.invalid/numbered-named-road-control"})
    assert result is not None
    assert result["road_name"] == expected


@pytest.mark.parametrize("text,expected", [
    ("MẶT TIỀN ĐƯỜNG HÙNG VƯƠNG 7a", "Hung Vuong 7A"),
    ("Đường Phú An 024", "Phu An 024"),
    ("Nhánh đường Vĩnh Tân 11", "Vinh Tan 11"),
    ("Đường bê tông Phú An 024", "Phu An 024"),
    ("Đường Vĩnh Tân 11; cách ĐT742 500m", "Vinh Tan 11"),
    ("Đường nhựa Phú An 024; thông từ DT744 qua DH609", "Phu An 024"),
    ("Gần đường Hùng Vương 7A", None),
    ("Cách đường Vĩnh Tân 11 500m", None),
    ("Thông ra đường Phú An 024", None),
    ("Hùng Vương 7A đối diện chợ An Điền", None),
    ("Phú An 024", None),
    ("Vĩnh Tân 11", None),
    ("Lô Phú An 024", None),
    ("Đất Vĩnh Tân 11m ngang", None),
    ("Đường Phú An 024m", None),
    ("Đường Vĩnh Tân 11 m2", None),
    ("Đường Hùng Vương 7ABC", None),
    ("Đường Hùng Vương 7,5m", None),
    ("Đường Lái Thiêu 14", "Lai Thieu 14"),
    ("Đường Bình Nhâm 01", "Binh Nham 1"),
    ("Đường An Tây 024", "An Tay 024"),
    ("Mặt tiền ĐT744; gần đường Phú An 024", "DT744"),
    ("Đường Hùng Vương", "Hung Vuong"),
    ("Đường Vĩnh Tân", "Vinh Tan"),
])
def test_numbered_named_road_controls_20261215(text, expected):
    assert extract_road_name(text) == expected


def test_replay_93595_branch_name_beats_connection_landmark():
    # Exact-ID offline fragment; additional replay change, not a READY label.
    text = "nhánh đường Phú An 012 thông qua đường cafe TiTi. Khu dân cư đông đúc."
    assert extract_road_name(text) == "Phu An 012"
    result = normalize_record({"source": "facebook", "title": text, "description": "",
                               "url": "https://example.invalid/branch-connection-control"})
    assert result is not None and result["road_name"] == "Phu An 012"


# Two independent reviewed source patterns, not duplicate repost evidence.
MATERIAL_NON_NAME_CASES_20261216 = [
    (93972, "Chánh Nghĩa, Hàng Mới Nhà Trệt Lầu Sân Oto . Chỉ 2,9Tỷ\n"
            "DT 4,5x20 thổ cư 60, Nhà 3PN, 2WC\n-Đường betong thông, sân oto"),
    (93754, "An Điền - Bình Dương cũ ( Phường Long Nguyên - TP.HCM ). "
            "cách ĐT748 chỉ 500m, đường đất thông, sát KCN VIỆT HƯƠNG 2."),
]


@pytest.mark.parametrize("listing_id,text", MATERIAL_NON_NAME_CASES_20261216)
def test_reviewed_material_non_names_20261216(listing_id, text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("listing_id,text", MATERIAL_NON_NAME_CASES_20261216)
def test_normalized_material_non_names_20261216(listing_id, text):
    result = normalize_record({"source": "facebook", "title": text,
                               "url": "https://example.invalid/material-non-name-control"})
    assert result is not None and result["road_name"] is None


@pytest.mark.parametrize("text", [
    "Đường betong thông", "Đường BETONG THÔNG, xe hơi vào",
    "Hẻm betong thông", "Đường đất thông", "Hẻm đất thông",
    "Đường đất thông thoáng", "Đường bê tông thông", "Đường be tong thông",
    "Đường nhựa thông", "Đường đất thông ra ĐT748",
])
def test_material_access_descriptions_20261216_are_not_names(text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("text,expected", [
    ("Đường Đất Cuốc", "Dat Cuoc"),
    ("Đường Đất Mới", "Dat Moi"),
    ("Đường Bến Thông", "Ben Thong"),
    ("Đường Bê Tông Hóa", None),
    ("Đường Nguyễn Thông", "Nguyen Thong"),
    ("Đường Hùng Vương 7A", "Hung Vuong 7A"),
    ("Nhánh đường Phú An 012", "Phu An 012"),
    ("Đường đất thông; đường Hồng Hà", "Hong Ha"),
    ("Đường betong thông; đường Bùi Quốc Khánh", "Bui Quoc Khanh"),
    ("Đường đất thông; gần đường Hồng Hà", None),
    ("Mặt tiền ĐT744; đường betong thông", "DT744"),
])
def test_material_non_names_20261216_preserve_named_roads(text, expected):
    assert extract_road_name(text) == expected


# Two independent access-road descriptions: a connection is not frontage.
ACCESS_ENDPOINT_CASES_20261217 = [
    (93992, "nằm trên trục đường bê tông 4m, nhánh đường ĐT744, "
            "cách mặt tiền đường ĐT744 chỉ 300m"),
    (93725, "Phú An Bến Cát gần ngã tư Phú Thứ. DT: 7.527 m2, "
            "có 100 m2 thổ cư. Đường đất 5m thông DH609"),
]


@pytest.mark.parametrize("listing_id,text", ACCESS_ENDPOINT_CASES_20261217)
def test_reviewed_access_endpoints_20261217(listing_id, text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("listing_id,text", ACCESS_ENDPOINT_CASES_20261217)
def test_normalized_access_endpoints_20261217(listing_id, text):
    result = normalize_record({"source": "facebook", "title": text,
                               "url": "https://example.invalid/access-endpoint-control"})
    assert result is not None and result["road_name"] is None


@pytest.mark.parametrize("text", [
    "Đường đất 5m thông DH609",
    "Đường đất 5m thông đường DH609",
    "Đường bê tông 4m, nhánh đường ĐT744",
    "Đường nhựa 6m thông DT7A",
    "Đường nhựa 6m, nhánh DT7A",
    "Đường bê tông 4,5m, nhánh đường ĐT744",
    "Đường đất thông DH609",
])
def test_material_road_connections_20261217_are_not_frontage(text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("text,expected", [
    ("Mặt tiền ĐT744; đường đất 5m thông DH609", "DT744"),
    ("Mặt tiền DH609; đường nhựa 6m thông DT7A", "DH609"),
    ("Nhánh DT7A, đường bê tông", "DT7A"),
    ("Nhánh đường Phú An 012", "Phu An 012"),
    ("Đường bê tông 4m, nhánh đường Phú An 012", "Phu An 012"),
    ("Đường bê tông 4m; mặt tiền ĐT744", "DT744"),
    ("Đường bê tông 4m, đường DH609", "DH609"),
    ("Đường Bến Thông; mặt tiền DH609", "DH609"),
    ("Đường bê tông 4m thông DH609; mặt tiền ĐT744", "DT744"),
    ("Đường đất 5m thông DH609; đường Hồng Hà", "Hong Ha"),
    ("Đường đất 5m thông DH609; gần đường Hồng Hà", None),
    ("Đường đất 5m thông DH609; đường DH610", "DH610"),
])
def test_access_endpoints_20261217_preserve_direct_roads(text, expected):
    assert extract_road_name(text) == expected


# Two independent reviewed source patterns; short contact-free fragments only.
# 94236 needs the title/description split: a simplified land-intent title masks
# the surviving villa keyword with an unrelated land-title fallback.
CONTEXT_ASSET_CASES_20261218 = [
    (94223, "RẺ 💥Bán lô đất KDC châu thới dt 150m2 ngang 7,5m khu tái định cư Châu Thới.",
     "Cam kết giá rẻ nhất block 150m2."),
    (94236, "♦️ CHỦ CẦN BÁN ĐẤT MẶT TIỀN ĐƯỜNG SỐ 11B – HÒA PHÚ",
     "Hiện trạng: Đất trống, vuông vức. thông thoáng, thích hợp xây nhà ở, biệt thự hoặc đầu tư lâu dài."),
]


@pytest.mark.parametrize("listing_id,title,description", CONTEXT_ASSET_CASES_20261218)
def test_reviewed_context_is_not_existing_asset_20261218(listing_id, title, description):
    assert classify_property_type(title, description) == "dat_nen"


@pytest.mark.parametrize("listing_id,title,description", CONTEXT_ASSET_CASES_20261218)
def test_normalized_context_is_not_existing_asset_20261218(listing_id, title, description):
    result = normalize_record({"source": "facebook", "title": title,
                               "description": description,
                               "url": "https://example.invalid/context-asset-control"})
    assert result is not None and result["property_type"] == "dat_nen"


@pytest.mark.parametrize("title,description,expected", [
    ("Bán lô đất KDC", "Giá rẻ nhất block 150m2.", "dat_nen"),
    ("Bán lô đất KDC", "Giá rẻ nhất block 150m².", "dat_nen"),
    ("Bán lô đất KDC", "Giá rẻ nhất block 150 m2.", "dat_nen"),
    ("Bán lô đất KDC", "Giá rẻ nhất block 150,5m2.", "dat_nen"),
    ("Bán căn hộ block A", "Diện tích 150m2, 3 phòng ngủ.", "chung_cu"),
    ("Bán căn hộ", "Rẻ nhất block 150m2, 3 phòng ngủ.", "chung_cu"),
    ("Bán căn hộ block 150", "Diện tích 80m2.", "chung_cu"),
    ("Bán căn hộ block A, diện tích 80m2", "Giá rẻ nhất block 150m2.", "chung_cu"),
    ("♦️ Đất trống", "Thích hợp xây nhà ở, biệt thự hoặc đầu tư lâu dài.", "dat_nen"),
    ("♦️ Đất trống", "Thích hợp xây nhà ở, villa hoặc đầu tư lâu dài.", "dat_nen"),
    ("♦️ Đất trống", "Thích hợp xây nhà ở, biệt thự; có nhà cấp 4, 2 phòng ngủ.", "nha_dat"),
    ("Bán biệt thự", "Thích hợp xây nhà ở; biệt thự hiện hữu 3 phòng ngủ.", "nha_dat"),
    ("Bán biệt thự", "Thích hợp xây nhà ở. Biệt thự hiện hữu.", "nha_dat"),
    ("♦️ Đất trống", "Thích hợp xây nhà ở, biệt thự hiện hữu.", "nha_dat"),
    ("Bán nhà", "Thích hợp xây nhà ở, biệt thự hoặc đầu tư lâu dài.", "nha_dat"),
    ("Bán dãy trọ", "Thích hợp xây nhà ở, biệt thự. Có 5 phòng trọ đang thuê.", "nha_tro"),
    ("Bán đất", "Thích hợp xây nhà ở, biệt thự.", "dat_nen"),
])
def test_context_asset_20261218_controls(title, description, expected):
    assert classify_property_type(title, description) == expected


# 19/12: two independent numbered-street patterns. 94324/94527 are
# identical repost copy, not independent supporting evidence.
NUMBERED_LOCAL_STREET_CASES_20261219 = [
    (94324, "Vị trí đất nằm đường An Tây 020 cách ĐT744 chỉ 100m, cách Ngã ba Rạch Bắp hơn 300.", "An Tay 020"),
    (94527, "Vị trí đất nằm đường An Tây 020 cách ĐT744 chỉ 100m, cách Ngã ba Rạch Bắp hơn 300.", "An Tay 020"),
    (94341, "Mặt tiền nhựa khánh bình 11, gần khu dân cư thanh duy; Dt ;5,3x54 tổng 283m thổ cư 70m , dg thông tứ hướng", "Khanh Binh 11"),
]


@pytest.mark.parametrize("listing_id,text,name", NUMBERED_LOCAL_STREET_CASES_20261219)
def test_reviewed_numbered_local_street_20261219(listing_id, text, name):
    record = normalize_record({"source": "facebook", "title": text,
                               "url": "https://example.invalid/numbered-local-street"})
    assert record is not None
    assert record["road_name"] == name
    assert record["road_tier"] == 2
    if listing_id == 94341:
        assert record["area_m2"] == 283
        assert record["tho_cu_m2"] == 70


@pytest.mark.parametrize("text,name", [
    ("MẶT TIỀN NHỰA KHÁNH BÌNH 11", "Khanh Binh 11"),
    ("Đường Khánh Bình 11", "Khanh Binh 11"),
    ("Duong Khanh Binh 11", "Khanh Binh 11"),
    ("Đường bê tông Khánh Bình 11", "Khanh Binh 11"),
    ("Đường Khánh Bình 11; cách ĐT742 500m", "Khanh Binh 11"),
    ("Đường An Tây 020", "An Tay 020"),
    ("Mặt tiền đường An Tây 046", "An Tay 046"),
    ("Đường nhựa An Tây 048", "An Tay 048"),
    ("Gần chợ; đường An Tây 020", "An Tay 020"),
])
def test_positive_numbered_local_street_20261219(text, name):
    from cleansing.feature_extractor import extract_road_tier
    assert extract_road_name(text) == name
    assert extract_road_tier(text) == 2


@pytest.mark.parametrize("text", [
    "Gần đường An Tây 020", "Cách đường An Tây 020 100m",
    "Thông ra đường An Tây 020", "Gần đường Khánh Bình 11",
    "Cách đường Khánh Bình 11 100m", "Thông ra đường Khánh Bình 11",
    "Đất An Tây 020 m²", "Đường An Tây 020m",
    "Đường An Tây 020,5m", "Đường An Tây 020A",
    "Khánh Bình 11", "Lô Khánh Bình 11",
    "Đường Khánh Bình 11m", "Đường Khánh Bình 11 m2",
    "Đường Khánh Bình 11,5m", "Đường Khánh Bình 11ABC",
    "Nhánh đường An Tây 020", "Nhánh đường Khánh Bình 11",
    "Hẻm đường An Tây 020", "Hẻm Khánh Bình 11",
    "Mặt tiền nhựa; gần đường Khánh Bình 11",
    "Mặt tiền nhựa; gần đường An Tây 020",
])
def test_near_miss_numbered_local_street_20261219(text):
    from cleansing.feature_extractor import extract_road_tier
    assert extract_road_tier(text) != 2


@pytest.mark.parametrize("text", [
    "Gần đường Khánh Bình 11", "Cách đường Khánh Bình 11 100m",
    "Thông ra đường Khánh Bình 11", "Khánh Bình 11", "Lô Khánh Bình 11",
    "Đường Khánh Bình 11m", "Đường Khánh Bình 11 m2",
    "Đường Khánh Bình 11,5m", "Đường Khánh Bình 11ABC",
])
def test_non_name_numbered_local_street_20261219(text):
    assert extract_road_name(text) is None


# Differential-only records, reviewed against exact-ID offline fragments.
# 93721/93910 repeat the selected An Tay 020 copy; the three 047 records
# repeat one other direct-address pattern. These are not new READY receipts.
@pytest.mark.parametrize("listing_id,text,name", [
    (93721, "Vị trí đất nằm đường An Tây 020 cách ĐT744 chỉ 100m", "An Tay 020"),
    (93910, "Vị trí đất nằm đường An Tây 020 cách ĐT744 chỉ 100m", "An Tay 020"),
    (93728, "Vị trí đường An Tây 047 thông thẳng chợ An Tây, tới KCN Việt Hương 2 chỉ 3 phút", "An Tay 047"),
    (94321, "Vị trí đường An Tây 047 thông thẳng chợ An Tây, tới KCN Việt Hương 2 chỉ 3 phút", "An Tay 047"),
    (94524, "Vị trí đường An Tây 047 thông thẳng chợ An Tây, tới KCN Việt Hương 2 chỉ 3 phút", "An Tay 047"),
])
def test_replay_numbered_local_street_20261219(listing_id, text, name):
    record = normalize_record({"source": "facebook", "title": text,
                               "url": "https://example.invalid/numbered-local-replay"})
    assert record is not None and record["road_name"] == name
    assert record["road_tier"] == 2


# Two independent reviewed patterns, not repost copies. Parent-road names
# do not identify the unnamed access branch; legacy named local branches stay.
PARENT_BRANCH_CASES_20261220 = [
    (94559, "NHÀ PHÚ LỢI", "Vị trí: Đường nhựa thông thoáng, nhánh ng thị minh khai"),
    (94360, "GIÁ CHỈ 1TỶ2 CÓ NGAY LÔ ĐẤT NHÁNH ĐƯỜNG DH608 GẦN TRƯỜNG, CHỢ",
     "Cần bán lô đất nằm trên nhánh đường DH608. Nằm sát mặt đường DH608."),
]


@pytest.mark.parametrize("listing_id,title,description", PARENT_BRANCH_CASES_20261220)
def test_reviewed_parent_branch_20261220_names_only_actual_access(listing_id, title, description):
    assert extract_road_name(title + "\n" + description) is None


@pytest.mark.parametrize("listing_id,title,description", PARENT_BRANCH_CASES_20261220)
def test_normalized_parent_branch_20261220_names_only_actual_access(listing_id, title, description):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/parent-branch-control",
        "title": title, "description": description,
    })
    assert record is not None and record["road_name"] is None


@pytest.mark.parametrize("text", [
    "Lô đất nhánh đường DH608",
    "LO DAT NHANH DUONG DH608",
    "Nhà nhánh ĐT744",
    "Lô đất nằm trên nhánh đường DH609",
    "Nằm trên nhánh DT7A",
    "Đường nhựa thông thoáng, nhánh Nguyễn Thị Minh Khai",
    "DUONG NHUA THONG THOANG, NHANH NG THI MINH KHAI",
    "Đường bê tông 4m, nhánh đường Nguyễn Thị Minh Khai",
    "Đường nhựa thông, nhánh Lê Hồng Phong",
])
def test_parent_branch_20261220_does_not_assign_parent_as_branch_name(text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("text,expected", [
    ("Mặt tiền DH608", "DH608"),
    ("Đường DH608", "DH608"),
    ("Nhánh DT7A, đường bê tông", "DT7A"),
    ("Nhánh đường Phú An 012", "Phu An 012"),
    ("Đường bê tông 4m, nhánh đường Phú An 012", "Phu An 012"),
    ("Đường nhựa thông thoáng, đường Nguyễn Thị Minh Khai", "Nguyen Thi Minh Khai"),
    ("Đường nhựa thông thoáng; mặt tiền Nguyễn Thị Minh Khai", "Nguyen Thi Minh Khai"),
    ("Lô đất gần nhánh đường DH608", None),
    ("Bán nhanh lô đất mặt tiền DH608", "DH608"),
    ("Lô đất nhánh đường DH608; đường Hồng Hà", "Hong Ha"),
    ("Đường nhựa thông, nhánh Lê Hồng Phong; đường Bùi Quốc Khánh", "Bui Quoc Khanh"),
    ("Lô đất nhánh đường DH608; gần đường Hồng Hà", None),
    ("Mặt tiền ĐT744; lô đất nhánh đường DH608", "DT744"),
    ("Đường nhựa thông thoáng, nhánh ng thị minh khai; mặt tiền DH609", "DH609"),
    ("Đường nhựa thông thoáng. Nhánh đường Phú An 012", "Phu An 012"),
    ("Đường nhựa thông thoáng, nhánh đường Hùng Vương 7A", "Hung Vuong 7A"),
])
def test_parent_branch_20261220_preserves_direct_and_named_local_roads(text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("listing_id", [94758])
def test_replay_parent_branch_20261220_reposted_dh608(listing_id):
    # Exact-ID source text hashes match 94360. This is a differential control,
    # not a third independent source pattern or a READY receipt.
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/reposted-parent-branch",
        "title": "GIÁ CHỈ 1TỶ2 CÓ NGAY LÔ ĐẤT NHÁNH ĐƯỜNG DH608 GẦN TRƯỜNG, CHỢ",
        "description": "Cần bán lô đất nằm trên nhánh đường DH608. Nằm sát mặt đường DH608.",
        "default_area": "Bến Cát",
    })
    assert record is not None and record["road_name"] is None


# Two independent source-backed road-name patterns from the 25/12 review.
ROAD_IDENTITY_CASES_20261225 = [
    (95489, "Đường Dx.92. Dt. 6 x70.(410). Thổ cư 70m.\n"
     "Giá ngop. 2ty7. Đường Phan Đăng Lưu. Vào 500m.", "DX92"),
    (95492, "- Đường kia morning. Dân cư đông đúc. Tiện ích đầy đủ", None),
]


@pytest.mark.parametrize("listing_id,text,expected", ROAD_IDENTITY_CASES_20261225)
def test_reviewed_road_identity_20261225(listing_id, text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("listing_id,text,expected", ROAD_IDENTITY_CASES_20261225)
def test_normalized_road_identity_20261225(listing_id, text, expected):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/road-identity-control",
        "title": text, "default_area": "Thủ Dầu Một",
    })
    assert record is not None and record["road_name"] == expected


@pytest.mark.parametrize("text,expected", [
    ("Đường DX.92", "DX92"),
    ("DUONG DX.092", "DX92"),
    ("Mặt tiền đường DX.92; gần đường Phan Đăng Lưu", "DX92"),
    ("Nhánh DX.92, đường bê tông", "DX92"),
    ("Gần đường DX.92", None),
    ("Cách DX.92 100m", None),
    ("Đất DX.92", None),
    ("Đường DX.92abc", None),
    ("Đường DX.92.5", None),
    ("DT. 92m2", None),
    ("Đường DX.9", None),
    ("Gần đường DX.92; đường Hồng Hà", "Hong Ha"),
    ("Đường DX92", "DX92"),
    ("Mặt tiền DX092", "DX92"),
    ("Đường Phan Đăng Lưu", "Phan Dang Luu"),
    ("Đường kia morning", None),
    ("DUONG KIA MORNING VAO TAN NOI", None),
    ("Hẻm kia morning", None),
    ("Đường kia morning; đường Hồng Hà", "Hong Ha"),
    ("Đường kia morning; gần đường Hồng Hà", None),
    ("Đường kia morning; mặt tiền DX92", "DX92"),
    ("Đường Kia Morning Star", "Kia Morning Star"),
    ("Đường Kỳ Đồng", "Ky Dong"),
    ("Đường Đất Cuốc", "Dat Cuoc"),
])
def test_road_identity_20261225_controls(text, expected):
    assert extract_road_name(text) == expected


# Three independent 20261226 concrete-surface misspellings, PII-free fragments.
DEC26_CONCRETE_CASES = [
    (95585, "Đường Bettong 4m ,xe hơi vào tận nhà", "be_tong"),
    (95547, "Tổng 150m2- đường bê tôg 4m thông. Gần DH604", "be_tong"),
    (95555, "1 Xẹt Phan Đăng Lưu , Gần Chợ Bưng Cầu , dân đông , Đường petong 5m rộng", "be_tong"),
]


@pytest.mark.parametrize("listing_id,text,expected", DEC26_CONCRETE_CASES)
def test_dec26_reviewed_concrete_material_typos(listing_id, text, expected):
    from cleansing.feature_extractor import extract_road_type

    assert extract_road_type(text) == expected


@pytest.mark.parametrize("listing_id,text,expected", DEC26_CONCRETE_CASES)
@pytest.mark.parametrize("text_field", ["title", "description"])
def test_dec26_concrete_typos_full_normalization(listing_id, text, expected, text_field):
    raw = {"source": "facebook", "url": "https://example.invalid/dec26-concrete",
           "title": "Bán nhà", "description": "", "area_m2": 150.0, "price_ty": 2.0}
    raw[text_field] = text
    record = normalize_record(raw)
    assert record is not None and record["road_type"] == expected


@pytest.mark.parametrize("text", [
    "đường bê tôg 4m thông", "đường BETTONG 4m", "Đường petong 5m rộng",
])
def test_dec26_material_typos_are_not_street_names(text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("text,expected", [
    ("Đường bê tông 4m, xe hơi vào tận nhà", "be_tong"),
    ("Đường betong 4m, xe hơi vào tận nhà", "be_tong"),
    ("Đường nhựa 6m, xe hơi vào tận nhà", "duong_nhua"),
    ("Đường đất 4m", "duong_dat"),
    ("Nhà khung bettong 4m; đường xe hơi", "hem_xe_hoi"),
    ("Đường xe hơi, gần đường bettong 4m", "hem_xe_hoi"),
    ("Đường xe hơi, cách đường bê tôg 4m 100m", "hem_xe_hoi"),
    ("Đường xe hơi; đường petong 5m dự kiến", "hem_xe_hoi"),
    ("Đường xe hơi; dự kiến đường petong 5m", "hem_xe_hoi"),
    ("Hẻm xe hơi, đường bettong 4m", "hem_xe_hoi"),
    ("Đường petongland 5m", "unknown"),
    ("Đường petong 5m2", "unknown"),
])
def test_dec26_concrete_typo_scope_controls(text, expected):
    from cleansing.feature_extractor import extract_road_type

    assert extract_road_type(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("đường bê tôg 4m thông; đường Hồng Hà", "Hong Ha"),
    ("đường bê tôg 4m thông; gần đường Hồng Hà", None),
    ("Đường Bế Văn Đàn", "Be Van Dan"),
    ("Đường Bê Tôg Sơn", "Be Tog Son"),
    ("Đường Petong Sơn", "Petong Son"),
    ("Đường DX92", "DX92"),
])
def test_dec26_material_name_guard_preserves_other_candidates(text, expected):
    assert extract_road_name(text) == expected


# Exact title tail is truncated before the description's width; this is the
# cause-bearing source fragment for 20261226-150023:95547:road_name.
def test_dec26_truncated_material_title_is_not_named_street():
    assert extract_road_name("Tổng 150m2- đường bê tôg") is None


def test_dec26_truncated_material_title_full_normalization():
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/dec26-truncated-material",
        "title": "Tổng 150m2- đường bê tôg",
        "description": "Tổng 150m2- đường bê tôg 4m thông. Gần DH604",
        "area_m2": 150.0, "price_ty": 2.0,
    })
    assert record is not None and record["road_name"] is None


@pytest.mark.parametrize("text,expected", [
    ("Đường bê tôg; đường Hồng Hà", "Hong Ha"),
    ("Đường bê tôg; gần đường Hồng Hà", None),
])
def test_dec26_truncated_material_candidate_does_not_hide_real_names(text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("Đường petong 4,5m dự kiến; đường xe hơi", "hem_xe_hoi"),
    ("Đường petong 4.5m quy hoạch; đường xe hơi", "hem_xe_hoi"),
    ("Đường bettong 4,5m, xe hơi vào tận nhà", "be_tong"),
    ("Đường bê tôg 4.5m thông", "be_tong"),
    ("Đường petong 5m²", "unknown"),
    ("Đường petong 5 m2", "unknown"),
])
def test_dec26_decimal_width_keeps_planned_surface_guard(text, expected):
    from cleansing.feature_extractor import extract_road_type

    assert extract_road_type(text) == expected


# 27/12: tier attribution uses the direct road, not nearby DH landmarks.
# Exact reduced, PII-free source fragments; 95489/95705 are one repost pattern.
CODED_TIER_REVIEW_CASES = [
    (95519, "Đường nhựa 6m rộng rãi, xe hơi thoải mái.",
     "Cách DH609 chỉ hơn 200m", 3),
    (95518, "An Tây, Bến Cát sát đường DH609",
     "Đường xe hơi khu vực vị trí trung tâm", 3),
    (95547, "Tổng 150m2- đường bê tôg 4m thông",
     "vị trí đẹp - gần đường lớn DH604", 3),
    (95705, "Hiệp An, tdm. Đường Dx.92. Dt. 6 x70.(410).", "", 2),
    (95489, "Hiệp An, tdm. Đường Dx.92. Dt. 6 x70.(410).", "", 2),
]


@pytest.mark.parametrize("listing_id,title,description,expected", CODED_TIER_REVIEW_CASES)
def test_coded_tier_reviewed_source_fragments(listing_id, title, description, expected):
    from cleansing.feature_extractor import extract_road_tier
    assert extract_road_tier(title, description) == expected


@pytest.mark.parametrize("listing_id,title,description,expected", CODED_TIER_REVIEW_CASES)
def test_coded_tier_reviewed_fragments_full_normalization(listing_id, title, description, expected):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/coded-tier-control",
        "title": title, "description": description,
    })
    assert record is not None and record["road_tier"] == expected


@pytest.mark.parametrize("title,description,expected", [
    ("Đường DH609", "", 2),
    ("Mặt tiền DH604", "", 2),
    ("Đường nhựa 6m DH609", "", 2),
    ("Mặt tiền NE3", "", 1),
    ("Đường DG3", "", 2),
    ("Gần chợ; đường DH609", "", 2),
    ("Cách chợ 200m; mặt tiền DH604", "", 2),
    ("Cách DH609 200m; mặt tiền DH604", "", 2),
    ("Mặt tiền DH604", "Gần đường DH609", 2),
    ("Đường nhựa 6m", "Cách DH609 hơn 200m", 3),
    ("Đường xe hơi", "sát đường DH609", 3),
    ("Đường bê tông 4m", "gần đường lớn DH604", 3),
    ("Đường nhựa 6m", "CACH DUONG LON DH609 200m", 3),
    ("Đường xe hơi", "GAN DH604", 3),
    ("Đường xe hơi", "SAT DUONG DH609", 3),
    ("Đường nhựa 6m", "Cách DH609 200m, gần đường DH604", 3),
    ("Đường DX92", "", 2),
    ("Đường ĐX.92", "", 2),
    ("Đường dx . 092", "", 2),
    ("Đường DX 092", "", 2),
    ("Đường xe hơi", "gần đường DX.92", 3),
    ("Đường xe hơi", "cách DX.92 200m", 3),
    ("Nhánh đường DX.92", "", 3),
    ("Hẻm đường DX.92", "", 3),
    ("Đường DX.9.2", "", 0),
    ("Đường DX..92", "", 0),
    ("Đường DX.9200", "", 0),
    ("Đường DX.92m", "", 0),
    ("Đường xe hơi", "DT 92 m2", 3),
])
def test_coded_tier_direct_nearby_dotted_and_near_miss_controls(title, description, expected):
    from cleansing.feature_extractor import extract_road_tier
    assert extract_road_tier(title, description) == expected
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/coded-tier-control",
        "title": title, "description": description,
    })
    assert record is not None and record["road_tier"] == expected


@pytest.mark.parametrize("title,description,expected", [
    ("Đường bê tôg 4m thông", "gần đường lớn DH604", 3),
    ("Đường bê tôg 2m thông", "gần đường lớn DH604", 4),
    ("Đường bê tôg 2,5m thông", "gần đường lớn DH604", 4),
    ("Đường bê tôg 3m thông", "gần đường lớn DH604", 3),
    ("Đường bê tôg 61m thông", "gần đường lớn DH604", 0),
    ("Đường xe hơi", "sát đường lớn DH609", 3),
    ("Đường xe hơi", "SAT DUONG LON DH609", 3),
    ("Đường nhựa 6m", "gần đường bê tôg 2m. Cách DH609 200m", 3),
    ("Đường xe hơi", "nhà đổ bê tôg 4m. Cách DH609 200m", 3),
    ("Đường xe hơi", "đường bê tôg 4m dự kiến. Cách DH609 200m", 3),
    ("Đường petong 2m xe máy", "gần đường lớn DH604", 4),
    ("Đường nhựa 5m", "Vị trí đẹp sát DH601", 3),
])
def test_coded_tier_masked_landmark_keeps_real_access_constraints(title, description, expected):
    from cleansing.feature_extractor import extract_road_tier
    assert extract_road_tier(title, description) == expected
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/coded-tier-constraint",
        "title": title, "description": description,
    })
    # Invalid width leaves the extractor unknown; the existing normalizer's
    # independent configured-road fallback is out of this repair's scope.
    # Do not mistake that pre-existing fallback for a newly specified change.
    normalized_expected = 2 if "61m" in title else expected
    assert record is not None and record["road_tier"] == normalized_expected


# 28/12: 95489 and 95705 share identical repost text, one source pattern.
PARENTHESIZED_AREA_REVIEW_CASES = [
    (95489, "Dt. 6 x70.(410). Thổ cư 70m."),
    (95705, "Dt. 6 x70.(410). Thổ cư 70m."),
]


@pytest.mark.parametrize("listing_id,text", PARENTHESIZED_AREA_REVIEW_CASES)
def test_parenthesized_total_reviewed_extractors(listing_id, text):
    from cleansing.feature_extractor import extract_area, extract_explicit_land_total
    assert extract_explicit_land_total(text) == 410.0
    assert extract_area(text) == 410.0
    parsed = parse_facebook_post(text)
    assert parsed["area_m2"] == 410.0
    assert parsed["frontage_m"] == 6.0
    assert parsed["depth_m"] == 70.0
    assert parsed["tho_cu_m2"] == 70.0


@pytest.mark.parametrize("listing_id,text", PARENTHESIZED_AREA_REVIEW_CASES)
@pytest.mark.parametrize("structured_area", [None, 420.0])
def test_parenthesized_total_reviewed_full_normalization(listing_id, text, structured_area):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/parenthesized-total",
        "title": text, "description": "", "area_m2": structured_area,
        "price_ty": 2.0,
    })
    assert record is not None
    assert record["area_m2"] == 410.0
    assert record["price_per_m2"] == 4.878
    assert record["frontage_m"] == 6.0
    assert record["depth_m"] == 70.0
    assert record["tho_cu_m2"] == 70.0
    assert record["tho_cu_ratio"] == 0.171
    assert "area_from_dimensions" not in record["_integrity_repairs"]
    assert record["measurement_provenance"]["area_m2"] == "declared_text"


@pytest.mark.parametrize("text,expected", [
    ("DT 6x70 (410)", 410.0),
    ("Diện tích: 6m × 70m. (410). Thổ cư 70m2", 410.0),
    ("dt. 6 x 70.(410m2).", 410.0),
    ("DIEN TICH 6*70 (410 m²); thổ cư 70m2", 410.0),
    ("DT: 6x70 (410,5).", 410.5),
    ("DT 6x70 (410.5m2).", 410.5),
    ("DT 6x70 (1.410).", 1410.0),
    ("DT 6x70 (410).\nDT 6x70 (410).", 410.0),
])
def test_parenthesized_total_labeled_variants(text, expected):
    from cleansing.feature_extractor import extract_area, extract_explicit_land_total
    assert extract_explicit_land_total(text) == expected
    assert extract_area(text) == expected
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/parenthesized-variant",
        # A duplicate title/description is one repeated prefix, not two
        # dimension offers inside a description with an unrelated title.
        "title": text.partition("\n")[0], "description": text.partition("\n")[2],
    })
    assert record is not None and record["area_m2"] == expected


@pytest.mark.parametrize("text", [
    "6x70 (410).",                       # No area label: do not invent total.
    "DT 6x70 (410",                      # Unclosed parentheses.
    "DT 6x70 (410m).",                   # Linear meter is not square meters.
    "DT 6x70 (410 triệu).",              # Price, not land area.
    "DT 6x70 (410m2 sàn).",              # Floor area, not land area.
    "DT 6x70 (thổ cư 70).",              # Residential area, not total.
    "DT 6x70 (410) thổ cư.",             # Unitless postfix qualifier.
    "DT 6x70 (410)abc",                  # Token boundary.
    "DT 6x70 (410/420).",                # Ambiguous values.
    "DT 6x70 nhà số (410).",             # Not directly after dimensions.
    "DT 1x70 (410).",                    # Invalid frontage.
    "DT 6x501 (410).",                   # Invalid depth.
    "DT 6x70 (5).",                      # Invalid total.
    "DT 6x70 (100000).",                 # Invalid total.
    "DT 6x70 (410). Lô khác 5x20.",      # Multiple dimension pairs.
    "Bán 2 lô DT 6x70 (410).",           # Multi-lot offer.
    "Diện tích sàn 6x70 (410).",         # Non-land labeled dimensions.
    "Diện tích xây dựng 6x70 (410).",    # Building footprint.
])
def test_parenthesized_total_does_not_promote_near_misses(text):
    from cleansing.feature_extractor import extract_explicit_land_total
    assert extract_explicit_land_total(text) is None


@pytest.mark.parametrize("text,expected", [
    ("DT 6x70", 420.0),
    ("DT 6x70 (410 triệu).", 420.0),
    ("DT 6x70 (thổ cư 70).", 420.0),
    ("DT 6x70 (410m).", 420.0),
    ("DT 6x70. Tổng 400m2", 400.0),
    ("DT 6x70 = 405m2", 405.0),
])
def test_parenthesized_total_preserves_existing_area_controls(text, expected):
    from cleansing.feature_extractor import extract_area
    assert extract_area(text) == expected
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/parenthesized-control",
        "title": text, "description": "",
    })
    # The legacy normalizer already treats bare parenthesized m as area;
    # preserve it without broadening the new explicit-total recognizer.
    normalized_expected = 410.0 if text == "DT 6x70 (410m)." else expected
    assert record is not None and record["area_m2"] == normalized_expected


# Two independent source patterns: 20261229:95727 and aged 20261226:95585.
# Only short contact-redacted cause-bearing fragments, never raw queue text.
DEC29_ROAD_NON_NAME_CASES = [
    (95727, "Đường bê tông 4m ngay hẻm Bách Hoá Xanh chợ An Tây."),
    (95585, "Nhà sổ chung 2 mặt tiền cực thoáng mát .nhà lầu trệt .bình chuẩn 71"),
]


@pytest.mark.parametrize("listing_id,text", DEC29_ROAD_NON_NAME_CASES)
def test_dec29_reviewed_landmark_or_adjective_is_not_road_name(listing_id, text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("listing_id,text", DEC29_ROAD_NON_NAME_CASES)
@pytest.mark.parametrize("placement", ["title", "description", "repeated"])
def test_dec29_reviewed_non_names_through_normalization(listing_id, text, placement):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/dec29-non-name",
        "title": text if placement != "description" else "Bán bất động sản",
        "description": text if placement != "title" else "",
    })
    assert record is not None and record["road_name"] is None
    if listing_id == 95727:
        assert record["road_type"] == "be_tong"
        assert record["road_width_m"] == 4.0
        assert record["ward"] == "An Tây"


@pytest.mark.parametrize("text", [
    "Hẻm Bách Hóa Xanh chợ An Tây",
    "HẺM BÁCH HOÁ XANH CHỢ AN TÂY.",
    "hem bach hoa xanh cho An Tay",
    "Hẻm Bách Hoá Xanh",
    "Mặt tiền cực thoáng mát",
    "2 MAT TIEN CUC THOANG MAT.",
    "Mặt tiền cực thoáng mát thông thoáng",
])
def test_dec29_non_name_collocation_spelling_controls(text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("text,expected", [
    ("Hẻm Bách Hoá Xanh chợ An Tây. Đường Lê Hồng Phong", "Le Hong Phong"),
    ("2 mặt tiền cực thoáng mát. Đường Hồng Hà", "Hong Ha"),
    ("Đường Lê Hồng Phong. Hẻm Bách Hoá Xanh chợ An Tây", "Le Hong Phong"),
    ("Đường DT744. 2 mặt tiền cực thoáng mát", "DT744"),
    ("Hẻm 12 Lê Hồng Phong", "Hem 12 Le Hong Phong"),
    ("Mặt tiền đường An Tây", "An Tay"),
    ("Hẻm Bách Hoa", "Bach Hoa"),
    ("Hẻm Bách Hoá Xanh Sơn", "Bach Hoa Xanh Son"),
    ("Đường Thoáng Mát", "Thoang Mat"),
    ("Đường Cúc Phương", "Cuc Phuong"),
    ("Đường Hồng Hà gần Bách Hoá Xanh chợ An Tây", "Hong Ha"),
    ("Gần đường Lê Hồng Phong. Hẻm Bách Hoá Xanh chợ An Tây", None),
])
def test_dec29_non_name_guards_preserve_near_misses_and_later_roads(text, expected):
    # Hypothetical near-miss names test token boundaries, not new source cases.
    assert extract_road_name(text) == expected
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/dec29-control",
        "title": text, "description": "",
    })
    assert record is not None and record["road_name"] == expected


# 95971/96045 repeat the same loan wording; not independent street evidence.
DEC30_FINANCIAL_NH_CASES = [
    (95971, "Bán chung cư BiCosin Chợ Đình; Giá chốt : 1 tỷ 350 chốt; Hỗ trợ NH 1 tỷ 1"),
    (96045, "Bán chung cư BiCosin chợ đình . Phú Lợi; Giá chốt : 1 tỷ 350 chốt; Hỗ trợ NH 1 tỷ 1"),
]


@pytest.mark.parametrize("listing_id,text", DEC30_FINANCIAL_NH_CASES)
def test_dec30_reviewed_bank_amount_is_not_nh_road(listing_id, text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("listing_id,text", DEC30_FINANCIAL_NH_CASES)
@pytest.mark.parametrize("placement", ["title", "description", "repeated"])
def test_dec30_reviewed_bank_amount_through_normalization(listing_id, text, placement):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/dec30-nh",
        "title": text if placement != "description" else "Bán căn hộ",
        "description": text if placement != "title" else "",
    })
    assert record is not None and record["road_name"] is None
    assert record["price_ty"] == 1.35
    if listing_id == 96045:
        assert record["ward"] == "Phú Lợi"


@pytest.mark.parametrize("text", [
    "Hỗ trợ NH 1 tỷ 1", "HO TRO NH 1 TY 1", "Hỗ trợ NH 900 triệu",
    "Vay NH 1 tỷ", "vay nh 800 trieu", "Hỗ trợ NH 01 tỷ 1",
])
def test_dec30_financial_nh_context_controls(text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("text,expected", [
    ("Đường NH1", "NH1"),
    ("Mặt tiền NH1", "NH1"),
    ("NH 1", "NH1"),
    ("Đường NH1 giá 1 tỷ 1", "NH1"),
    ("Đường NH1. Hỗ trợ NH 1 tỷ 1", "NH1"),
    ("Hỗ trợ NH 1 tỷ 1. Đường NH2", "NH2"),
    ("Hỗ trợ NH 1 tỷ 1. Đường Lê Hồng Phong", "Le Hong Phong"),
    ("Đường NH1. Vay NH 800 triệu", "NH1"),
    ("Gần đường NH1. Hỗ trợ NH 1 tỷ 1", None),
    ("Hỗ trợ NH 1. Đường NH2", "NH1"),
    ("Đường NL1. Hỗ trợ NH 1 tỷ 1", "NL1"),
])
def test_dec30_financial_guard_preserves_actual_road_identity(text, expected):
    assert extract_road_name(text) == expected
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/dec30-nh-control",
        "title": text, "description": "",
    })
    assert record is not None and record["road_name"] == expected


# 31/12 reviewed branch shorthand: two distinct roads/source patterns, no contacts.
DEC31_SLASH_ROADS = [
    (96189, "Cần bán nhà cấp 4 đang hoàn thiện 1/phan đăng lưu đường oto bê tông 4m.",
     "Phan Dang Luu", "be_tong"),
    (96266, "Bán nhà cấp 4 Phú thọ 1/ Lê hồng Phong đường nhựa thông",
     "Le Hong Phong", "duong_nhua"),
]


@pytest.mark.parametrize("listing_id,text,expected,surface", DEC31_SLASH_ROADS)
def test_dec31_reviewed_slash_branch_road_names(listing_id, text, expected, surface):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("placement", ["title", "description", "both"])
@pytest.mark.parametrize("listing_id,text,expected,surface", DEC31_SLASH_ROADS)
def test_dec31_slash_branches_normalize_without_main_frontage_promotion(
    listing_id, text, expected, surface, placement,
):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/dec31-slash",
        "title": text if placement != "description" else "Bán nhà cấp 4",
        "description": text if placement != "title" else "",
    })
    assert record is not None
    assert record["road_name"] == expected
    assert record["road_type"] == surface
    assert record["road_tier"] == 3
    if listing_id == 96266:
        assert record["ward"] == "Phú Thọ"


@pytest.mark.parametrize("text,expected", [
    ("1/Phan Đăng Lưu", "Phan Dang Luu"),
    ("1/ LÊ HỒNG PHONG", "Le Hong Phong"),
    ("Nhà 1/phan dang luu đường bê tông", "Phan Dang Luu"),
    ("Nhà 1/\tLe Hong Phong; Phú Thọ", "Le Hong Phong"),
    ("Nhà 1/ Phan Đăng Lưu, giá 2 tỷ", "Phan Dang Luu"),
    ("Nhà 1/ Lê Hồng Phong. Đường nhựa", "Le Hong Phong"),
])
def test_dec31_slash_known_road_variants(text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("text", [
    "Gần 1/ Phan Đăng Lưu",
    "Cách 1/ Lê Hồng Phong 100m",
    "Diện tích 1/2 phần đất, Phan Đăng Lưu",
    "Ngày 1/12 bán nhà, Lê Hồng Phong",
    "Nhà 11/Phan Đăng Lưu",
    "Nhà 01/ Lê Hồng Phong",
    "Nhà 1/2/ Phan Đăng Lưu",
    "Nhà 1/ Phan Đăng Lưu Minh",
    "Nhà 1/ Lê Hồng Phongabc",
    "Nhà 1/ Bách Hoá Xanh",
    "Nhà 1/ cực thoáng mát",
    "Nhà 1/ Một Tên Chưa Xác Minh",
])
def test_dec31_slash_near_misses_do_not_invent_streets(text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("text,expected", [
    ("Mặt tiền Lê Hồng Phong", "Le Hong Phong"),
    ("Nhánh Phan Đăng Lưu", "Phan Dang Luu"),
    ("Nhà 1/ đường Phan Đăng Lưu", "Phan Dang Luu"),
    ("Nhà 1/ Lê Hồng Phong. Mặt tiền DX072", "DX72"),
    ("Gần 1/ Phan Đăng Lưu. Mặt tiền Lê Hồng Phong", "Le Hong Phong"),
    ("Nhà 1/ Một Tên Chưa Xác Minh. Đường Lê Hồng Phong", "Le Hong Phong"),
])
def test_dec31_existing_explicit_road_priority_is_preserved(text, expected):
    assert extract_road_name(text) == expected


# Differential replay found four additional records with the same 1/ pattern.
# These are source-checked cohort changes, not extra independent Signal cases;
# 95493/95619/95800 repeat the same Phan Dang Luu wording as 96189.
@pytest.mark.parametrize("listing_id,text,expected", [
    (95493, "1/phan dang luu duong oto be tong 4m", "Phan Dang Luu"),
    (95619, "1/phan dang luu duong oto be tong 4m", "Phan Dang Luu"),
    (95800, "1/phan dang luu duong oto be tong 4m", "Phan Dang Luu"),
    (95968, "1/ Le Hong Phong", "Le Hong Phong"),
])
def test_dec31_replay_additional_source_checked_slash_references(listing_id, text, expected):
    assert extract_road_name(text) == expected
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/dec31-replay",
        "title": "Bán nhà", "description": text,
    })
    assert record is not None and record["road_name"] == expected


# Two distinct reviewed branch/access references; no frontage/tier upgrade.
JAN01_BRANCH_REFERENCES = [
    (96423, "Nhà ngay đường nguyễn du vào 50m", "Nguyen Du", 0),
    (96458, "Cần ra gấp dãy trọ nhánh DX27, Phú Mỹ", "DX27", 3),
]


@pytest.mark.parametrize("listing_id,text,expected,tier", JAN01_BRANCH_REFERENCES)
def test_jan01_reviewed_branch_reference_names(listing_id, text, expected, tier):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("listing_id,text,expected,tier", JAN01_BRANCH_REFERENCES)
def test_jan01_normalized_branch_reference_preserves_tier(listing_id, text, expected, tier):
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/jan01-branch",
        "title": "Bán nhà", "description": text,
    })
    assert record is not None
    assert record["road_name"] == expected
    assert record["road_tier"] == tier


@pytest.mark.parametrize("text,expected", [
    ("Nhà ngay đường Nguyễn Du vào 50m", "Nguyen Du"),
    ("Nhà đường Nguyễn Du vào 50 m.", "Nguyen Du"),
    ("Nhà đường Lê Hồng Phong vào 25,5m", "Le Hong Phong"),
    ("Nhà đường Phan Đăng Lưu vào 30.5m", "Phan Dang Luu"),
    ("Cần ra gấp dãy trọ nhánh DX027, Phú Mỹ", "DX27"),
    ("Ra gấp nhà nhánh DX27, Phú Mỹ", "DX27"),
    ("Cần ra gấp đất đường DX072, Định Hòa", "DX72"),
])
def test_jan01_source_pattern_variants(text, expected):
    assert extract_road_name(text) == expected


@pytest.mark.parametrize("text", [
    "Gần đường Nguyễn Du vào 50m",
    "Cách đường Nguyễn Du vào 50m",
    "Nhà thông ra đường Nguyễn Du vào 50m",
    "Nhà đường Nguyễn Du Minh vào 50m",
    "Nhà đường Nguyễn Duabc vào 50m",
    "Nhà đường Một Tên Chưa Xác Minh vào 50m",
    "Nhà đường Nguyễn Du vào 50m2",
    "Nhà đường Nguyễn Du vào 50m²",
    "Nhà đường Nguyễn Du vào 50mabc",
    "Nhà đường Nguyễn Du vào 50",
    "Nhà đường Nguyễn Du vào khoảng 50m",
    "Cần ra gấp dãy trọ gần nhánh DX27, Phú Mỹ",
    "Cần ra gấp nhà cách DX27 50m",
    "Cần ra gấp đất thông ra DX27, Phú Mỹ",
    "Nhà đường nhựa thông ra DX27",
    "Nhà đường nhựa nhánh DX27",
    "Nhà thông ra nhánh DX27",
    "Nhà ra DX27",
])
def test_jan01_nearby_routes_unknown_names_and_non_distances_stay_rejected(text):
    assert extract_road_name(text) is None


@pytest.mark.parametrize("text,expected", [
    ("Nhà đường Nguyễn Du vào 50m. Mặt tiền DX072", "DX72"),
    ("Nhà đường Nguyễn Du vào 50m. Đường Lê Hồng Phong", "Le Hong Phong"),
    ("Gần đường Nguyễn Du vào 50m. Đường Phan Đăng Lưu", "Phan Dang Luu"),
    ("Nhánh DX27, Phú Mỹ", "DX27"),
    ("Mặt tiền DX027", "DX27"),
    ("Cần ra gấp nhà. Đường Nguyễn Du", "Nguyen Du"),
])
def test_jan01_existing_explicit_candidate_priority_is_unchanged(text, expected):
    assert extract_road_name(text) == expected


# Source-reviewed differential records, not extra independent Signal cases.
# 96305 repeats the exact full text of 96458; 94372 uses the same branch phrase.
@pytest.mark.parametrize("listing_id,text", [
    (94372, "Cần ra gấp dãy trọ nhánh DX27"),
    (96305, "Cần ra gấp dãy trọ nhánh DX27"),
])
def test_jan01_replay_additional_source_checked_dx_branch_references(listing_id, text):
    assert extract_road_name(text) == "DX27"
    record = normalize_record({
        "source": "facebook", "url": "https://example.invalid/jan01-replay",
        "title": "Bán nhà", "description": text,
    })
    assert record is not None
    assert record["road_name"] == "DX27"
    assert record["road_tier"] == 3
