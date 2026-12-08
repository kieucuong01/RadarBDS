from __future__ import annotations

import json
import subprocess
from pathlib import Path


MAP_SCRIPT = Path("static/js/main/listing_map.js")


def _run_node(expression: str):
    result = subprocess.run(
        [
            "node",
            "-e",
            (
                f"const mapApi = require({json.dumps(str(MAP_SCRIPT.resolve()))});"
                f"process.stdout.write(JSON.stringify({expression}));"
            ),
        ],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_mode_base_layer_and_precision_contracts():
    assert _run_node("mapApi.normalizeMode('signals')") == "signals"
    assert _run_node("mapApi.normalizeMode('all')") == "all"
    assert _run_node("mapApi.normalizeMode('market')") is None
    assert _run_node("mapApi.normalizeBaseLayer('satellite')") == "satellite"
    assert _run_node("mapApi.normalizeBaseLayer('broken')") == "street"
    assert _run_node("mapApi.precisionCopy('road').badge") == "Theo tên đường"
    assert (
        _run_node("mapApi.precisionCopy('ward').badge")
        == "Theo trung tâm phường"
    )
    assert (
        _run_node("mapApi.precisionCopy('landmark').badge")
        == "Theo khu vực"
    )
    assert (
        _run_node("mapApi.precisionCopy('nearby').badge")
        == "Theo tên đường"
    )
    assert _run_node("mapApi.normalizeAccuracyRadius(150)") == 150
    assert _run_node("mapApi.normalizeAccuracyRadius(-1)") == 0
    assert _run_node("mapApi.normalizeAccuracyRadius(100000)") == 20000


def test_viewport_queries_drop_only_geographic_filters_and_keep_map_mode():
    snapshot = "{mode:'all',query:'city=BẾN+CÁT&ward=Mỹ+Phước&city[]=Thuận+An&ward[]=An+Phú&ward_mode=none&price_max=1&q=DX43&date_range=1w'}"
    result = _run_node(f"mapApi.viewportSnapshot({snapshot},[106.60001,11.01001,106.63999,11.04999])")
    assert result['mode'] == 'all'
    from urllib.parse import parse_qs
    assert parse_qs(result['query']) == {'price_max':['1'],'q':['DX43'],'date_range':['1w'],
                                        'bbox':['106.6,11.01,106.64,11.05'],'scope':['viewport']}
    assert _run_node(f"mapApi.viewportSnapshot({snapshot},[1,2,0,3])") is None
    assert _run_node(f"mapApi.initialBoundsUrl({snapshot})").startswith('/api/map-initial-bounds?city=')
    assert 'price' not in _run_node(f"mapApi.initialBoundsUrl({snapshot})")


def test_viewport_exploration_keeps_non_geographic_filters():
    from urllib.parse import parse_qs
    snapshot = "{mode:'signals',query:'city=THỦ+DẦU+MỘT&ward=Tân+An&price_max=1.5&area_min=80&q=DX43&date_range=1m&only_drops=1&complete=1&prop_type=dat_nen&prop_type=nha_dat'}"
    result = _run_node(f"mapApi.viewportSnapshot({snapshot},[106.6,11.01,106.64,11.05],true)")
    assert result['mode'] == 'signals'
    query = parse_qs(result['query'])
    assert query == {'city':['THỦ DẦU MỘT'],'ward':['Tân An'],'price_max':['1.5'],'area_min':['80'],'q':['DX43'],
                     'date_range':['1m'],'only_drops':['1'],'complete':['1'],
                     'prop_type':['dat_nen','nha_dat'],
                     'bbox':['106.6,11.01,106.64,11.05'],'scope':['filtered']}
    explored = _run_node(f"mapApi.viewportSnapshot({snapshot},[106.6,11.01,106.64,11.05],false)")
    expected = {key:value for key,value in query.items() if key not in ('city','ward')}
    expected['scope'] = ['viewport']
    assert parse_qs(explored['query']) == expected


def test_summary_and_item_urls_preserve_frozen_filter_snapshot():
    snapshot = "{mode:'all',query:'city=TH%E1%BB%A6+D%E1%BA%A6U+M%E1%BB%98T&ward=Ph%C3%BA+L%E1%BB%A3i&complete=1'}"
    summary = _run_node(f"mapApi.buildSummaryUrl({snapshot})")
    items = _run_node(
        f"mapApi.buildItemsUrl({snapshot},"
        "'ward:thu-dau-mot:phu-loi',2,500)"
    )

    assert summary.startswith("/api/map-listings?")
    assert "mode=all" in summary
    assert "complete=1" in summary
    assert "ward=Ph%C3%BA+L%E1%BB%A3i" in summary
    assert items.startswith("/api/map-listing-items?")
    assert "location_key=ward%3Athu-dau-mot%3Aphu-loi" in items
    assert "page=2" in items
    assert "limit=50" in items
    assert _run_node(
        f"mapApi.buildItemsUrl({snapshot},"
        "'landmark:thu-dau-mot:phu-tan:tdc-phu-chanh-b',1,20)"
    ).startswith("/api/map-listing-items?")
    assert _run_node(
        f"mapApi.buildItemsUrl({snapshot},"
        "'nearby:thu-dau-mot:phu-tan:dx-96:near',1,20)"
    ) is None
    assert _run_node(
        f"mapApi.buildItemsUrl({snapshot},'bad key',1,20)"
    ) is None


def test_recent_feed_urls_keep_map_filters_and_force_newest_order():
    snapshot = (
        "{mode:'signals',query:'date_range=3m&ward=Ph%C3%BA+L%E1%BB%A3i'}"
    )
    signal_url = _run_node(f"mapApi.buildRecentUrl({snapshot},1,20)")

    assert signal_url.startswith("/api/signals?")
    assert "date_range=3m" in signal_url
    assert "ward=Ph%C3%BA+L%E1%BB%A3i" in signal_url
    assert "sort=newest" in signal_url
    assert "page=1" in signal_url
    assert "limit=20" in signal_url
    assert "include_total=0" in signal_url

    listing_url = _run_node(
        "mapApi.buildRecentUrl({mode:'all',query:'city=thu-dau-mot'},2,500)"
    )
    assert listing_url.startswith("/api/listings?")
    assert "city=thu-dau-mot" in listing_url
    assert "sort_by=date" in listing_url
    assert "sort_dir=desc" in listing_url
    assert "page=2" in listing_url
    assert "limit=50" in listing_url


def test_map_panel_tabs_default_to_newest_and_switch_for_location_results():
    assert _run_node("mapApi.panelTabModel('recent')") == {
        "active": "recent",
        "title": "Deal mới nhất",
        "recentPressed": "true",
        "locationsPressed": "false",
    }
    for view in ("directory", "items-loading", "items", "items-error"):
        assert _run_node(
            f"mapApi.panelTabModel({json.dumps(view)})"
        ) == {
            "active": "locations",
            "title": "Theo vị trí",
            "recentPressed": "false",
            "locationsPressed": "true",
        }


def test_map_filter_summary_uses_date_and_selected_area_count():
    assert _run_node(
        "mapApi.filterSummaryText({mode:'signals',"
        "query:'date_range=3m&ward=Phu+Loi&ward=An+Phu&ward=Binh+Chuan'})"
    ) == "3 tháng · 3 khu vực"
    assert _run_node(
        "mapApi.filterSummaryText({mode:'signals',query:'date_range=1w'})"
    ) == "1 tuần · Toàn khu vực"


def test_recent_item_model_normalizes_signal_and_listing_card_shapes():
    signal = _run_node(
        "mapApi.recentItemModel({id:42,title:'Lô góc',primary_img:'signal.jpg',"
        "price_ty:2.15,area_m2:90,mos_pct_display:24.5,ward:'Phú Lợi',"
        "street_label:'Đường Huỳnh Văn Lũy',days_ago:0,"
        "card_date_reason:'posted',prop_type:'dat_nen',"
        "prop_type_label:'Đất nền',source:'facebook'})"
    )
    assert signal == {
        "id": 42,
        "title": "Lô góc",
        "thumbnail": "signal.jpg",
        "price_ty": 2.15,
        "area_m2": 90,
        "mos_pct": 24.5,
        "ward": "Phú Lợi",
        "road_name": "Đường Huỳnh Văn Lũy",
        "days_ago": 0,
        "card_date_reason": "posted",
        "prop_type": "dat_nen",
        "prop_type_label": "Đất nền",
        "source": "facebook",
    }

    listing = _run_node(
        "mapApi.recentItemModel({id:7,title:'Nhà phố',imgs:['listing.webp'],"
        "price_ty:4.3,area_m2:68,mos_pct:18,ward:'An Phú',"
        "road_name:'ĐT743',days_ago:1,property_type:'nha_dat'})"
    )
    assert listing["thumbnail"] == "listing.webp"
    assert listing["prop_type"] == "nha_dat"
    assert listing["road_name"] == "ĐT743"


def test_share_url_preserves_tab_and_repeated_filters_without_private_state():
    url = _run_node(
        "mapApi.buildMapShareUrl({mode:'all',query:"
        "'city=D%C4%A8+AN&ward=T%C3%A2n+%C4%90%C3%B4ng+Hi%E1%BB%87p&"
        "ward=B%C3%ACnh+An&prop_type=dat_nen&page=2&limit=50&lat=11.1'},"
        "'https://radarbds.vn/?utm_source=test#section')"
    )

    assert url.startswith("https://radarbds.vn/?")
    assert "tab=all" in url
    assert "map=1" in url
    assert url.count("ward=") == 2
    assert "prop_type=dat_nen" in url
    for forbidden in (
        "page=",
        "limit=",
        "lat=",
        "lng=",
        "accuracy=",
        "zoom=",
        "location_key=",
    ):
        assert forbidden not in url
    assert "#" not in url


def test_removing_map_flag_preserves_dashboard_state():
    result = _run_node(
        "mapApi.urlWithoutMapFlag("
        "'https://radarbds.vn/?tab=signals&ward=Ph%C3%BA+T%C3%A2n&map=1'"
        ")"
    )
    assert result == (
        "https://radarbds.vn/?tab=signals&ward=Ph%C3%BA+T%C3%A2n"
    )


def test_shared_map_history_marker_survives_modal_back_then_cleans_up():
    result = _run_node(
        "(function(){"
        "const active=mapApi.sharedMapHistoryState({source:'dashboard'},true);"
        "const closed=mapApi.sharedMapHistoryState(active,false);"
        "return {active:active,closed:closed};"
        "})()"
    )

    assert result == {
        "active": {
            "source": "dashboard",
            "radarListingMap": True,
            "radarListingMapShared": True,
        },
        "closed": {"source": "dashboard"},
    }


def test_map_base_layers_have_complete_attribution():
    layers = _run_node("mapApi.mapBaseLayers()")

    assert set(layers) == {"street", "satellite"}
    assert "openstreetmap.org" in layers["street"]["url"]
    assert "OpenStreetMap" in layers["street"]["attribution"]
    assert "World_Imagery" in layers["satellite"]["url"]
    assert "Esri" in layers["satellite"]["attribution"]
    assert "Maxar" in layers["satellite"]["attribution"]


def test_base_images_remain_visible_at_gis_zooms_without_requesting_missing_native_levels():
    from services.planning_tiles import native_layers

    planning_max = max(layer['manifest']['max_zoom'] for layer in native_layers())
    for name, layer in _run_node("mapApi.mapBaseLayers()").items():
        assert layer['maxZoom'] >= planning_max
        assert layer['maxNativeZoom'] == (18 if name == 'satellite' else 19)


def test_street_tile_failure_switches_provider_once_and_ignores_stale_errors():
    result = _run_node("""(() => {
      const definitions = mapApi.mapBaseLayers();
      const handlers = {}, messages = [], urls = [], credits = [];
      let active = true;
      const map = {hasLayer: () => active, once(name, fn) {this.unload = fn;},
        attributionControl: {removeAttribution(value) {credits.push(['remove',value]);},
          addAttribution(value) {credits.push(['add',value]);}}};
      const street = {options: {attribution: definitions.street.attribution},
        on(name, fn) {handlers[name] = fn;}, off(name) {delete handlers[name];},
        setUrl(url) {urls.push(url);}};
      mapApi.bindStreetTileFallback(map, street, definitions.street, message => messages.push(message));
      const original = {tile:{src:'https://tile.openstreetmap.org/11/1630/960.png'}};
      active = false; handlers.tileerror(original);
      const inactiveSwitches = urls.length;
      active = true; handlers.tileerror(original);
      handlers.tileerror(original);
      const backup = {tile:{src:definitions.street.fallback.url.replace('{z}','11').replace('{y}','960').replace('{x}','1630')}};
      handlers.tileerror(backup); handlers.tileerror(backup);
      const late = handlers.tileerror;
      map.unload(); late(backup);
      return {urls, inactiveSwitches, messages:messages.length, credits,
        finalCredit:street.options.attribution, detached:!handlers.tileerror};
    })()""")
    assert len(result['urls']) == 1
    assert result['inactiveSwitches'] == 0
    assert 'World_Street_Map' in result['urls'][0]
    assert result['messages'] == 2
    assert result['credits'][0][0] == 'remove'
    assert 'Esri' in result['finalCredit']
    assert result['detached'] is True


def test_map_prefers_canvas_for_large_marker_sets():
    assert _run_node("mapApi.mapOptions()") == {
        "zoomControl": True,
        "scrollWheelZoom": True,
        "preferCanvas": True,
    }


def test_active_panel_id_selects_exactly_one_responsive_surface():
    assert _run_node("mapApi.activePanelId(false)") == "listingMapPanel"
    assert _run_node("mapApi.activePanelId(true)") == "listingMapMobileSheet"


def test_directory_window_limits_initial_and_incremental_dom_to_100():
    assert _run_node("mapApi.directoryWindow(1837,0)") == {
        "visible": 100,
        "nextVisible": 200,
        "remaining": 1737,
    }
    assert _run_node("mapApi.directoryWindow(1837,100)") == {
        "visible": 100,
        "nextVisible": 200,
        "remaining": 1737,
    }
    assert _run_node("mapApi.directoryWindow(1837,1800)") == {
        "visible": 1800,
        "nextVisible": 1837,
        "remaining": 37,
    }
    assert _run_node("mapApi.directoryWindow(42,0)") == {
        "visible": 42,
        "nextVisible": 42,
        "remaining": 0,
    }


def test_panel_render_model_targets_one_surface_and_slices_locations():
    result = _run_node(
        "(function(){"
        "const locations=Array.from({length:105},(_,i)=>({id:i}));"
        "const model=mapApi.panelRenderModel(true,locations,0);"
        "return {"
        "active:model.activePanelId,"
        "inactive:model.inactivePanelId,"
        "ids:model.groups.map(group=>group.id),"
        "remaining:model.remaining,"
        "nextVisible:model.nextVisible"
        "};"
        "})()"
    )

    assert result == {
        "active": "listingMapMobileSheet",
        "inactive": "listingMapPanel",
        "ids": list(range(100)),
        "remaining": 5,
        "nextVisible": 105,
    }


def test_panel_render_model_omits_exact_locations_from_directory():
    result = _run_node(
        "(function(){"
        "const locations=["
        "{id:'e1',precision:'exact'},"
        "{id:'r1',precision:'road'},"
        "{id:'l1',precision:'landmark'},"
        "{id:'w1',precision:'ward'}"
        "];"
        "const model=mapApi.panelRenderModel(false,locations,0);"
        "return {"
        "ids:model.groups.map(group=>group.id),"
        "remaining:model.remaining,"
        "visible:model.visible"
        "};"
        "})()"
    )

    assert result == {
        "ids": ["r1", "l1", "w1"],
        "remaining": 0,
        "visible": 3,
    }


def test_marker_label_model_uses_compact_price_rows_for_exact_and_single_road():
    for precision, priority in (("exact", 0), ("road", 1)):
        result = _run_node(
            "mapApi.markerLabelModel({"
            f"precision:'{precision}',listing_count:1,"
            "price_ty:1.8,area_m2:100,price_per_m2:18"
            "},13)"
        )

        assert result["visible"] is True
        assert result["kind"] == "price"
        assert result["priority"] == priority
        assert result["line1"] == "1,8 tỷ · 100m²"
        assert result["line2"] == "18tr/m²"

    assert _run_node(
        "mapApi.markerLabelModel({"
        "precision:'exact',listing_count:1,price_ty:1.8,"
        "area_m2:100,price_per_m2:18"
        "},12).visible"
    ) is False


def test_marker_label_model_uses_count_badges_for_grouped_locations():
    cases = (
        ("road", 3, 2),
        ("landmark", 1, 3),
        ("ward", 8, 4),
    )
    for precision, count, priority in cases:
        result = _run_node(
            "mapApi.markerLabelModel({"
            f"precision:'{precision}',listing_count:{count}"
            "},9)"
        )
        assert result["visible"] is True
        assert result["kind"] == "count"
        assert result["priority"] == priority
        assert result["line1"] == f"{count} tin"
        assert result["line2"] == ""


def test_marker_label_model_does_not_replace_invalid_single_price_with_count():
    for precision in ("exact", "road"):
        assert _run_node(
            "mapApi.markerLabelModel({"
            f"precision:'{precision}',listing_count:1,"
            "price_ty:null,area_m2:100,price_per_m2:null"
            "},16).visible"
        ) is False


def test_marker_label_rect_uses_each_model_dimensions():
    result = _run_node(
        "(function(){"
        "const price=mapApi.markerLabelModel({"
        "precision:'exact',listing_count:1,price_ty:1.8,"
        "area_m2:100,price_per_m2:18},13);"
        "const count=mapApi.markerLabelModel({"
        "precision:'ward',listing_count:8},9);"
        "return {price:mapApi.markerLabelRect({x:100,y:100},price),"
        "count:mapApi.markerLabelRect({x:100,y:100},count)};"
        "})()"
    )
    assert result["price"]["right"] - result["price"]["left"] == 92
    assert result["price"]["bottom"] - result["price"]["top"] == 30
    assert result["count"]["right"] - result["count"]["left"] == 44
    assert result["count"]["bottom"] - result["count"]["top"] == 18


def test_closer_initial_zoom_opens_at_fourteen_with_cap():
    assert _run_node("mapApi.closerInitialZoom(8)") == 14
    assert _run_node("mapApi.closerInitialZoom(12)") == 14
    assert _run_node("mapApi.closerInitialZoom(13)") == 14
    assert _run_node("mapApi.closerInitialZoom(14)") == 15
    assert _run_node("mapApi.closerInitialZoom(15)") == 16
    assert _run_node("mapApi.closerInitialZoom(16)") == 16
    assert _run_node("mapApi.closerInitialZoom('broken')") == 14


def test_current_location_zoom_never_zooms_out():
    assert _run_node("mapApi.locationTargetZoom(14)") == 16
    assert _run_node("mapApi.locationTargetZoom(16)") == 16
    assert _run_node("mapApi.locationTargetZoom(18)") == 18
    assert _run_node("mapApi.locationTargetZoom('broken')") == 16


def test_geolocation_errors_use_concise_vietnamese_copy():
    assert _run_node(
        "mapApi.geolocationErrorMessage({code:1})"
    ) == "Vị trí đang bị chặn. Hãy cho phép Vị trí trong cài đặt trang web của trình duyệt rồi thử lại."
    assert _run_node(
        "mapApi.geolocationErrorMessage({code:2})"
    ) == "Không xác định được vị trí."
    assert _run_node(
        "mapApi.geolocationErrorMessage({code:3})"
    ) == "Định vị quá thời gian, hãy thử lại."
    assert _run_node(
        "mapApi.geolocationErrorMessage({code:99})"
    ) == "Không thể định vị lúc này."


def test_stale_or_closed_location_callbacks_are_rejected():
    assert _run_node(
        "mapApi.isCurrentLocationCallback(4,4,true,true)"
    ) is True
    assert _run_node(
        "mapApi.isCurrentLocationCallback(3,4,true,true)"
    ) is False
    assert _run_node(
        "mapApi.isCurrentLocationCallback(4,4,false,true)"
    ) is False
    assert _run_node(
        "mapApi.isCurrentLocationCallback(4,4,true,false)"
    ) is False


def test_marker_label_class_identifies_singleton_road_price():
    result = _run_node(
        "(function(){const group={precision:'road',listing_count:1,"
        "price_ty:1.8,area_m2:100,price_per_m2:18};"
        "const model=mapApi.markerLabelModel(group,14);"
        "return mapApi.markerLabelClassName(group,model);})()"
    )
    assert result == (
        "listing-map-marker-label listing-map-marker-label-price "
        "listing-map-marker-label-precision-road"
    )


def test_map_markers_use_compact_visual_radius_and_border():
    assert _run_node("mapApi.markerStyle('exact')") == {
        "radius": 6,
        "color": "#047857",
        "weight": 2,
        "fillColor": "#10b981",
        "fillOpacity": 0.86,
    }
    assert _run_node("mapApi.markerStyle('road').radius") == 6
    assert _run_node("mapApi.markerStyle('landmark')") == {
        "radius": 7,
        "color": "#be123c",
        "weight": 2,
        "fillColor": "#fb7185",
        "fillOpacity": 0.84,
    }
    assert _run_node("mapApi.markerStyle('ward').radius") == 8
    assert _run_node("mapApi.markerStyle('ward').weight") == 2


def test_map_marker_radius_grows_progressively_at_close_zoom():
    expected = {
        "exact": [6, 6, 7, 7, 8, 8],
        "road": [6, 6, 7, 7, 8, 8],
        "landmark": [7, 7, 8, 8, 9, 9],
        "ward": [8, 8, 9, 9, 10, 10],
    }

    for precision, radii in expected.items():
        assert _run_node(
            "[14,15,16,17,18,19].map(zoom=>"
            f"mapApi.markerRadius('{precision}',zoom))"
        ) == radii

    assert _run_node("mapApi.markerStyle('exact',18).radius") == 8
    assert _run_node("mapApi.markerStyle('landmark',16).radius") == 8


def test_exact_marker_label_collision_uses_screen_rect_gap():
    assert _run_node(
        "mapApi.labelRectCollides("
        "{left:10,top:10,right:80,bottom:40},"
        "[{left:75,top:12,right:120,bottom:44}],"
        "6)"
    ) is True
    assert _run_node(
        "mapApi.labelRectCollides("
        "{left:10,top:10,right:80,bottom:40},"
        "[{left:90,top:12,right:130,bottom:44}],"
        "6)"
    ) is False


def test_batch_ranges_split_dom_work_without_gaps_or_overlap():
    assert _run_node("mapApi.batchRanges(0,25)") == []
    assert _run_node("mapApi.batchRanges(100,25)") == [
        [0, 25],
        [25, 50],
        [50, 75],
        [75, 100],
    ]
    assert _run_node("mapApi.batchRanges(105,25)") == [
        [0, 25],
        [25, 50],
        [50, 75],
        [75, 100],
        [100, 105],
    ]


def test_next_marker_batch_advances_by_200_and_finishes_exactly():
    assert _run_node("mapApi.nextBatch(450,0,200)") == {
        "start": 0,
        "end": 200,
        "done": False,
    }
    assert _run_node("mapApi.nextBatch(450,200,200)") == {
        "start": 200,
        "end": 400,
        "done": False,
    }
    assert _run_node("mapApi.nextBatch(450,400,200)") == {
        "start": 400,
        "end": 450,
        "done": True,
    }


def test_marker_render_generation_rejects_closed_or_stale_work():
    assert _run_node("mapApi.canContinueMarkerRender(true,4,4,true)") is True
    assert _run_node("mapApi.canContinueMarkerRender(false,4,4,true)") is False
    assert _run_node("mapApi.canContinueMarkerRender(true,3,4,true)") is False
    assert _run_node("mapApi.canContinueMarkerRender(true,4,4,false)") is False


def test_mobile_sheet_model_exposes_explicit_accessible_states():
    assert _run_node("mapApi.mobileSheetModel(false,'directory')") == {
        "expanded": False,
        "state": "collapsed",
        "ariaExpanded": "false",
        "label": "Xem danh sách vị trí",
    }
    assert _run_node("mapApi.mobileSheetModel(false,'items')") == {
        "expanded": False,
        "state": "collapsed",
        "ariaExpanded": "false",
        "label": "Mở rộng",
    }
    assert _run_node("mapApi.mobileSheetModel(true,'items')") == {
        "expanded": True,
        "state": "expanded",
        "ariaExpanded": "true",
        "label": "Thu gọn",
    }


def test_selected_group_views_require_an_expanded_mobile_sheet():
    assert _run_node("mapApi.sheetExpandedForView('directory',false)") is False
    assert _run_node("mapApi.sheetExpandedForView('directory',true)") is True
    for view in ("items-loading", "items", "items-error", "admin-edit"):
        assert _run_node(
            f"mapApi.sheetExpandedForView({json.dumps(view)},false)"
        ) is True


def test_selected_mobile_sheet_actions_remain_available_on_errors():
    for view in ("items-loading", "items"):
        assert _run_node(
            f"mapApi.selectedSheetActionModel({json.dumps(view)})"
        ) == {
            "backLabel": "← Tất cả vị trí",
            "retryLabel": None,
        }
    assert _run_node(
        "mapApi.selectedSheetActionModel('items-error')"
    ) == {"backLabel": "← Tất cả vị trí", "retryLabel": "Thử lại"}


def test_tracking_context_is_strictly_allowlisted():
    result = _run_node(
        "mapApi.safeTrackingContext({"
        "mode:'signals',precision:'road',listing_count:3,"
        "mapped_count:8,unmapped_count:2,group_count:4,"
        "layer_ids:['street','planning-land-use','BAD VALUE'],"
        "base_layer_id:'satellite',close_reason:'button',"
        "lat:10.99,lng:106.67,listing_id:42,keyword:'secret'"
        "})"
    )

    assert result == {
        "mode": "signals",
        "precision": "road",
        "listing_count": 3,
        "mapped_count": 8,
        "unmapped_count": 2,
        "group_count": 4,
        "layer_ids": ["street", "planning-land-use"],
        "base_layer_id": "satellite",
        "close_reason": "button",
    }


def test_listing_map_item_click_opens_existing_modal_without_navigation():
    result = _run_node(
        "(function(){"
        "let assigned=null;"
        "let modalDataset=null;"
        "const fakeRoot={"
        "document:{createElement:function(){return {dataset:{}};}},"
        "location:{assign:function(url){assigned=url;}},"
        "openListingModal:function(proxy){modalDataset=proxy.dataset;}"
        "};"
        "return {"
        "valid:mapApi.openListingFromMap(fakeRoot,{"
        "id:42,title:'Lô góc Mỹ Phước',thumbnail:'thumb.jpg',"
        "price_ty:1.8,area_m2:90,ward:'Mỹ Phước',road_name:'NE8',"
        "prop_type:'land',prop_type_label:'Đất nền',mos_pct:18.5,"
        "source:'facebook',days_ago:0"
        "}),"
        "modalId:modalDataset && modalDataset.id,"
        "modalTitle:modalDataset && modalDataset.title,"
        "modalRoad:modalDataset && modalDataset.road,"
        "assigned:assigned"
        "};"
        "})()"
    )

    assert result == {
        "valid": True,
        "modalId": "42",
        "modalTitle": "Lô góc Mỹ Phước",
        "modalRoad": "NE8",
        "assigned": None,
    }


def test_listing_map_item_click_ignores_missing_ids_without_navigation():
    result = _run_node(
        "(function(){"
        "let assigned=null;"
        "let modalOpened=false;"
        "const fakeRoot={"
        "document:{createElement:function(){return {dataset:{}};}},"
        "location:{assign:function(url){assigned=url;}},"
        "openListingModal:function(){modalOpened=true;}"
        "};"
        "return {"
        "valid:mapApi.openListingFromMap(fakeRoot,{title:'Tin rao'}),"
        "assigned:assigned,"
        "modalOpened:modalOpened"
        "};"
        "})()"
    )

    assert result == {"valid": False, "assigned": None, "modalOpened": False}


def test_listing_map_uses_source_specific_activity_copy():
    assert (
        _run_node("mapApi.cardDateText({days_ago:0,card_date_reason:'price_updated'})")
        == "Cập nhật giá hôm nay"
    )
    assert (
        _run_node("mapApi.cardDateText({days_ago:3,card_date_reason:'first_seen'})")
        == "Theo dõi từ 3 ngày trước"
    )
    assert (
        _run_node("mapApi.cardDateText({days_ago:2,card_date_reason:'posted'})")
        == "2 ngày trước"
    )


def test_listing_map_focus_trap_yields_when_signal_modal_is_open():
    source = MAP_SCRIPT.read_text(encoding="utf-8")

    assert "function isSignalModalOpen()" in source
    assert "if (!state.open || isSignalModalOpen()) return;" in source


def test_listing_map_popstate_keeps_map_open_when_returning_from_signal_modal():
    assert _run_node(
        "mapApi.shouldCloseMapOnPopstate({state:{radarListingMap:true}}, true)"
    ) is False
    assert _run_node(
        "mapApi.shouldCloseMapOnPopstate({state:{signalModal:true}}, true)"
    ) is False
    assert _run_node(
        "mapApi.shouldCloseMapOnPopstate({state:null}, true)"
    ) is True
    assert _run_node(
        "mapApi.shouldCloseMapOnPopstate({state:null}, false)"
    ) is False


def test_client_tracking_allowlist_includes_every_listing_map_event():
    source = MAP_SCRIPT.read_text(encoding="utf-8")
    actions = {
        "listing_map_opened",
        "listing_map_closed",
        "listing_map_base_layer_changed",
        "listing_map_group_selected",
        "listing_map_retry",
    }

    for action in actions:
        assert source.count(f'"{action}"') >= 2


def test_admin_edit_actions_are_scoped_by_tier_precision_and_listing():
    assert _run_node(
        "mapApi.adminEditActionModel('guest',{precision:'road'},null)"
    ) == {
        "canEdit": False,
        "canEditGroup": False,
        "canEditListing": False,
        "listingLabel": "",
    }
    assert _run_node(
        "mapApi.adminEditActionModel('admin',{precision:'road'},null)"
    ) == {
        "canEdit": True,
        "canEditGroup": True,
        "canEditListing": False,
        "listingLabel": "",
    }
    assert _run_node(
        "mapApi.adminEditActionModel('admin',{precision:'road'},"
        "{id:42,manual_override:''})"
    ) == {
        "canEdit": True,
        "canEditGroup": True,
        "canEditListing": True,
        "listingLabel": "Sửa định vị tin này",
    }
    assert _run_node(
        "mapApi.adminEditActionModel('admin',{precision:'exact'},"
        "{id:42,manual_override:'listing'})"
    ) == {
        "canEdit": True,
        "canEditGroup": False,
        "canEditListing": True,
        "listingLabel": "Sửa định vị tin này",
    }


def test_admin_coordinate_parser_matches_backend_contract():
    assert _run_node(
        "mapApi.parseAdminCoordinateInput('11.052345,106.666789')"
    ) == {"lat": 11.052345, "lng": 106.666789}
    assert _run_node(
        "mapApi.parseAdminCoordinateInput("
        "'https://www.google.com/maps/place/X/@11.061234,106.671234,17z')"
    ) == {"lat": 11.061234, "lng": 106.671234}
    assert _run_node(
        "mapApi.parseAdminCoordinateInput("
        "'https://maps.app.goo.gl/short-code')"
    ) is None


def test_admin_override_payload_and_endpoint_are_deterministic():
    payload = _run_node(
        "mapApi.buildAdminOverridePayload({"
        "lat:'11.052345',lng:'106.666789',coordinateInput:'',"
        "verificationSource:'seller_confirmed',"
        "note:' Chủ đất xác nhận. ',evidenceUrl:''})"
    )
    assert payload == {
        "lat": 11.052345,
        "lng": 106.666789,
        "coordinate_input": "",
        "verification_source": "seller_confirmed",
        "note": "Chủ đất xác nhận.",
        "evidence_url": "",
    }
    assert _run_node(
        "mapApi.buildAdminOverridePayload({lat:null,lng:null,"
        "verificationSource:'seller_confirmed',note:'Đã xác minh'})"
    ) is None
    assert _run_node(
        "mapApi.adminOverrideEndpoint({kind:'group',"
        "locationKey:'road:thu-dau-mot:phu-loi:dx-43'})"
    ) == "/admin/api/map-location-overrides/group"
    assert _run_node(
        "mapApi.adminOverrideEndpoint({kind:'listing',listingId:42})"
    ) == "/admin/api/map-location-overrides/listing/42"
    assert _run_node(
        "mapApi.adminOverrideEndpoint({kind:'listing',listingId:0})"
    ) is None


def test_admin_draft_point_rejects_zero_or_out_of_region_coordinates():
    assert _run_node(
        "mapApi.adminDraftPoint({lat:null,lng:null},{lat:0,lng:0})"
    ) == {"lat": 11.02, "lng": 106.63, "hasOriginal": False}
    assert _run_node(
        "mapApi.adminDraftPoint({lat:11.061,lng:106.671},{lat:0,lng:0})"
    ) == {"lat": 11.061, "lng": 106.671, "hasOriginal": True}
    assert _run_node(
        "mapApi.adminDraftPoint({},{lat:11.09,lng:106.72})"
    ) == {"lat": 11.09, "lng": 106.72, "hasOriginal": False}


def test_admin_editor_model_exposes_safe_group_and_listing_copy():
    assert _run_node(
        "mapApi.adminEditorModel({kind:'group',"
        "locationKey:'road:thu-dau-mot:phu-loi:dx-43',"
        "label:'Theo tên đường ĐX 43'}, {active:true})"
    ) == {
        "heading": "Sửa điểm chung",
        "targetLabel": "Theo tên đường ĐX 43",
        "canReset": True,
        "saveLabel": "Lưu điểm chung",
    }
    assert _run_node(
        "mapApi.adminEditorModel({kind:'listing',listingId:42,"
        "label:'Lô đất Phú Lợi'}, null)"
    ) == {
        "heading": "Đặt vị trí chính xác",
        "targetLabel": "Tin #42 · Lô đất Phú Lợi",
        "canReset": False,
        "saveLabel": "Lưu vị trí chính xác",
    }


def test_single_listing_marker_can_open_preview_at_any_precision():
    assert _run_node(
        "mapApi.isSingleListingGroup({precision:'exact',listing_count:1})"
    ) is True
    assert _run_node(
        "mapApi.isSingleListingGroup({precision:'road',listing_count:1})"
    ) is True
    assert _run_node(
        "mapApi.isSingleListingGroup({precision:'landmark',listing_count:1})"
    ) is True
    assert _run_node(
        "mapApi.isSingleListingGroup({precision:'ward',listing_count:1})"
    ) is True
    assert _run_node(
        "mapApi.isSingleListingGroup({precision:'road',listing_count:2})"
    ) is False
    assert _run_node(
        "mapApi.isSingleListingGroup({precision:'exact',listing_count:'1'})"
    ) is True


def test_single_group_item_requires_one_valid_item():
    assert _run_node(
        "mapApi.singleGroupItem({precision:'road',listing_count:1},"
        "{items:[{id:42,title:'NE8'}]}).id"
    ) == 42
    assert _run_node(
        "mapApi.singleGroupItem({precision:'exact',listing_count:1},"
        "{items:[{id:0,title:'Thiếu mã'}]})"
    ) is None
    assert _run_node(
        "mapApi.singleGroupItem({precision:'road',listing_count:1},"
        "{items:[]})"
    ) is None
    assert _run_node(
        "mapApi.singleGroupItem({precision:'road',listing_count:1},"
        "{items:[{id:42},{id:43}]})"
    ) is None
    assert _run_node(
        "mapApi.singleGroupItem({precision:'ward',listing_count:1},"
        "{items:[{id:42}]})"
    )["id"] == 42


def test_group_selection_opens_preview_only_for_confirmed_single_listing_marker():
    direct = _run_node(
        "mapApi.groupSelectionOutcome({precision:'road',listing_count:1},"
        "{items:[{id:42,title:'NE8'}]})"
    )
    assert direct["kind"] == "preview"
    assert direct["item"]["id"] == 42

    assert _run_node(
        "mapApi.groupSelectionOutcome({precision:'exact',listing_count:1},"
        "{items:[]}).kind"
    ) == "items-error"
    assert _run_node(
        "mapApi.groupSelectionOutcome({precision:'road',listing_count:1},"
        "{items:[{id:42},{id:43}]}).kind"
    ) == "items"
    assert _run_node(
        "mapApi.groupSelectionOutcome({precision:'landmark',listing_count:1},"
        "{items:[{id:42}]}).kind"
    ) == "preview"
    assert _run_node(
        "mapApi.groupSelectionOutcome({precision:'ward',listing_count:1},"
        "{items:[{id:42}]}).kind"
    ) == "preview"


def test_admin_group_selection_outcome_preserves_normal_singleton_rules_when_off():
    assert _run_node(
        "mapApi.adminGroupSelectionOutcome("
        "{precision:'exact',listing_count:1},false,{items:[{id:42}]})"
    ) == "preview"
    assert _run_node(
        "mapApi.adminGroupSelectionOutcome("
        "{precision:'road',listing_count:1},false,{items:[{id:42}]})"
    ) == "preview"
    assert _run_node(
        "mapApi.adminGroupSelectionOutcome("
        "{precision:'landmark',listing_count:1},false,{items:[{id:42}]})"
    ) == "preview"
    assert _run_node(
        "mapApi.adminGroupSelectionOutcome("
        "{precision:'ward',listing_count:1},false,{items:[{id:42}]})"
    ) == "preview"


def test_marker_preview_rows_show_core_facts_and_missing_valuation_honestly():
    rows = _run_node(
        "mapApi.previewRows({price_ty:1.8,area_m2:100,frontage_m:5,"
        "depth_m:20,tho_cu_m2:80,ward:'Phú Lợi',road_name:'ĐX 43',"
        "prop_type_label:'Đất nền',fair_ppm2:22.5,mos_pct:20})"
    )
    assert rows == [
        ["Giá rao", "1,8 tỷ"],
        ["Diện tích", "100 m² · 5 × 20 m"],
        ["Thổ cư", "80 m²"],
        ["Vị trí", "Phú Lợi · ĐX 43"],
        ["Loại hình", "Đất nền"],
        ["Định giá", "2,25 tỷ"],
        ["Biên an toàn", "20%"],
    ]
    missing = _run_node("mapApi.previewRows({price_ty:2,area_m2:90})")
    assert missing[-2:] == [
        ["Định giá", "Chưa có"],
        ["Biên an toàn", "Chưa có"],
    ]
    assert _run_node(
        "mapApi.previewRows({tho_cu_m2:'0.0'})[2]"
    ) == ["Thổ cư", "0 m²"]


def test_marker_preview_model_groups_prices_and_compact_detail_chips():
    model = _run_node(
        "mapApi.previewModel({price_ty:1.8,area_m2:100,frontage_m:5,"
        "depth_m:20,tho_cu_m2:80,ward:'Phú Lợi',road_name:'ĐX 43',"
        "prop_type_label:'Đất nền',fair_ppm2:22.5,mos_pct:20})"
    )
    assert model == {
        "price": "1,8 tỷ",
        "valuation": "2,25 tỷ",
        "safety": "20%",
        "chips": [
            {"kind": "ward", "text": "Phú Lợi"},
            {"kind": "area", "text": "5×20 (100 m²)"},
            {"kind": "road", "text": "ĐX 43"},
            {"kind": "type", "text": "Đất nền"},
            {"kind": "tho-cu", "text": "TC 80 m²"},
        ],
    }
    missing = _run_node("mapApi.previewModel({price_ty:2,area_m2:90})")
    assert missing["valuation"] == "Chưa có"
    assert missing["safety"] == "Chưa có"
    assert missing["chips"] == [{"kind": "area", "text": "90 m²"}]


def test_marker_preview_model_preserves_zero_residential_area():
    assert _run_node(
        "mapApi.previewModel({tho_cu_m2:'0.0'}).chips"
    ) == [{"kind": "tho-cu", "text": "TC 0 m²"}]
    assert _run_node(
        "mapApi.previewModel({tho_cu_label:'TC 50 m²'}).chips"
    ) == [{"kind": "tho-cu", "text": "TC 50 m²"}]


def test_admin_group_selection_outcome_routes_singletons_to_editors_when_on():
    assert _run_node(
        "mapApi.adminGroupSelectionOutcome("
        "{precision:'exact',listing_count:1},true,{items:[{id:42}]})"
    ) == "listing-editor"
    for precision in ("road", "landmark", "ward"):
        assert _run_node(
            "mapApi.adminGroupSelectionOutcome("
            f"{{precision:'{precision}',listing_count:1}},true,"
            "{items:[{id:42}]})"
        ) == "listing-editor"


def test_admin_group_selection_outcome_keeps_multi_listing_groups_in_items_view():
    for admin_edit_mode in ("false", "true"):
        for precision in ("exact", "road", "landmark", "ward"):
            assert _run_node(
                "mapApi.adminGroupSelectionOutcome("
                f"{{precision:'{precision}',listing_count:2}},"
                f"{admin_edit_mode},{{items:[{{id:42}},{{id:43}}]}})"
            ) == "items"


def test_admin_edit_mode_model_is_hidden_for_non_admin_and_defaults_off():
    assert _run_node(
        "mapApi.adminEditModeModel('guest',false)"
    ) == {
        "visible": False,
        "enabled": False,
        "ariaPressed": "false",
        "label": "",
    }
    assert _run_node(
        "mapApi.adminEditModeModel('admin')"
    ) == {
        "visible": True,
        "enabled": False,
        "ariaPressed": "false",
        "label": "Sửa định vị",
    }


def test_admin_edit_mode_model_keeps_button_copy_stable_when_pressed():
    assert _run_node(
        "mapApi.adminEditModeModel('admin',true)"
    ) == {
        "visible": True,
        "enabled": True,
        "ariaPressed": "true",
        "label": "Sửa định vị",
    }


def test_admin_edit_target_kind_only_routes_singletons_to_the_expected_editor():
    assert _run_node(
        "mapApi.adminEditTargetKind({precision:'exact',listing_count:1},true)"
    ) == "listing"
    for precision in ("road", "landmark", "ward"):
        assert _run_node(
            "mapApi.adminEditTargetKind("
            f"{{precision:'{precision}',listing_count:1}},true)"
        ) == "listing"
    assert _run_node(
        "mapApi.adminEditTargetKind({precision:'road',listing_count:2},true)"
    ) is None
    assert _run_node(
        "mapApi.adminEditTargetKind({precision:'exact',listing_count:1},false)"
    ) is None
