import re
import shutil
from pathlib import Path

import pytest


def _client():
    import app as app_module

    app_module.app.config.update(TESTING=True)
    return app_module.app.test_client()


def _chrome_executable():
    candidates = [
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    pytest.skip("Chrome/Chromium executable is unavailable")


def _map_asset_versions(markup: str) -> dict[str, str]:
    versions = {}
    for asset in ("js/main/listing_map.js", "css/main/listing_map.css"):
        lines = [line for line in markup.splitlines() if asset in line]
        assert len(lines) == 1
        match = re.search(r"\?v=([A-Za-z0-9-]+)", lines[0])
        assert match is not None
        versions[asset] = match.group(1)
    return versions


def test_admin_map_header_keeps_controls_separate_at_narrow_widths():
    playwright = pytest.importorskip("playwright.sync_api")
    from jinja2 import Template

    template = Template(Path("templates/partials/listing_map_workspace.html").read_text(encoding="utf-8"))
    css = "\n".join(Path(path).read_text(encoding="utf-8") for path in (
        "static/css/main/base.css", "static/css/main/listing_map.css"))
    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=_chrome_executable(), headless=True)
        for width, grouped in ((320, False), (390, False), (565, False), (1100, False), (1100, True)):
            page = browser.new_page(viewport={"width": width, "height": 844})
            page.set_content(f"<style>{css}</style>" + template.render(USER_TIER="admin"))
            page.evaluate("""grouped => {
              const workspace = document.getElementById('listingMapWorkspace');
              workspace.hidden = false;
              workspace.classList.add('is-focus-mode');
              workspace.classList.toggle('has-group-panel', grouped);
              document.getElementById('listingMapAreaHost').innerHTML =
                '<details class="planning-area-menu"><summary>Thủ Dầu Một · Bình Dương</summary></details>';
            }""", grouped)
            layout = page.locator('.listing-map-workspace-head').evaluate("""header => {
              const rect = node => {const r = node.getBoundingClientRect(); return {left:r.left,right:r.right,top:r.top,bottom:r.bottom};};
              const visible = selector => Array.from(header.querySelectorAll(selector)).filter(n => n.getClientRects().length);
              return {header:rect(header), columns:visible(':scope > div').map(rect),
                buttons:visible('.listing-map-head-actions button').map(n => ({...rect(n),fits:n.scrollWidth <= n.clientWidth})),
                title:rect(header.querySelector('h2')),
                area:rect(header.querySelector('.listing-map-area-control'))};
            }""")
            for left, right in zip(layout["columns"], layout["columns"][1:]):
                assert left["right"] <= right["left"] + 1, (width, grouped, layout)
            for left, right in zip(layout["buttons"], layout["buttons"][1:]):
                assert left["right"] <= right["left"] + 1, (width, grouped, layout)
            assert all(button["fits"] for button in layout["buttons"]), (width, grouped, layout)
            assert all(layout["header"]["left"] <= b["left"] and b["right"] <= layout["header"]["right"] for b in layout["buttons"]), (width, grouped, layout)
            assert layout["title"]["right"] <= layout["area"]["left"], (width, grouped, layout)
            page.close()
        browser.close()


def test_dashboard_renders_lazy_accessible_map_launcher_and_workspace():
    response = _client().get("/")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert (
        '<button id="listingMapLauncher" type="button"'
        in html
    )
    assert 'aria-controls="listingMapWorkspace"' in html
    assert "Xem trên Maps" in html
    assert 'class="listing-map-launcher-icon"' in html
    assert 'aria-hidden="true"' in html
    assert 'id="listingMapWorkspace"' in html
    assert 'role="dialog"' in html
    assert 'aria-modal="false"' in html
    assert 'aria-labelledby="listingMapTitle"' in html
    assert 'aria-describedby="listingMapDescription"' not in html
    assert 'id="listingMapDescription"' not in html
    assert 'class="listing-map-head-main"' in html
    assert 'class="listing-map-title-detail"' in html
    assert "Radar BĐS Maps" in html
    assert 'id="listingMapClose"' in html
    assert 'aria-label="Đóng bản đồ"' in html
    assert 'id="listingMapStatus"' in html
    assert 'role="status"' in html
    assert 'aria-live="polite"' in html
    assert 'aria-busy="false"' in html
    assert 'class="listing-map-precision-legend"' in html
    for label in ("Chính xác", "Theo đường", "Theo khu vực", "Theo phường"):
        assert label in html
    for precision in ("exact", "road", "landmark", "ward"):
        assert f"listing-map-precision-{precision}" in html
    for hook in (
        "listingMapCanvas",
        "listingMapPanel",
        "listingMapMobileSheet",
    ):
        assert f'id="{hook}"' in html
    assert 'id="listingMapMobileSheet"' in html
    assert 'data-state="collapsed"' in html
    assert 'id="listingMapFilterButton"' not in html
    assert 'id="listingMapGridButton"' not in html
    assert "Xem dạng lưới" not in html
    assert 'id="listingMapFilterSummary"' in html
    assert 'id="listingMapEditModeToggle"' not in html
    assert 'name="date_range" value="6m"' not in html
    assert 'name="date_range" value="1y"' not in html
    assert 'name="date_range" value="all"' not in html
    assert "static/js/main/listing_map.js" in html
    assert "static/css/main/listing_map.css" in html
    versions = _map_asset_versions(html)
    assert versions["js/main/listing_map.js"] == versions["css/main/listing_map.css"]
    assert "listing-map-admin-edit-mode-20260820" not in html
    assert "listing-map-singleton-modal-20260814" not in html
    assert "listing-map-touch-target-20260814" not in html
    assert "listing-map-marker-hierarchy-20260814" not in html
    assert "listing-map-price-zoom-20260813" not in html
    assert "listing-map-compact-labels-20260813" not in html
    assert "window.RADAR_MAP_VENDOR" in html
    assert not re.search(
        r"<(?:script|link)[^>]+(?:leaflet\.js|leaflet\.css)",
        html,
        re.I,
    )


def test_workspace_omits_official_gis_and_nearby_visuals():
    response = _client().get("/")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "listing-map-official-gis" not in html
    assert "listingMapOfficialGisLink" not in html
    assert "Quy hoạch sử dụng đất &amp; xây dựng" not in html
    assert "listing-map-precision-nearby" not in html
    assert "Gần đúng" not in html


def test_listing_map_admin_edit_toggle_is_admin_only_and_accessible():
    root = Path(__file__).resolve().parent.parent
    workspace = (root / "templates/partials/listing_map_workspace.html").read_text(
        encoding="utf-8"
    )
    script = (root / "static/js/main/listing_map.js").read_text(encoding="utf-8")
    styles = (root / "static/css/main/listing_map.css").read_text(
        encoding="utf-8"
    )

    assert "{% if USER_TIER == 'admin' %}" in workspace
    assert 'id="listingMapEditModeToggle"' in workspace
    assert 'aria-pressed="false"' in workspace
    assert "Sửa định vị" in workspace
    assert "toggleAdminEditMode" in workspace
    assert "state.adminEditMode = false" in script
    assert "syncAdminEditModeToggle" in script
    assert '.listing-map-edit-toggle[aria-pressed="true"]' in styles


def test_saved_listings_route_omits_map_launcher_and_workspace():
    response = _client().get("/bds-da-luu")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'id="listingMapLauncher"' not in html
    assert 'id="listingMapWorkspace"' not in html


def test_launcher_contract_supports_only_deal_and_listing_tabs():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    core = (root / "static/js/main/core.js").read_text(encoding="utf-8")
    listings = (root / "static/js/main/listings.js").read_text(
        encoding="utf-8"
    )
    layout = (root / "static/css/main/layout.css").read_text(
        encoding="utf-8"
    )

    assert "function syncListingMapLauncher" in core
    assert "tabId === 'signals' || tabId === 'all'" in core
    assert "function getListingMapFilterSnapshot" in core
    assert "window.openListingMap = lazyOpenListingMap" in core
    assert "syncListingMapLauncher(tabId)" in core
    assert "window.RadarListingsState" in listings
    assert "isCompleteOnly" in listings
    assert ".listing-map-launcher" in layout
    assert "position: fixed" in layout
    assert "left: 50%" in layout
    assert "bottom: 28px" in layout


def test_listing_map_assets_warm_without_blocking_initial_dashboard_render():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    core = (root / "static/js/main/core.js").read_text(encoding="utf-8")

    assert "function warmListingMapAssets" in core
    assert "window.RadarListingMap.loadLeaflet()" in core
    assert "requestIdleCallback" in core
    assert "pointerenter" in core
    assert "focus" in core
    assert "await warmListingMapAssets()" in core


def test_shared_listing_map_startup_excludes_flag_and_preserves_history():
    root = Path(__file__).resolve().parent.parent
    boot = (root / "static/js/main/boot.js").read_text(encoding="utf-8")
    core = (root / "static/js/main/core.js").read_text(encoding="utf-8")
    map_script = (root / "static/js/main/listing_map.js").read_text(
        encoding="utf-8"
    )

    assert (
        "const shouldOpenListingMap = searchParams.get('map') === '1'"
        in boot
    )
    assert "searchParams.delete('map');" in boot
    assert "searchParams.delete('region');" in boot
    assert "planningRegion: initialPlanningRegion" in boot
    assert "initialSharedOpen: true" in boot
    assert "async function lazyOpenListingMap(options = {})" in core
    assert "window.RadarListingMap.open(snapshot, options)" in core
    assert "root.history.replaceState" in map_script
    assert "root.history.pushState" in map_script
    assert "root.history.back()" in map_script


def test_all_listings_script_warms_after_load_and_before_tab_click():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    core = (root / "static/js/main/core.js").read_text(encoding="utf-8")

    assert "function warmListingsAssets" in core
    assert "function scheduleListingsWarmup" in core
    assert 'querySelectorAll(\'[data-tab-target="all"]\')' in core
    assert "await warmListingsAssets()" in core


def test_dashboard_badges_do_not_render_a_false_zero_before_counts_load():
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    html = (root / "templates/index.html").read_text(encoding="utf-8")
    core = (root / "static/js/main/core.js").read_text(encoding="utf-8")
    html = html.replace(
        '{% include "partials/product_mobile_nav.html" %}',
        (root / "templates/partials/product_mobile_nav.html").read_text(encoding="utf-8"),
    )
    placeholder = chr(0x2026)

    for badge_id in (
        "badgeSignals",
        "badgeTotal",
        "mobileBadgeSignals",
        "mobileBadgeTotal",
    ):
        assert re.search(
            rf'id="{badge_id}"[^>]*>{re.escape(placeholder)}<', html
        )
        assert not re.search(rf'id="{badge_id}"[^>]*>0<', html)
    assert f"source.textContent || '{placeholder}'" in core


def test_workspace_js_has_history_focus_abort_and_honest_group_contracts():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    script = (root / "static/js/main/listing_map.js").read_text(
        encoding="utf-8"
    )
    styles = (root / "static/css/main/listing_map.css").read_text(
        encoding="utf-8"
    )

    for contract in (
        "new AbortController()",
        "summarySequence += 1",
        "itemSequence += 1",
        "root.history.pushState",
        'win.addEventListener("popstate"',
        'event.key === "Escape"',
        'event.key !== "Tab"',
        "state.map.remove()",
        "state.previousFocus.focus()",
        "root.L.circleMarker",
        "precisionCopy(group.precision)",
        "safeCount(summary.unmapped_count)",
        "safeCount(summary.landmark_count)",
        'script.crossOrigin = "anonymous"',
        'link.crossOrigin = "anonymous"',
    ):
        assert contract in script
    assert "item.description" not in script
    assert "@media (max-width: 760px)" in styles
    assert "min-height: 44px" in styles
    assert "@media (prefers-reduced-motion: reduce)" in styles
    assert ".listing-map-precision-landmark" in styles
    assert re.search(
        r"\.listing-map-precision-landmark\s*\{[^}]*#be123c",
        styles,
        re.S,
    )
    assert "state.userAccuracyCircle = root.L.circle(" in script
    add_marker_source = script.split("function addMarker(group)", 1)[1].split(
        "function setSummaryStatus", 1
    )[0]
    assert "root.L.circleMarker(" in add_marker_source
    assert "root.L.circle(" not in add_marker_source
    assert "safeCount(summary.nearby_count)" not in script
    assert "listing_map_official_gis_opened" not in script
    assert "listingMapOfficialGisLink" not in script
    assert ".listing-map-precision-nearby" not in styles
    assert ".listing-map-official-gis" not in styles


def test_initial_fit_bounds_cannot_outlive_a_fast_map_close():
    script = Path("static/js/main/listing_map.js").read_text(encoding="utf-8")
    fit_bounds_options = script.split(
        "state.map.fitBounds(bounds, {", 1
    )[1].split("});", 1)[0]

    assert "animate: false" in fit_bounds_options


def test_listing_map_refreshes_existing_marker_radii_after_zoom():
    script = Path("static/js/main/listing_map.js").read_text(encoding="utf-8")

    refresh_source = script.split(
        "function refreshMarkerRadii()", 1
    )[1].split("function clearAdminEditLayers", 1)[0]
    assert "state.markerLayer.eachLayer" in refresh_source
    assert "state.map.getZoom()" in refresh_source
    assert "layer.setRadius(markerRadius(layer._radarPrecision, zoom))" in refresh_source

    init_source = script.split("function initMap(L, openingBounds)", 1)[1].split(
        "function clearAdminEditLayers", 1
    )[0]
    assert 'state.map.on("zoomend", function ()' in init_source
    assert "refreshMarkerRadii();" in init_source

    add_marker_source = script.split("function addMarker(group)", 1)[1].split(
        "function setSummaryStatus", 1
    )[0]
    assert "markerStyle(group.precision, state.map.getZoom())" in add_marker_source
    assert "marker._radarPrecision = group.precision" in add_marker_source


def test_listing_map_marker_labels_have_compact_price_and_count_styles():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    styles = (root / "static/css/main/listing_map.css").read_text(
        encoding="utf-8"
    )

    assert ".listing-map-marker-label-price" in styles
    assert ".listing-map-marker-label-count" in styles
    assert ".listing-map-marker-label-main" in styles
    assert ".listing-map-marker-label-sub" in styles
    assert "width: 92px !important" in styles
    assert "height: 30px !important" in styles
    assert "width: 44px !important" in styles
    assert "height: 18px !important" in styles
    assert "font-size: 0.54rem" in styles
    assert "line-height: 1.08" in styles
    assert 'font-family: "Segoe UI", Arial, sans-serif' in styles


def test_rendered_map_labels_are_clickable_group_targets():
    root = Path(__file__).resolve().parent.parent
    script = (root / "static/js/main/listing_map.js").read_text(
        encoding="utf-8"
    )
    styles = (root / "static/css/main/listing_map.css").read_text(
        encoding="utf-8"
    )

    labels_source = script.split("function refreshMarkerLabels()", 1)[1].split(
        "function scheduleMarkerLabelRefresh", 1
    )[0]
    assert "var labelMarker = root.L.marker" in labels_source
    assert "interactive: true" in labels_source
    assert "keyboard: false" in labels_source
    assert "bubblingMouseEvents: false" in labels_source
    assert 'labelMarker.on("click", function ()' in labels_source
    assert "selectGroup(group);" in labels_source
    assert "labelMarker.addTo(state.markerLabelLayer);" in labels_source
    assert re.search(
        r"\.listing-map-marker-label\s*\{[^}]*pointer-events:\s*auto;",
        styles,
        re.S,
    )
    assert re.search(
        r"\.listing-map-marker-label\s*\{[^}]*cursor:\s*pointer;",
        styles,
        re.S,
    )


def test_listing_map_header_is_compact_and_floats_above_canvas():
    root = Path(__file__).resolve().parent.parent
    styles = (root / "static/css/main/listing_map.css").read_text(
        encoding="utf-8"
    )

    assert ".listing-map-head-main" in styles
    assert ".listing-map-title-detail" in styles
    assert "flex-wrap: nowrap" in styles
    assert "overflow-x: auto" in styles
    assert '.listing-map-workspace .listing-map-workspace-head{position:absolute' in styles
    assert '.listing-map-workspace,.listing-map-workspace.listings-hidden{grid-template-rows:minmax(0,1fr)}' in styles


def test_listing_map_assets_share_cache_version():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    template = (root / "templates/index.html").read_text(encoding="utf-8")

    versions = _map_asset_versions(template)
    assert versions["js/main/listing_map.js"] == versions["css/main/listing_map.css"]
    assert "listing-map-admin-edit-mode-20260820" not in template
    assert "listing-map-singleton-modal-20260814" not in template
    assert "listing-map-touch-target-20260814" not in template
    assert "listing-map-marker-hierarchy-20260814" not in template
    assert "js/main/core.js') }}?v=map-area-defaults-v1" in template
    assert "js/main/filters.js') }}?v=listing-search-20261208" in template
    assert "js/main/area_scope.js') }}?v=maps-controls-20261028" in template
    assert "js/main/boot.js') }}?v=listing-province-20261104" in template
    assert "js/main/planning_parcels.js') }}?v=parcel-recovery-20261207" in template
    assert "js/main/planning_corner_saved.js') }}?v=corner-saved-20261103" in template
    assert "js/main/planning_overlay.js') }}?v=maps-no-default-20261216" in template
    assert "js/main/planning_native_tiles.js') }}?v=partition-summary-overview-20261101" in template
    assert "js/main/satellite_osm_labels.js') }}?v=public-geometry-20261101" in template
    assert "js/main/planning_administrative.js') }}?v=parcel-ux-20261031b" in template
    assert "listing-map-price-zoom-20260813" not in template
    assert "listing-map-compact-labels-20260813" not in template
    assert "js/main/core.js') }}?v=listing-workspace-20260811" not in template
    assert "js/main/boot.js') }}?v=scope-filter-storage-20260807" not in template
    assert "listing-map-label-font-20260807" not in template


def test_listing_map_workspace_body_gets_stable_remaining_height():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    styles = (root / "static/css/main/listing_map.css").read_text(
        encoding="utf-8"
    )

    assert "grid-template-rows: auto auto minmax(0, 1fr);" in styles
    assert "grid-template-rows: auto auto auto minmax(0, 1fr);" not in styles


def test_desktop_map_retains_sidebar_filters_and_keeps_listing_rail():
    styles = Path("static/css/main/listing_map.css").read_text(encoding="utf-8")

    assert re.search(
        r"\.listing-map-workspace\s*\{[^}]*left:\s*280px;",
        styles,
        re.S,
    )
    assert re.search(
        r"\.listing-map-workspace-body\s*\{[^}]*"
        r"grid-template-columns:\s*minmax\(0,\s*1fr\)\s+370px;",
        styles,
        re.S,
    )
    assert ".listing-map-panel-tabs" in styles
    assert ".listing-map-recent" in styles
    assert re.search(r'body\.listing-map-open \.sidebar\s*\{[^}]*display:\s*flex;',styles,re.S)
    assert 'body.listing-map-open #listingMapFilterButton{display:none}' not in styles


def test_mobile_map_workspace_uses_filter_button_and_newest_deal_bottom_sheet():
    styles = Path("static/css/main/listing_map.css").read_text(encoding="utf-8")

    mobile = styles.split("@media (max-width: 760px)", 1)[1]
    assert re.search(r"\.listing-map-workspace\s*\{[^}]*left:\s*0;", mobile, re.S)
    assert re.search(
        r"\.listing-map-mobile-sheet\s*\{[^}]*"
        r"height:\s*clamp\(236px,\s*34dvh,\s*320px\);",
        mobile,
        re.S,
    )
    assert re.search(
        r"\.listing-map-filter-button\s*\{[^}]*display:\s*inline-flex;",
        mobile,
        re.S,
    )


@pytest.mark.parametrize("width,height,safe_top,safe_bottom", [(327, 709, 44, 34), (390, 844, 47, 34), (320, 568, 0, 0)])
def test_mobile_controls_do_not_overlap_header_loading_or_layer_dock(width, height, safe_top, safe_bottom):
    playwright = pytest.importorskip("playwright.sync_api")
    css = "\n".join(Path(path).read_text(encoding="utf-8") for path in (
        "static/css/main/listing_map.css", "static/css/main/planning_overlay.css", "static/css/main/planning_mobile.css"))
    html = f"""<style>{css}</style><style>
    *{{box-sizing:border-box}} body{{margin:0}}
    .leaflet-top{{position:absolute;z-index:1000;top:0}} .leaflet-left{{left:0}} .leaflet-right{{right:0}}
    .leaflet-control{{clear:both;position:relative;float:left;margin-left:8px}}
    .leaflet-control-zoom button,.leaflet-control-layers-toggle{{display:block;width:44px;height:44px}}
    .listing-map-workspace{{--map-header-height:{48 + safe_top}px}}
    .listing-map-workspace .listing-map-workspace-head{{padding-top:{4 + safe_top}px}}
    .listing-map-workspace .listing-map-status{{bottom:{60 + safe_bottom}px}}
    .listing-map-workspace.is-focus-mode .planning-layer-dock{{bottom:{4 + safe_bottom}px}}
    </style><section class="listing-map-workspace is-focus-mode">
    <header class="listing-map-workspace-head"><h2>Radar BĐS Maps</h2><button>×</button></header>
    <div class="listing-map-status" aria-busy="false">28 tin trong vùng nhìn · 18 vị trí</div>
    <div class="listing-map-workspace-body"><div class="listing-map-canvas leaflet-container" style="position:relative">
    <div class="leaflet-top leaflet-left"><div class="leaflet-control leaflet-control-zoom"><button>+</button><button>−</button></div></div>
    <div class="leaflet-top leaflet-right"><div class="leaflet-control leaflet-control-layers"><a class="leaflet-control-layers-toggle">Nền</a></div></div>
    <div class="planning-map-ui"><div class="planning-map-toolbar">
    <div><button class="planning-filter-button" aria-pressed="false">Lọc tin</button></div>
    <div><details class="planning-map-popover planning-parcel-search"><summary>Tờ/thửa</summary><form class="planning-map-form">Tra thửa đất</form></details></div>
    <button class="planning-listings-toggle" aria-pressed="true">Ẩn tin đăng</button>
    <div><button class="planning-layer-chip" aria-pressed="false">Ranh thửa</button></div>
    <button class="planning-layer-chip" aria-pressed="false">Địa giới (mới)</button><button class="planning-layer-chip" aria-pressed="true">Địa giới (cũ)</button></div>
    <div class="planning-map-activity">Đang tải bản đồ…</div>
    <div class="planning-opacity-control"><button>+</button><input type="range"><output>65%</output><button>−</button></div>
    <div class="planning-layer-dock"><button class="planning-layer-chip" aria-pressed="true">QH SDĐ 2030</button><button class="planning-layer-chip">QH Chung</button></div>
    </div></div></div></section>"""
    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(executable_path=_chrome_executable(), headless=True)
        page = browser.new_page(viewport={"width": width, "height": height})
        page.set_content(html)
        boxes = {name: page.locator(selector).bounding_box() for name, selector in {
            "header": ".listing-map-workspace-head", "toolbar": ".planning-map-toolbar",
            "zoom": ".leaflet-control-zoom", "base": ".leaflet-control-layers", "loading": ".planning-map-activity",
            "opacity": ".planning-opacity-control", "count": ".listing-map-status", "dock": ".planning-layer-dock",
        }.items()}
        assert boxes["header"]["x"] == boxes["header"]["y"] == 0
        assert boxes["header"]["width"] == width
        assert page.locator(".listing-map-workspace-head").evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(255, 255, 255)"
        for top, below in (("header", "toolbar"), ("toolbar", "zoom"), ("toolbar", "base"), ("toolbar", "loading"), ("base", "opacity"), ("count", "dock")):
            assert boxes[top]["y"] + boxes[top]["height"] <= boxes[below]["y"], (top, below, boxes)
        assert boxes["loading"]["x"] > boxes["zoom"]["x"] + boxes["zoom"]["width"]
        assert boxes["loading"]["x"] + boxes["loading"]["width"] < boxes["base"]["x"]
        assert boxes["opacity"]["y"] + boxes["opacity"]["height"] < boxes["dock"]["y"]
        assert page.locator('.planning-layer-dock button').first.evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(17, 117, 91)"
        assert page.locator('.planning-layer-dock button').first.evaluate("el => getComputedStyle(el).color") == "rgb(255, 255, 255)"
        page.emulate_media(reduced_motion='reduce')
        page.locator('.planning-parcel-search summary').click()
        sheet=page.locator('.planning-parcel-search form').bounding_box()
        assert sheet['x'] == 0 and sheet['width'] == width
        assert abs(sheet['y'] + sheet['height'] - height) <= 1
        browser.close()


def test_mobile_leaflet_canvas_keeps_full_remaining_viewport_height():
    playwright = pytest.importorskip("playwright.sync_api")
    css = Path("static/css/main/listing_map.css").read_text(encoding="utf-8")
    html = f"""
    <style>{css}</style>
    <style>
      .leaflet-container {{ position: relative; overflow: hidden; }}
    </style>
    <body class="listing-map-open">
      <section class="listing-map-workspace">
        <header class="listing-map-workspace-head"><h2>Maps</h2></header>
        <div class="listing-map-status">Đang tải</div>
        <div class="listing-map-workspace-body">
          <div class="listing-map-canvas leaflet-container" style="position: relative;"></div>
          <aside class="listing-map-panel"></aside>
        </div>
        <div class="listing-map-mobile-sheet"></div>
      </section>
    </body>
    """

    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path=_chrome_executable(),
            headless=True,
        )
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.set_content(html)
        metrics = page.locator(".listing-map-canvas").evaluate(
            """element => {
              const rect = element.getBoundingClientRect();
              return {
                position: getComputedStyle(element).position,
                height: rect.height,
              };
            }"""
        )
        browser.close()

    assert metrics["position"] == "absolute"
    assert metrics["height"] > 700


def test_marker_preview_fits_mobile_map_and_yields_sheet_space():
    playwright = pytest.importorskip("playwright.sync_api")
    css = Path("static/css/main/listing_map.css").read_text(encoding="utf-8")
    html = f"""
    <style>{css}</style>
    <style>.leaflet-container {{ position: relative; overflow: hidden; }}</style>
    <body class="listing-map-open">
      <section class="listing-map-workspace has-preview">
        <header class="listing-map-workspace-head"><h2>Maps</h2></header>
        <div class="listing-map-status">Đã tải</div>
        <div class="listing-map-workspace-body">
          <div class="listing-map-canvas leaflet-container">
            <div class="listing-map-preview-popup">
              <div class="leaflet-popup-content-wrapper">
                <div class="leaflet-popup-content">
                  <section class="listing-map-preview">
                    <div class="listing-map-preview-header">
                      <button class="listing-map-preview-title">Lô đất Phú Lợi</button>
                      <button class="listing-map-preview-close">×</button>
                    </div>
                    <div class="listing-map-preview-prices">
                      <div class="listing-map-preview-price listing-map-preview-price-price">
                        <span>Giá rao</span><strong>1,8 tỷ</strong>
                      </div>
                      <div class="listing-map-preview-price listing-map-preview-price-valuation">
                        <span>Định giá</span><strong>2,25 tỷ</strong>
                      </div>
                      <div class="listing-map-preview-price listing-map-preview-price-safety">
                        <span>Biên an toàn</span><strong>20%</strong>
                      </div>
                    </div>
                    <div class="listing-map-preview-chips">
                      <span class="listing-map-preview-chip listing-map-preview-chip-ward">Phú Lợi</span>
                      <span class="listing-map-preview-chip listing-map-preview-chip-area">5×20 (100 m²)</span>
                      <span class="listing-map-preview-chip listing-map-preview-chip-road">Đường Nguyễn Đức Thuận kéo dài</span>
                      <span class="listing-map-preview-chip listing-map-preview-chip-type">Đất nền</span>
                      <span class="listing-map-preview-chip listing-map-preview-chip-tho-cu">TC 80 m²</span>
                    </div>
                  </section>
                </div>
              </div>
            </div>
          </div>
          <aside class="listing-map-panel"></aside>
        </div>
        <div class="listing-map-mobile-sheet"></div>
      </section>
    </body>
    """

    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch(
            executable_path=_chrome_executable(), headless=True,
        )
        page = browser.new_page(viewport={"width": 375, "height": 667})
        page.set_content(html)
        preview = page.locator(".listing-map-preview")
        box = preview.bounding_box()
        sheet_display = page.locator(".listing-map-mobile-sheet").evaluate(
            "element => getComputedStyle(element).display"
        )
        layout = page.locator(".listing-map-preview").evaluate(
            """element => {
              const rect = node => node.getBoundingClientRect();
              const title = rect(element.querySelector('.listing-map-preview-title'));
              const prices = rect(element.querySelector('.listing-map-preview-prices'));
              const close = rect(element.querySelector('.listing-map-preview-close'));
              const cards = [...element.querySelectorAll('.listing-map-preview-price')].map(rect);
              const chips = [...element.querySelectorAll('.listing-map-preview-chip')].map(rect);
              return {
                titleBottom: title.bottom,
                pricesTop: prices.top,
                pricesBottom: prices.bottom,
                cardTops: cards.map(card => Math.round(card.top)),
                chipsTop: chips[0].top,
                chipRows: [...new Set(chips.map(chip => Math.round(chip.top)))].length,
                chipsFit: chips.every(chip => chip.right <= rect(element).right + 1),
                noHorizontalOverflow: element.scrollWidth <= element.clientWidth,
                closeWidth: close.width,
                closeHeight: close.height,
              };
            }"""
        )
        browser.close()

    assert box is not None
    assert box["width"] < 375
    assert box["height"] < 487
    assert sheet_display == "none"
    assert layout["pricesTop"] >= layout["titleBottom"]
    assert len(set(layout["cardTops"])) == 1
    assert layout["chipsTop"] >= layout["pricesBottom"]
    assert layout["chipRows"] > 1
    assert layout["chipsFit"]
    assert layout["noHorizontalOverflow"]
    assert layout["closeWidth"] >= 32
    assert layout["closeHeight"] >= 32
