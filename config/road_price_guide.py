"""Dated reading guide. Selected residential entries verified against the signed PDF."""
from urllib.parse import urlencode

SLUG = "bang-gia-dat-duong-my-phuoc-tan-van"
PDF = "https://xdcs.cdnchinhphu.vn/446259493575335936/2026/1/12/87-2025-nq-bang-gia-dat-nam-2026-phat-hanh-signed-1768193916980186481882.pdf"
GAZETTE = "https://congbao.hochiminhcity.gov.vn/cong-bao/van-ban/nghi-quyet/so/87-2025-nq-hdnd/ngay/26-12-2025/48983?cbid=48997"
SEARCH = "/bang-gia-dat-tphcm?q=My+Phuoc+Tan+Van"


def _entry(ward, start, end, price, page, number, *, industrial_excluded=False):
    return {
        "ward": ward, "start": start, "end": end, "residential": price,
        "page": page, "number": number, "industrial_excluded": industrial_excluded,
        "source": f"{PDF}#page={page}",
        "lookup": SEARCH + "&" + urlencode({"area": "PHƯỜNG " + ward.upper()}),
    }


# Residential column as printed, in thousands of VND per square metre.
ROWS = [
    _entry("Chánh Phú Hòa", "Ranh phường Thới Hòa", "Giáp đường Mỹ Phước – Bàu Bàng", 12400, 778, 3, industrial_excluded=True),
    _entry("Hòa Lợi", "Ranh Chánh Hiệp – Hòa Lợi", "Đường ngã ba Lăngxi (ĐH.602)", 12400, 754, 5, industrial_excluded=True),
    _entry("Chánh Hiệp", "Nguyễn Văn Thành", "Ranh phường Bình Dương", 20300, 578, 6),
    _entry("Phú Lợi", "Ranh phường Bình Dương", "Ranh phường Thuận Giao", 20300, 572, 20),
    _entry("Thuận Giao", "Ranh phường Phú Lợi", "Thủ Khoa Huân", 15300, 672, 10),
    _entry("Thuận Giao", "Thủ Khoa Huân", "Ranh phường An Phú", 18500, 672, 9),
    _entry("An Phú", "Thủ Khoa Huân", "Ranh phường An Phú", 22000, 607, 8),
    _entry("An Phú", "Ranh phường Thuận Giao", "Ranh phường Tân Đông Hiệp", 18500, 607, 9),
    _entry("An Phú", "Ranh phường Phú Lợi", "Thủ Khoa Huân", 15300, 607, 10),
    _entry("Tân Đông Hiệp", "Quốc lộ 1K", "Trần Quang Diệu", 27100, 733, 3),
    _entry("Đông Hòa", "Giáp ranh phường Tân Đông Hiệp", "ĐT743A", 27100, 689, 15),
]

GUIDE = {
    "variant": "knowledge",
    "path": "/tin-tuc/" + SLUG,
    "category": {"key": "huong-dan-doc-du-lieu", "label": "Hướng dẫn đọc dữ liệu"},
    "title": "Bảng giá đất đường Mỹ Phước – Tân Vạn 2026 theo đoạn | Radar BDS",
    "description": "Tra 11 dòng giá đất ở tại 8 phường theo Nghị quyết 87/2025/NQ-HĐND. Xem hai mốc của từng đoạn đường, đối chiếu trang gốc và mở sẵn bộ lọc theo phường.",
    "keywords": "bảng giá đất đường Mỹ Phước Tân Vạn, giá đất Thuận Giao, giá đất An Phú, Phụ lục III",
    "breadcrumb_label": "Bảng giá đất đường Mỹ Phước – Tân Vạn theo từng đoạn",
    "hero_title": "Bảng giá đất đường Mỹ Phước – Tân Vạn năm 2026 theo từng đoạn",
    "hero_text": "Chọn phường, tìm hai đầu đoạn đường rồi kiểm tra đúng dòng trong Phụ lục III.",
    "scope_label": "Bình Dương cũ · TP.HCM",
    "source_note": "Phụ lục III, Nghị quyết 87/2025/NQ-HĐND ngày 26/12/2025 của HĐND TP.HCM. Trích cột đất ở từ bản ký, đơn vị gốc 1.000 đồng/m².",
    "primary_cta": "Tra đường Mỹ Phước – Tân Vạn",
    "primary_href": SEARCH,
    "next_step_text": "Công cụ đã điền tên đường. Chọn đúng phường, so hai mốc với vị trí thửa, sau đó mới chọn “Tính theo vị trí”.",
    "social_review_only": True,
    "hide_lead_capture": True,
    "local_links": [
        {"label": "Văn bản trên Công báo TP.HCM", "href": GAZETTE, "description": "Xem Nghị quyết 87/2025/NQ-HĐND và các tệp đính kèm."},
        {"label": "Hướng tuyến Mỹ Phước – Tân Vạn", "href": "/quy-hoach-binh-duong/duong-my-phuoc-tan-van", "description": "Tìm các điểm giao trên bản đồ trước khi tra đoạn."},
        {"label": "Bảng giá đất và giá rao", "href": "/tin-tuc/bang-gia-dat-va-gia-rao-khac-nhau-the-nao", "description": "Chọn dữ liệu phù hợp với câu hỏi của bạn."},
    ],
    "faq": [
        {"q": "Đất ở đường Mỹ Phước – Tân Vạn tại Thuận Giao có giá bao nhiêu theo bảng năm 2026?",
         "a": "Trang 672 của bản ký ghi 15,3 triệu đồng/m² từ ranh phường Phú Lợi đến Thủ Khoa Huân và 18,5 triệu đồng/m² từ Thủ Khoa Huân đến ranh phường An Phú. Hai mức này thuộc cột đất ở."},
        {"q": "Tin đăng ghi cách Mỹ Phước – Tân Vạn 100 m thì chọn đoạn nào?",
         "a": "Khoảng cách 100 m chưa cho biết lô đất tiếp giáp đường nào. Hãy xin ghim vị trí, tên đường hoặc lối vào trước lô và hai giao điểm gần nhất. Nếu đó là đường nhánh có tên, hãy tra tên đường nhánh trước."},
        {"q": "Vì sao tra tên đường lại thấy nhiều dòng hơn bảng trong bài?",
         "a": "Bài chọn 11 dòng để đối chiếu. Công cụ còn tìm trong tên đường khác và các mốc đầu, cuối đoạn. Kiểm tra cột tên đường trước khi dùng một kết quả."},
    ],
    "article": {
        "published_at": "2026-12-30", "modified_at": "2026-12-30",
        "road_table": {"rows": ROWS, "pdf": PDF},
        "intro": [
            "Ở phường Thuận Giao, cột đất ở trên đường Mỹ Phước – Tân Vạn ghi 15,3 triệu đồng/m² từ ranh Phú Lợi đến Thủ Khoa Huân. Qua mốc Thủ Khoa Huân về phía ranh An Phú, bảng ghi 18,5 triệu đồng/m². Chỉ biết tên đường và phường vẫn có thể chọn nhầm dòng.",
            "Các mức dưới đây trích từ bảng giá đất lần đầu áp dụng từ 01/01/2026 theo Nghị quyết 87/2025/NQ-HĐND của TP.HCM. Bảng chỉ minh họa cách tra cột đất ở. Giá rao, giá giao dịch và số tiền phải nộp cho một hồ sơ là những câu hỏi riêng.",
        ],
        "sections": [
            {"id": "hai-moc-giong-nhau", "heading": "Cùng ghi Thủ Khoa Huân đến ranh An Phú, chọn dòng nào?",
             "paragraphs": [
                 "Hãy nhìn tên phường ở đầu trang phụ lục. Tại trang 607, dòng 8 thuộc bảng An Phú ghi 22 triệu đồng/m². Tại trang 672, dòng 9 thuộc bảng Thuận Giao ghi 18,5 triệu đồng/m². Cả hai dòng cùng ghi hai mốc trên.",
                 "Nếu bạn chỉ nhận được ảnh chụp một dòng giá, hãy xin thêm phần tiêu đề phường và đơn vị tính. Với thửa sát ranh hoặc còn mang địa chỉ cũ, cần xác nhận địa bàn của thửa trước khi chọn bảng. Đừng tự chọn mức thấp hơn hay lấy trung bình hai dòng.",
             ]},
            {"id": "doc-don-vi", "heading": "Đọc số 20.300 ở trang 572 như thế nào?",
             "paragraphs": [
                 "Trong bảng phường Phú Lợi, dòng 20 ghi 20.300 ở cột đất ở. Đầu bảng ghi đơn vị 1.000 đồng/m². Nhân 20.300 với 1.000 được 20.300.000 đồng/m², tức 20,3 triệu đồng/m².",
                 "Ví dụ giả định, nếu người bán báo giá 2,5 tỷ đồng cho 100 m², đơn giá rao là 25 triệu đồng/m². Chênh lệch với con số trong phụ lục chưa cho biết lô đất đắt hay rẻ. Muốn so giá rao, hãy tìm các lô cùng loại, cùng đoạn và có đường vào tương tự.",
             ], "links": [{"label": "Kiểm tra đơn giá rao của một lô đất", "href": "/dinh-gia-bds", "track": "road_guide_valuation"}]},
            {"id": "chon-dung-duong", "heading": "Phân biệt tên đường với mốc giao cắt",
             "paragraphs": [
                 "Ví dụ, ở trang 585, một đoạn Huỳnh Văn Lũy bắt đầu tại Mỹ Phước – Tân Vạn và kết thúc ở Võ Văn Kiệt. Dù tìm thấy cụm Mỹ Phước – Tân Vạn trong dòng này, giá trên dòng thuộc đường Huỳnh Văn Lũy.",
                 "Khi mở công cụ, đọc lần lượt tên phường, tên đường, mốc từ và mốc đến. Ở Hòa Lợi và Chánh Phú Hòa, hai dòng được chọn còn loại trừ đất thuộc cụm công nghiệp, khu công nghiệp. Giữ cả ghi chú này nếu bạn lưu lại bảng.",
             ], "links": [{"label": "Đối chiếu dòng Huỳnh Văn Lũy ở trang 585", "href": PDF + "#page=585", "track": "road_guide_source"}]},
            {"id": "pham-vi", "heading": "Khi nào cần kiểm tra thêm văn bản?",
             "paragraphs": [
                 "Bài giữ nguyên mốc văn bản ngày 26/12/2025 để bạn tra lại từng dòng. Trước khi dùng cho hồ sơ, hãy kiểm tra văn bản sửa đổi, hệ số điều chỉnh và quy định tại ngày giải quyết với cơ quan có thẩm quyền. Không dùng bảng trích này để tự kết luận nghĩa vụ tài chính.",
             ], "links": [{"label": "Mở bản ký Nghị quyết 87 và các phụ lục", "href": PDF, "track": "road_guide_source"}]},
        ],
        "checklist": [
            "Thửa đất thuộc phường nào theo địa giới dùng trong bảng?",
            "Mặt trước thửa giáp đường chính, đường nhánh hay hẻm? Hai mốc kẹp vị trí là gì?",
            "Đã kiểm tra đúng cột mục đích sử dụng đất, đơn vị và điều kiện loại trừ chưa?",
            "Khi lưu kết quả, đã ghi số nghị quyết, tên phường, số trang và số thứ tự dòng chưa?",
        ],
    },
}
