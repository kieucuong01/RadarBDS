# Radar BDS — 90-Day Sustainable SEO Roadmap

This roadmap turns daily `/tin-tuc` publishing into a durable topic system instead of a one-off daily topic picker.

Principle: Radar BDS should become the data authority for Bình Dương real-estate search by combining location pages, monthly reports, data explainers, comparison articles, and filtered dashboard CTAs.

## Operating principles

1. **Data-first, not opinion-first** — every article must use production DB numbers or clearly be an evergreen explainer.
2. **Topic clusters beat random posts** — each article supports a pillar/location/report/dashboard path.
3. **Avoid cannibalization** — deduplicate by reader intent, not slug.
4. **Freshness compounds** — after ~60-90 URLs, refresh/update becomes as important as new publishing.
5. **One data atom, two outputs** — every daily SEO run produces a publish/refreshed page plus a social post draft.

## Pillar architecture

```text
/binh-duong
  ├─ /binh-duong/phuong-<ward>
  │    ├─ /bao-cao/<ward>-thang-MM-YYYY
  │    ├─ /tin-tuc/gia-dat-<ward>-hien-bao-nhieu
  │    ├─ /tin-tuc/dat-nen-<ward>-gia-trung-vi
  │    ├─ /tin-tuc/nha-dat-<ward>-khac-dat-nen-the-nao
  │    └─ filtered dashboard: /?tab=signals&ward=<ward>
  ├─ comparison articles
  ├─ buyer explainers
  └─ free tools / calculators
```

## Sustainable content clusters

| Cluster | Funnel stage | Purpose | URL pattern | Internal link targets |
|---|---|---|---|---|
| Giá đất theo phường | TOFU/MOFU | Capture local search | `/tin-tuc/gia-dat-{ward}-hien-bao-nhieu` | ward page, monthly report, dashboard ward filter |
| Đất nền vs nhà đất | TOFU/MOFU | Teach correct price reading | `/tin-tuc/dat-nen-vs-nha-dat-{ward}` | dashboard prop_type filter, report type chart |
| So sánh phường | MOFU | Buyer evaluation | `/tin-tuc/{ward-a}-vs-{ward-b}-nen-xem-khu-nao` | both ward pages, reports, dashboard filters |
| MOS / dưới giá cơ sở | BOFU | Push dashboard usage | `/tin-tuc/mos-la-gi-loc-tin-duoi-gia-co-so` | dashboard `mos_min`, `/san-deal-bds` |
| Báo cáo → tin tức | TOFU/MOFU | Refresh + internal links | `/tin-tuc/tu-bao-cao-thang-MM-phuong-nao-nhieu-tin-dang-kiem-tra` | `/bao-cao`, master report, ward reports |
| Buyer guides | TOFU | Build trust | `/tin-tuc/cach-doc-gia-rao-binh-duong` | valuation tool, dashboard, reports |
| Bến Cát/Mỹ Phước expansion | TOFU/MOFU | New geography | `/tin-tuc/gia-dat-my-phuoc-ben-cat-hien-bao-nhieu` | Bến Cát landing pages, dashboard filters |
| Free tools | Link/share | Durable acquisition | `/dinh-gia-bds`, future calculators | all articles and reports |

## Topic scoring rule

### Quy trình chọn và viết bài theo cụm

Bộ skill cài riêng cho dự án lấy từ [SEO Turbo, phiên bản ffcb6a8](https://github.com/BoxiBoxi/seo-turbo/tree/ffcb6a8f001339a2b06f2a2492304eac653d59af). Tên gọi trong Codex có tiền tố `seo-turbo-`. Dùng `keywords` và `plan` để lập danh sách, `outline`, `write` và `audit` khi làm từng bài. Với bài đủ dữ liệu theo thời gian, dùng `striking`, `refresh` và `report`. Các skill `setup`, `publish`, `social` và `backlinks` dùng khi có nhiệm vụ tương ứng. Dùng hồ sơ sản phẩm tại `.agents/product-marketing.md` và luồng xuất bản Radar hiện có.

Mỗi tuần chọn một nhóm người đọc và một quyết định họ đang cân nhắc. Dùng hub có sẵn làm điểm bắt đầu. Với đợt thử đầu, chọn người mua đất ở Bến Cát đang so các tin trong khu Mỹ Phước. Bài [so sánh Mỹ Phước 1, 2, 3](/tin-tuc/my-phuoc-1-2-3-khac-nhau-the-nao-khi-xem-gia-dat) đã giải đáp câu hỏi tổng quan. Ba câu hỏi dưới đây là giả thuyết để nghiên cứu, chưa có số liệu lượng tìm kiếm.

| Câu hỏi để khảo sát | Bằng chứng cần có để viết được bài riêng | Bước tiếp theo của người đọc |
|---|---|---|
| Cùng tầm 2 tỷ ở Mỹ Phước, diện tích đất nền đang rao chênh nhau thế nào? | Chốt khoảng ngân sách trước khi truy vấn, tách đất nền khỏi nhà xây sẵn, ghi kỳ, số lô và khoảng diện tích từng khu đủ mẫu. Kiểm tra phần ngân sách trong bài so sánh hiện có. | Mở tin cùng khu và ngân sách |
| Hai tin ở Mỹ Phước cùng ghi 100 m² nhưng diện tích đất ở khác nhau thì so giá thế nào? | Một cặp ví dụ có cả diện tích toàn thửa và phần đất ở được ghi rõ. Nêu thông tin người mua cần đối chiếu trên giấy chứng nhận. | Đọc chi tiết từng tin trước khi so đơn giá |
| Một lô ở Bến Cát được đăng lại với giá thấp hơn, làm sao biết giá nào đã đổi? | Một lịch sử giá công khai có ngày quan sát, cùng lô và cùng diện tích. Kiểm tra bài hướng dẫn giảm giá hiện có. | Mở lịch sử giá của tin |

**Đề cương thử cho câu hỏi thứ hai, ngày 02/12/2026.** Tra cụm “Mỹ Phước 3 Bến Cát bán đất 100m2 60m2 thổ cư” thấy nhiều trang danh sách tin. Đây là dấu hiệu người tìm có thể muốn xem hàng đang bán. Lượng tìm kiếm cho câu hỏi so sánh vẫn chưa xác định. Góc biên tập để thử là cách đọc hai tin trước khi đi xem đất. [Danh sách tin Mỹ Phước 3](https://batdongsan.com.vn/ban-dat-nen-du-an-khu-do-thi-my-phuoc-3)

- **Tiêu đề dự kiến** — Hai lô đất cùng 100 m² ở Mỹ Phước, so giá thế nào khi phần đất ở khác nhau?
- **Mở bài** — Đặt giá rao, diện tích toàn thửa và diện tích đất ở của hai tin cạnh nhau. Đơn giá tính trên toàn thửa chỉ cho biết mỗi mét vuông bình quân đang được rao bao nhiêu. Muốn hiểu chênh lệch, còn cần xem phần đất ở, đường vào và vị trí của từng lô.
- **Thân bài** — Cho xem hai tin Radar đã ẩn thông tin liên hệ cùng ngày quan sát. Lập bảng ba số trên, tính đơn giá toàn thửa và chỉ ra dữ kiện còn thiếu. Nếu người đăng chỉ ghi “có thổ cư”, để trống phần diện tích đất ở. Kết bằng liên kết đến bộ lọc khu vực tương ứng. Trước khi xuất bản cần xác minh hai ví dụ và kiểm tra trùng ý định.

1. **Lập danh sách.** Lấy câu hỏi từ truy vấn GSC, câu hỏi khách hàng đã ghi nhận hoặc kết quả tìm kiếm tiếng Việt. Lưu nguyên câu hỏi và nguồn. Với đề tài chưa có dữ liệu GSC, đọc các kết quả hiện ra và ghi điều bài Radar có thể giải đáp bằng ví dụ địa phương.
2. **Chọn URL.** Đọc nội dung các bài gần nhất trong registry và trên web, kể cả bài có tiêu đề khác. Ghi URL hiện trả lời câu hỏi, phần còn thiếu và bằng chứng riêng của Radar. Nếu một đoạn hoặc bảng bổ sung đã đủ trả lời, cập nhật URL đó và xét ứng viên khác cho bài mới. Chấm ứng viên theo bảng bên dưới.
3. **Viết và xuất bản.** Mở bài bằng câu trả lời, sau đó đưa bảng hoặc ví dụ cho phép người đọc tự kiểm tra. Số liệu phải có kỳ, địa bàn, loại tài sản và số mẫu. Dẫn về trang khu vực hoặc bài tổng quan, thêm đường dẫn ngược ở đoạn liên quan, kết bài bằng thao tác phù hợp. Dùng luồng xuất bản và kiểm tra URL hiện hành.
4. **Quyết định viết tiếp.** Ghi ngày phát hành, URL, câu hỏi và CTA vào nhật ký marketing hiện có. Sau 28 ngày đầy đủ, xem truy vấn và hiển thị theo URL trong GSC, lượt nhấp và thao tác tiếp theo trong analytics. Nếu nhiều trang cùng xuất hiện cho một câu hỏi, kiểm tra lại phần chồng lấn. Nếu chưa có hiển thị, kiểm tra lập chỉ mục trước. Ưu tiên câu hỏi tiếp nối khi đã thấy truy vấn liên quan hoặc câu hỏi thực tế từ người mua.

Daily cron/Codex should score candidate actions before writing.

| Score | Criterion | Notes |
|---:|---|---|
| 25 | Long-tail/search intent rõ | People search it beyond today and the angle is specific enough for an early-stage site; e.g. “giá đất Phú Tân”, “Phú Mỹ vs Hiệp An”. |
| 25 | Radar proprietary data advantage | DB has enough listings/signals/price split to make the page unique. |
| 20 | Funnel linkage | Can link to dashboard/report/location/tool with useful filters. |
| 15 | No cannibalization | No existing URL answers the same reader intent. If duplicate, pick another topic or refresh elsewhere; do not count refresh as daily publish success. |
| 15 | Social reuse | Can become one useful Facebook/Zalo/group post with a clear visual/hook. |

Action rule:

| Score | Action |
|---:|---|
| ≥ 75 and no duplicate | Publish new `/tin-tuc` article |
| ≥ 75 but duplicate | Pick another topic or refresh elsewhere; refresh-only is not success for the daily publish cron |
| < 75 | Upgrade the topic with stronger Radar data/funnel/angle or pick another candidate |

## Nhịp chạy của Hermes

| Khi nào | Hermes thực hiện | Đầu ra để anh kiểm tra |
|---|---|---|
| Lần đầu và đầu mỗi tuần | Đọc lịch sử xuất bản. Chọn một cụm, khảo sát truy vấn và các URL có cùng ý định. Chấm các ứng viên theo bảng trên. | Danh sách xếp theo thứ tự viết. Mỗi dòng ghi câu hỏi, nguồn nhu cầu, URL gần nhất, bằng chứng Radar cần lấy và bước tiếp theo cho người đọc. Lưu trong thư mục drafts của marketing để lần chạy sau đọc lại. |
| Mỗi lượt SEO hằng ngày | Đọc danh sách tuần, kiểm tra bài đã đăng từ lần trước, chọn một ứng viên đủ điều kiện. Lấy ví dụ hoặc số liệu, lập đề cương, viết, rà nguồn rồi chạy publisher theo runbook. | Một URL mới khi đủ điều kiện. Ghi ngày, cụm, câu hỏi, nguồn, SHA và kết quả kiểm tra URL, canonical, sitemap, liên kết và CTA vào lịch sử xuất bản hiện có. Nếu bị chặn, ghi bước lỗi và bằng chứng. |
| Cuối tuần | Đối chiếu danh sách dự kiến với bài thực sự đã lên web. Kiểm tra liên kết giữa bài mới, bài tổng quan và trang khu vực; chuyển câu hỏi còn thiếu bằng chứng sang tuần sau. | Các URL đã đăng, việc còn thiếu và cụm đề xuất cho tuần tới. |
| Sau 28 ngày đầy đủ kể từ khi đăng | Dùng GSC xem truy vấn, lượt hiển thị, nhấp, CTR theo URL. Dùng analytics xem lượt mở Maps, tin rao hoặc dashboard. Với bài mới, dùng 28 ngày đầu làm mốc; với bài sửa, đối chiếu hai kỳ. | Ghi quyết định cho từng URL: viết bài tiếp nối, sửa bài hiện tại hoặc chờ thêm dữ liệu. |

Lịch SEO hiện có dành một lượt cho bài mới mỗi ngày theo tiêu chí của publisher. Kế hoạch theo tháng bên dưới là ngân hàng ý tưởng để xét theo bằng chứng và nội dung đã có.

## 90-day roadmap

### Month 1 — Build Thủ Dầu Một foundation

Goal: create enough TDM topical coverage that reports, location pages, and dashboard filters reinforce each other.

| Week | Focus | New pages | Refresh/internal-link |
|---|---|---:|---|
| W1 | Core explainers + high-signal wards | 5–6 | Link `/tin-tuc` hub, `/bao-cao`, dashboard |
| W2 | 13 ward price pages begin | 5–6 | Add links from reports to articles where relevant |
| W3 | Finish key ward price pages | 5–6 | Add dashboard filter CTAs per ward |
| W4 | Comparison pages | 5–6 | Create comparison hub links from related ward pages |

Month 1 article bank:

| Priority | Intent | Suggested title | URL target |
|---:|---|---|---|
| 1 | Giá đất Phú Tân | Giá đất Phú Tân hiện bao nhiêu? Đọc riêng đất nền và nhà đất | `/tin-tuc/gia-dat-phu-tan-hien-bao-nhieu` |
| 2 | Giá đất Phú Mỹ | Giá đất Phú Mỹ hiện bao nhiêu? So đất nền và nhà đất | `/tin-tuc/gia-dat-phu-my-hien-bao-nhieu` |
| 3 | Giá đất Hiệp An | Giá đất Hiệp An Thủ Dầu Một: xem mức giá trung vị thế nào? | `/tin-tuc/gia-dat-hiep-an-thu-dau-mot` |
| 4 | Giá đất Tân An | Giá đất Tân An hiện nay: khi nào nên mở dashboard kiểm tra? | `/tin-tuc/gia-dat-tan-an-thu-dau-mot` |
| 5 | Định Hòa | Giá đất Định Hòa: vì sao phải tách đất nền và nhà đất? | `/tin-tuc/gia-dat-dinh-hoa-thu-dau-mot` |
| 6 | Explainer | Giá trung vị là gì trong dữ liệu nhà đất? | `/tin-tuc/gia-trung-vi-la-gi-trong-du-lieu-nha-dat` |
| 7 | Explainer | Giá rao thấp hơn thị trường có đáng tin không? | `/tin-tuc/gia-rao-thap-hon-thi-truong-co-dang-tin-khong` |
| 8 | MOS | MOS là gì và cách lọc tin dưới giá cơ sở trên Radar BDS | `/tin-tuc/mos-la-gi-loc-tin-duoi-gia-co-so` |
| 9 | Comparison | Phú Tân vs Định Hòa: nên xem khu nào trước? | `/tin-tuc/phu-tan-vs-dinh-hoa-nen-xem-khu-nao` |
| 10 | Comparison | Phú Mỹ vs Hiệp An: khác nhau thế nào khi đọc giá/m²? | `/tin-tuc/phu-my-vs-hiep-an-so-gia-dat` |
| 11 | Buyer guide | Cách đọc giá/m² để không so sai đất nền với nhà đất | `/tin-tuc/cach-doc-gia-m2-khong-so-sai-dat-nen-nha-dat` |
| 12 | Report bridge | Từ báo cáo tháng: phường nào có nhiều tin đáng kiểm tra? | `/tin-tuc/bao-cao-thang-phuong-nao-nhieu-tin-dang-kiem-tra` |

### Month 2 — Expand to Bến Cát and Mỹ Phước

Goal: avoid depending only on TDM, capture industrial-town land demand.

| Week | Focus | New pages | Notes |
|---|---|---:|---|
| W5 | Bến Cát/Mỹ Phước price pages | 5–6 | Use DB only if enough data; otherwise make buyer guide with caveat |
| W6 | TDM vs Bến Cát comparisons | 5–6 | Good MOFU search intent |
| W7 | Buyer guides for Bến Cát | 5–6 | KCN, đất nền, pháp lý caveats; only verified data |
| W8 | Free-tool supporting content | 4–5 | Push `/dinh-gia-bds`, dashboard filters |

Month 2 article bank:

| Intent | Suggested title |
|---|---|
| Mỹ Phước | Giá đất Mỹ Phước Bến Cát hiện bao nhiêu? |
| Bến Cát overview | Bến Cát có những khu nào nên theo dõi khi mua đất? |
| TDM vs Bến Cát | Mua đất Thủ Dầu Một hay Bến Cát: khác nhau ở điểm nào? |
| Mỹ Phước 1/2/3 guide | Mỹ Phước 1, 2, 3 khác nhau thế nào khi xem giá đất? |
| KCN angle | Gần khu công nghiệp có làm giá đất cao hơn không? Cách đọc dữ liệu |
| Buyer guide | 5 bước kiểm tra giá rao trước khi đi xem đất Bình Dương |

### Month 3 — Refresh, consolidate, and build durable assets

Goal: improve winners, reduce thin/duplicate pages, and make the site useful beyond daily articles.

| Week | Focus | Action |
|---|---|---|
| W9 | Refresh top pages | Update numbers, add FAQ/source/freshness |
| W10 | Internal-link consolidation | Link articles ↔ reports ↔ dashboard ↔ tools |
| W11 | Data hub pages | Build/refresh “bảng giá trung vị theo phường” style pages |
| W12 | Free tools / calculators | Ship or improve shareable utilities |

Durable asset ideas:

| Asset | Purpose | Notes |
|---|---|---|
| Giá/m² calculator | Shareable utility | User enters price + area; explains price/m² |
| Compare with ward median | BOFU conversion | Show “cao/thấp hơn giá trung vị phường” with caveat |
| MOS explainer/filter | Dashboard education | Link to `mos_min=10` / `mos_min=15` |
| Bình Dương ward price table | Data hub | Refresh monthly from reports |
| Đi xem đất checklist | TOFU/share | Useful social handoff |

## Internal linking rules

Each new `/tin-tuc` article should include:

- 1 link to the most relevant `/bao-cao` report.
- 1 link to the relevant `/binh-duong/...` location page.
- 1 filtered dashboard CTA.
- 1 link to `/dinh-gia-bds` or `/san-deal-bds` when relevant.
- 2–3 links to related `/tin-tuc` articles once the cluster exists.

Do not overload links. The goal is a clear next step, not a link farm.

## Refresh rules

Refresh an existing article instead of publishing a new one when:

- The same reader intent already exists.
- The article is older than one month and the DB has meaningfully changed.
- A monthly report adds stronger numbers that should be linked.
- GSC later shows impressions but weak CTR/rank.

Refresh checklist:

- Update date/source/freshness.
- Replace stale numbers with current DB numbers.
- Add one table or visual if missing.
- Add internal links to new reports/articles.
- Improve answer-first intro and FAQ.
- Verify live URL and sitemap.

## What not to write

Avoid:

- Generic real-estate articles with no Radar data angle.
- Thin location pages that only swap ward names.
- Planning/infrastructure claims without verified source.
- Duplicate articles that answer the same intent as an existing URL.
- Aggressive “deal ngon”, guaranteed profit, or legal certainty claims.

## Daily cron instruction summary

The daily cron should choose from this priority order:

1. If there is a production blocker: fix/report blocker.
2. Publish 1 new `/tin-tuc` article daily when there is no real blocker, but only after the selected topic clears ≥75/100 and no same-intent duplicate exists.
3. If the first topic is <75 or duplicate, upgrade/pick the next topic until one clears the gate.
4. Refresh/internal links are useful but do not count as success for the daily publish cron unless there is a real production/data blocker.
5. Always return a social draft and a concise verification summary.
