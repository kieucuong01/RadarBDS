(function (root, factory) {
  var api = factory(root);
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  }
  if (root && root.document) {
    root.RadarListingMap = api;
    api.bind(root.document, root);
  }
})(typeof window !== "undefined" ? window : null, function (root) {
  "use strict";

  var VALID_MODES = ["signals", "all"];
  var VALID_BASE_LAYERS = ["street", "satellite"];
  var VALID_PLANNING_THEMES = ["qhctp_1125", "construction", "partition", "urban_general", "detailed", "land_use_2030", "urban_vision_100", "transport", "administrative", "administrative_legacy"];
  var DIRECTORY_BATCH_SIZE = 100;
  var DIRECTORY_FRAME_CHUNK_SIZE = 25;
  var MARKER_BATCH_SIZE = 200;
  var MOBILE_MEDIA_QUERY = "(max-width: 760px)";
  var PRICE_LABEL_MIN_ZOOM = 13;
  var CLOSE_MARKER_MEDIUM_ZOOM = 16;
  var CLOSE_MARKER_HIGH_ZOOM = 18;
  var PRICE_LABEL_WIDTH = 92;
  var PRICE_LABEL_HEIGHT = 30;
  var PRICE_LABEL_ANCHOR_Y = 40;
  var COUNT_LABEL_WIDTH = 44;
  var COUNT_LABEL_HEIGHT = 18;
  var COUNT_LABEL_ANCHOR_Y = 29;
  var MARKER_LABEL_COLLISION_GAP = 4;
  var INITIAL_MAP_MIN_ZOOM = 14;
  var INITIAL_MAP_MAX_ZOOM = 16;
  var LOCATION_KEY_PATTERN = /^(exact|road|landmark|ward):[a-z0-9:-]+$/;
  var SAFE_ID_PATTERN = /^[a-z0-9][a-z0-9_-]{0,63}$/;
  var ADMIN_VERIFICATION_SOURCES = [
    "seller_confirmed", "site_visit", "google_maps", "document", "other"
  ];
  var SHARE_EXCLUDED_PARAMS = [
    "page", "limit", "include_total", "sort_by", "sort_dir",
    "location_key", "lat", "lng", "accuracy", "zoom", "center",
    "marker", "selected", "locate"
  ];
  var leafletPromise = null;
  var bound = false;
  var summarySequence = 0;
  var itemSequence = 0;
  var mapLoadSequence = 0;
  var state = {
    open: false,
    snapshot: null,
    entrySnapshot: null,
    viewSnapshot: null,
    browseViewport: false,
    initialBounds: null,
    planningTheme: null,
    initialRegion: null,
    initialPlanningArea: null,
    listingsVisible: true,
    initialController: null,
    viewportTimer: null,
    loadedViewportKey: null,
    pendingViewportKey: null,
    workspace: null,
    map: null,
    baseLayerControl: null,
    disposePlanningOverlay: null,
    markerLayer: null,
    markerRenderer: null,
    disposeMapResize: null,
    markerLabelLayer: null,
    markerLabelGroups: [],
    markerLabelsByGroup: new Map(),
    markerLabelZoom: null,
    markerLabelFrameId: null,
    baseLayers: {},
    activeBaseLayer: "street",
    summaryController: null,
    itemController: null,
    previousFocus: null,
    previousTab: "signals",
    scrollElement: null,
    scrollTop: 0,
    historyPushed: false,
    initialSharedOpen: false,
    summary: null,
    recentPayload: null,
    selectedGroup: null,
    panelView: { kind: "directory", group: null, payload: null },
    directoryVisibleCount: DIRECTORY_BATCH_SIZE,
    directoryGeneration: 0,
    directoryFrameId: null,
    mediaQuery: null,
    mediaQueryHandler: null,
    markerGeneration: 0,
    markerFrameId: null,
    markerRenderCount: 0,
    sheetExpanded: false,
    focusMode: false,
    preview: null,
    previewFocus: null,
    mapActionControl: null,
    locationButton: null,
    shareButton: null,
    userLocationMarker: null,
    userAccuracyCircle: null,
    locationRequestId: 0,
    mapFeedbackTimer: null,
    mapFeedbackElement: null,
    adminEditMode: false,
    adminEdit: null,
    adminReturnView: null,
    adminOldMarker: null,
    adminDraftMarker: null,
    adminMapClickHandler: null,
    adminEditToken: 0,
    dashboardSyncNeeded: false
  };

  function normalizeMode(value) {
    var mode = String(value || "").toLowerCase();
    return VALID_MODES.indexOf(mode) >= 0 ? mode : null;
  }

  function defaultBaseLayer() {
    return "satellite";
  }

  function sharedMapView(href) {
    var params;
    try { params = new URLSearchParams(new URL(href).hash.slice(1)); } catch (_) { return null; }
    var raw = (params.get('map') || '').split(',');
    var values = raw.map(Number);
    if (raw.length !== 3 || raw.some(function(v){return !v.trim();}) || !values.every(Number.isFinite)
        || Math.abs(values[0]) > 85 || Math.abs(values[1]) > 180 || values[2] < 0 || values[2] > 23) return null;
    return {center:values.slice(0,2),zoom:values[2],base:normalizeBaseLayer(params.get('base') || defaultBaseLayer()),
      province:params.get('province'),district:params.get('district'),theme:params.get('planning'),
      listings:params.get('listings') !== '0'};
  }

  function syncMapUrl() {
    if (!state.open || !state.map || !root.history.replaceState) return;
    var url = new URL(buildMapShareUrl(state.snapshot, root.location.href));
    var center = state.map.getCenter(), area = state.initialPlanningArea || {};
    url.hash = new URLSearchParams({map:[center.lat.toFixed(6),center.lng.toFixed(6),state.map.getZoom()].join(','),
      base:state.activeBaseLayer,province:area.province || '',district:area.district || '',
      planning:state.planningTheme || 'none',listings:state.listingsVisible ? '1' : '0'}).toString();
    if (url.toString() !== root.location.href) {
      root.history.replaceState(sharedMapHistoryState(root.history.state,true),'',url.toString());
    }
  }

  function normalizeBaseLayer(value) {
    var layer = String(value || "").toLowerCase();
    return VALID_BASE_LAYERS.indexOf(layer) >= 0 ? layer : "street";
  }

  function cardDateText(item) {
    var rawDays = item && item.days_ago;
    var days = Number(rawDays);
    var relative = rawDays === null || rawDays === undefined || rawDays === ""
      || !Number.isFinite(days) || days < 0
      ? "Chưa rõ ngày"
      : (days <= 0 ? "hôm nay" : days + " ngày trước");
    var reason = String((item && item.card_date_reason) || "posted");
    if (reason === "price_updated") return "Cập nhật giá " + relative;
    if (reason === "first_seen") return "Theo dõi từ " + relative;
    return relative.charAt(0).toUpperCase() + relative.slice(1);
  }

  function mapBaseLayers() {
    // GIS can zoom past the source limit; enlarge available base imagery underneath it.
    return {
      street: {
        url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        maxNativeZoom: 19,
        maxZoom: 23,
        attribution: (
          '&copy; <a href="https://www.openstreetmap.org/copyright">'
          + "OpenStreetMap</a> contributors"
        ),
        fallback: {
          url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
          attribution: "Tiles &copy; Esri, HERE, Garmin, USGS, Intermap, INCREMENT P, NRCan, Esri Japan, METI, Esri China (Hong Kong), Esri Korea, Esri (Thailand), NGCC, &copy; OpenStreetMap contributors, and the GIS User Community"
        }
      },
      satellite: {
        url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        // shortcut: use z18 globally (Đồng Xoài z19 is a placeholder); add verified regional caps if higher detail is needed.
        maxNativeZoom: 18,
        maxZoom: 23,
        attribution: (
          "Tiles &copy; Esri &mdash; Source: Esri, Maxar, "
          + "Earthstar Geographics, and the GIS User Community"
        )
      }
    };
  }

  function mapOptions() {
    return {
      zoomControl: true,
      scrollWheelZoom: true,
      preferCanvas: true
    };
  }

  function bindSatelliteLabels(L, map, satellite) {
    // Keep labels above planning images, below parcels and clickable listing markers.
    var pane = map.createPane('satelliteLabels');
    pane.style.zIndex = '405';
    pane.style.pointerEvents = 'none';
    if (root && root.RadarSatelliteLabels) {
      var notify = function(message){setStatus(message,false);};
      return root.RadarSatelliteLabels.mount(L, map, satellite, notify);
    }
  }

  function bindStreetTileFallback(map, street, definition, notify) {
    var switched = false;
    var backupFailed = false;
    var disposed = false;
    var fallback = definition.fallback;
    function onError(event) {
      if (disposed || !map.hasLayer(street)) return;
      var url = event.tile && (event.tile.currentSrc || event.tile.src || "");
      var expected = switched ? fallback.url : definition.url;
      if (!url || url.indexOf(expected.split("{")[0]) !== 0) return;
      if (switched) {
        if (!backupFailed) {
          backupFailed = true;
          notify("Bản đồ đường phố chưa tải được. Bạn có thể chọn Ảnh vệ tinh.");
        }
        return;
      }
      switched = true;
      if (map.attributionControl) {
        map.attributionControl.removeAttribution(street.options.attribution);
        map.attributionControl.addAttribution(fallback.attribution);
      }
      street.options.attribution = fallback.attribution;
      street.setUrl(fallback.url);
      notify("Bản đồ đường phố đang dùng nguồn dự phòng Esri.");
    }
    street.on("tileerror", onError);
    map.once("unload", function () {
      disposed = true;
      street.off("tileerror", onError);
    });
  }

  function precisionCopy(value) {
    var copies = {
      exact: {
        badge: "Vị trí chính xác",
        detail: "Có tọa độ cụ thể. Hãy đối chiếu với hồ sơ thửa đất."
      },
      road: {
        badge: "Theo tên đường",
        detail: "Các tin cùng tuyến đường được gom tại một điểm đại diện."
      },
      landmark: {
        badge: "Theo khu vực",
        detail: "Tin được đặt tại khu TĐC, KDC hoặc dự án đã xác minh."
      },
      ward: {
        badge: "Theo trung tâm phường",
        detail: "Tin chưa đủ tên đường nên dùng điểm đại diện cấp phường."
      }
    };
    var normalized = value === "nearby" ? "road" : value;
    return copies[normalized] || {
      badge: "Chưa xác định",
      detail: "Chưa đủ dữ liệu để xác định độ chính xác."
    };
  }

  function normalizedSnapshot(snapshot) {
    var mode = normalizeMode(snapshot && snapshot.mode);
    if (!mode) return null;
    return {
      mode: mode,
      query: String((snapshot && snapshot.query) || "")
    };
  }

  function adminEditActionModel(tier, group, item) {
    var canEdit = String(tier || "").toLowerCase() === "admin";
    var precision = String((group && group.precision) || "");
    var listingId = validListingId(item);
    var canEditGroup = canEdit
      && ["road", "landmark", "ward"].indexOf(precision) >= 0;
    var canEditListing = canEdit && Boolean(listingId);
    return {
      canEdit: canEdit,
      canEditGroup: canEditGroup,
      canEditListing: canEditListing,
      listingLabel: canEditListing ? "Sửa định vị tin này" : ""
    };
  }

  function adminEditModeModel(tier, enabled) {
    var visible = String(tier || "").toLowerCase() === "admin";
    var pressed = visible && Boolean(enabled);
    return {
      visible: visible,
      enabled: pressed,
      ariaPressed: pressed ? "true" : "false",
      label: visible ? "Sửa định vị" : ""
    };
  }

  function adminEditTargetKind(group, enabled) {
    if (!enabled || !group || safeCount(group.listing_count) !== 1) {
      return null;
    }
    return "listing";
  }

  function parseAdminCoordinateInput(value) {
    var text = String(value || "").trim();
    var pair = text.match(
      /^\s*(-?\d{1,2}(?:\.\d+)?)\s*[,;]\s*(-?\d{1,3}(?:\.\d+)?)\s*$/
    );
    if (pair) return { lat: Number(pair[1]), lng: Number(pair[2]) };
    try {
      var url = new URL(text);
      var host = String(url.hostname || "").toLowerCase();
      var isGoogle = host === "google.com"
        || host.endsWith(".google.com")
        || host === "goo.gl"
        || host.endsWith(".goo.gl");
      if (!isGoogle) return null;
      var decoded = decodeURIComponent(text);
      var at = decoded.match(
        /@(-?\d{1,2}(?:\.\d+)?),(-?\d{1,3}(?:\.\d+)?)(?:,|$)/
      );
      if (at) return { lat: Number(at[1]), lng: Number(at[2]) };
      var raw = url.searchParams.get("query")
        || url.searchParams.get("q")
        || url.searchParams.get("ll")
        || "";
      pair = decodeURIComponent(raw).match(
        /^\s*(-?\d{1,2}(?:\.\d+)?)\s*[,;]\s*(-?\d{1,3}(?:\.\d+)?)\s*$/
      );
      return pair ? { lat: Number(pair[1]), lng: Number(pair[2]) } : null;
    } catch (error) {
      return null;
    }
  }

  function buildAdminOverridePayload(values) {
    values = values || {};
    var lat = finiteNumber(values.lat);
    var lng = finiteNumber(values.lng);
    var source = String(values.verificationSource || "").trim().toLowerCase();
    var note = String(values.note || "").trim();
    var coordinateInput = String(values.coordinateInput || "").trim();
    var evidenceUrl = String(values.evidenceUrl || "").trim();
    if (
      lat === null
      || lng === null
      || ADMIN_VERIFICATION_SOURCES.indexOf(source) < 0
      || !note
    ) return null;
    return {
      lat: lat,
      lng: lng,
      coordinate_input: coordinateInput,
      verification_source: source,
      note: note,
      evidence_url: evidenceUrl
    };
  }

  function adminOverrideEndpoint(target) {
    target = target || {};
    if (target.kind === "group") {
      return LOCATION_KEY_PATTERN.test(String(target.locationKey || ""))
        ? "/admin/api/map-location-overrides/group"
        : null;
    }
    if (target.kind === "listing") {
      var listingId = validListingId({ id: target.listingId });
      return listingId
        ? "/admin/api/map-location-overrides/listing/" + listingId
        : null;
    }
    return null;
  }

  function adminEditorModel(target, override) {
    target = target || {};
    var isGroup = target.kind === "group";
    var listingId = validListingId({ id: target.listingId });
    var rawLabel = String(target.label || "").trim();
    return {
      heading: isGroup ? "Sửa điểm chung" : "Đặt vị trí chính xác",
      targetLabel: isGroup
        ? (rawLabel || String(target.locationKey || ""))
        : "Tin #" + (listingId || "") + (rawLabel ? " · " + rawLabel : ""),
      canReset: Boolean(override && override.active),
      saveLabel: isGroup ? "Lưu điểm chung" : "Lưu vị trí chính xác"
    };
  }

  function buildSummaryUrl(snapshot) {
    var safe = normalizedSnapshot(snapshot);
    if (!safe) return null;
    var params = new URLSearchParams(safe.query);
    params.set("mode", safe.mode);
    params.delete("page");
    params.delete("limit");
    params.delete("location_key");
    return "/api/map-listings?" + params.toString();
  }

  function initialBoundsUrl(snapshot) {
    var safe = normalizedSnapshot(snapshot), params = new URLSearchParams();
    if (!safe) return null;
    var source = new URLSearchParams(safe.query);
    ['city','ward'].forEach(function (key) {
      source.getAll(key).forEach(function (value) { params.append(key,value); });
    });
    return '/api/map-initial-bounds?' + params.toString();
  }

  function viewportSnapshot(snapshot, bounds, filtered) {
    var safe = normalizedSnapshot(snapshot);
    if (!safe || !Array.isArray(bounds) || bounds.length !== 4 || !bounds.every(Number.isFinite)) return null;
    var b = [Math.max(-180, Math.floor(bounds[0]*10000)/10000), Math.max(-90, Math.floor(bounds[1]*10000)/10000),
      Math.min(180, Math.ceil(bounds[2]*10000)/10000), Math.min(90, Math.ceil(bounds[3]*10000)/10000)];
    if (b[0] >= b[2] || b[1] >= b[3]) return null;
    var params = new URLSearchParams(safe.query);
    if (!filtered) {
      ['city', 'city[]', 'ward', 'ward[]', 'ward_mode'].forEach(function (key) { params.delete(key); });
    }
    params.set('bbox', b.join(','));
    params.set('scope', filtered ? 'filtered' : 'viewport');
    return {mode: safe.mode, query: params.toString()};
  }

  function currentViewSnapshot() {
    if (!state.map) return null;
    var b = state.map.getBounds();
    return viewportSnapshot(state.snapshot, [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()], !state.browseViewport);
  }

  function renderMapScopeControls() {
    var container = element('listingMapFilterSummary');
    if (!container) return;
    clearElement(container);
    var select = create('select'); select.setAttribute('aria-label','Loại tin trên bản đồ');
    [['all','Tin rao'],['signals','Săn Deal']].forEach(function (item) {
      var option = create('option','',item[1]); option.value = item[0]; select.appendChild(option);
    });
    select.value = state.snapshot.mode;
    select.addEventListener('change', function () {
      state.snapshot = {mode: select.value, query: state.snapshot.query};
      state.loadedViewportKey = null; state.recentPayload = null;
      setPanelView('recent-loading'); requestSummary();
    });
    container.appendChild(select);
    container.appendChild(create('span','',state.browseViewport
      ? 'Theo vùng nhìn · ' + filterSummaryText(state.snapshot, true) : 'Theo bộ lọc · ' + filterSummaryText(state.snapshot)));
    var back = create('button','','Về vùng đã lọc'); back.type = 'button';
    back.addEventListener('click', function () {
      state.browseViewport = false;
      renderMapScopeControls();
      frameOpeningArea(root.L);
      requestSummary();
    });
    container.appendChild(back);
  }

  function frameOpeningArea(L) {
    if (!state.map || !state.initialBounds || !L) return;
    if (state.planningTheme === 'land_use_2030' && state.initialPlanningArea && !state.initialPlanningArea.district && root.RadarPlanningArea) {
      root.RadarPlanningArea.focus(state.map,L,state.initialPlanningArea);
      if (state.listingsVisible === false && !state.sharedView) state.map.setZoom(Math.min(14,state.map.getZoom()+1),{animate:false});
      return;
    }
    var bounds = L.latLngBounds(state.initialBounds);
    var zoom = Math.min(state.initialRegion ? state.initialRegion.max_zoom : 16, state.map.getBoundsZoom(bounds, false, [50,50]));
    // A portrait phone should open near a selected ward, rather than shrinking it to show a whole city.
    var wards = new URLSearchParams(state.entrySnapshot && state.entrySnapshot.query || '').getAll('ward').filter(Boolean);
    if (!state.initialRegion && wards.length === 1) zoom = Math.min(17,Math.max(15,zoom+1));
    if (state.listingsVisible === false && !state.sharedView) zoom = Math.min(16,Math.max(14,zoom+2));
    state.map.setView(bounds.getCenter(),zoom,{animate:false});
  }

  function buildItemsUrl(snapshot, locationKey, page, limit) {
    var safe = normalizedSnapshot(snapshot);
    var key = String(locationKey || "");
    if (
      !safe
      || key.length > 240
      || !LOCATION_KEY_PATTERN.test(key)
    ) {
      return null;
    }
    var safePage = Math.max(parseInt(page, 10) || 1, 1);
    var safeLimit = Math.min(Math.max(parseInt(limit, 10) || 20, 1), 50);
    var params = new URLSearchParams(safe.query);
    params.set("mode", safe.mode);
    params.set("location_key", key);
    params.set("page", String(safePage));
    params.set("limit", String(safeLimit));
    return "/api/map-listing-items?" + params.toString();
  }

  function buildRecentUrl(snapshot, page, limit) {
    var safe = normalizedSnapshot(snapshot);
    if (!safe) return null;
    var safePage = Math.max(parseInt(page, 10) || 1, 1);
    var safeLimit = Math.min(Math.max(parseInt(limit, 10) || 20, 1), 50);
    var params = new URLSearchParams(safe.query);
    ["mode", "location_key", "sort", "sort_by", "sort_dir"].forEach(
      function (key) { params.delete(key); }
    );
    params.set("page", String(safePage));
    params.set("limit", String(safeLimit));
    if (safe.mode === "signals") {
      params.set("sort", "newest");
      params.set("include_total", "0");
      return "/api/signals?" + params.toString();
    }
    params.set("sort_by", "date");
    params.set("sort_dir", "desc");
    return "/api/listings?" + params.toString();
  }

  function panelTabModel(viewKind) {
    var recent = String(viewKind || "").indexOf("recent") === 0;
    return {
      active: recent ? "recent" : "locations",
      title: recent ? "Deal mới nhất" : "Theo vị trí",
      recentPressed: recent ? "true" : "false",
      locationsPressed: recent ? "false" : "true"
    };
  }

  function filterSummaryText(snapshot, dateOnly) {
    var safe = normalizedSnapshot(snapshot);
    if (!safe) return "Toàn khu vực";
    var params = new URLSearchParams(safe.query);
    var labels = {
      "1w": "1 tuần",
      "1m": "1 tháng",
      "3m": "3 tháng",
      "6m": "6 tháng",
      "1y": "1 năm",
      "all": "Toàn bộ"
    };
    var dateLabel = labels[params.get("date_range")] || "Mọi thời gian";
    var wards = params.getAll("ward").filter(Boolean);
    var areaLabel = wards.length
      ? wards.length + " khu vực"
      : "Toàn khu vực";
    return dateOnly ? dateLabel : dateLabel + " · " + areaLabel;
  }

  function recentItemModel(item) {
    item = item || {};
    var images = Array.isArray(item.imgs) ? item.imgs : [];
    return {
      id: Number(item.id) || 0,
      title: String(item.title || "Tin rao"),
      thumbnail: String(
        item.thumbnail || item.primary_img || images[0] || ""
      ),
      price_ty: item.price_ty,
      area_m2: item.area_m2,
      mos_pct: Number(
        item.mos_pct_display !== undefined
          ? item.mos_pct_display
          : (item.mos_pct || 0)
      ),
      ward: String(item.ward || ""),
      road_name: String(
        item.road_name || item.street_label || item.road_label || ""
      ),
      days_ago: item.days_ago,
      card_date_reason: String(item.card_date_reason || "posted"),
      prop_type: String(item.prop_type || item.property_type || ""),
      prop_type_label: String(item.prop_type_label || ""),
      source: String(item.source || "")
    };
  }

  function buildMapShareUrl(snapshot, currentHref) {
    var safe = normalizedSnapshot(snapshot);
    if (!safe) return null;
    try {
      var url = new URL(currentHref);
      var params = new URLSearchParams(safe.query);
      SHARE_EXCLUDED_PARAMS.forEach(function (key) {
        params.delete(key);
      });
      params.set("tab", safe.mode);
      params.set("map", "1");
      url.search = params.toString();
      url.hash = "";
      return url.toString();
    } catch (error) {
      return null;
    }
  }

  function urlWithoutMapFlag(currentHref) {
    try {
      var url = new URL(currentHref);
      url.searchParams.delete("map");
      url.searchParams.delete("planning");
      url.searchParams.delete("region");
      url.searchParams.delete("locate");
      if (new URLSearchParams(url.hash.slice(1)).has('map')) url.hash = '';
      return url.toString();
    } catch (error) {
      return String(currentHref || "");
    }
  }

  function sharedMapHistoryState(currentState, active) {
    var nextState = Object.assign({}, currentState || {});
    if (active) {
      nextState.radarListingMap = true;
      nextState.radarListingMapShared = true;
    } else {
      delete nextState.radarListingMap;
      delete nextState.radarListingMapShared;
    }
    return nextState;
  }

  function safeCount(value) {
    var number = Number(value);
    return Number.isFinite(number) && number >= 0 ? Math.round(number) : 0;
  }

  function activePanelId(isMobile) {
    return isMobile ? "listingMapMobileSheet" : "listingMapPanel";
  }

  function directoryWindow(total, requestedVisible) {
    var safeTotal = safeCount(total);
    var requested = safeCount(requestedVisible);
    var visible = Math.min(
      safeTotal,
      Math.max(requested || DIRECTORY_BATCH_SIZE, DIRECTORY_BATCH_SIZE)
    );
    var nextVisible = Math.min(safeTotal, visible + DIRECTORY_BATCH_SIZE);
    return {
      visible: visible,
      nextVisible: nextVisible,
      remaining: Math.max(safeTotal - visible, 0)
    };
  }

  function panelRenderModel(isMobile, locations, requestedVisible) {
    var safeLocations = Array.isArray(locations)
      ? locations.filter(function (group) {
        return !group || group.precision !== "exact";
      })
      : [];
    var page = directoryWindow(safeLocations.length, requestedVisible);
    return {
      activePanelId: activePanelId(Boolean(isMobile)),
      inactivePanelId: activePanelId(!Boolean(isMobile)),
      groups: safeLocations.slice(0, page.visible),
      visible: page.visible,
      nextVisible: page.nextVisible,
      remaining: page.remaining
    };
  }

  function finiteNumber(value) {
    if (value === null || value === undefined || String(value).trim() === "") {
      return null;
    }
    var number = Number(value);
    return Number.isFinite(number) ? number : null;
  }

  function adminDraftPoint(target, center) {
    target = target || {};
    center = center || {};
    var withinBinhDuong = function (lat, lng) {
      return lat !== null && lng !== null
        && lat >= 10.65 && lat <= 11.55
        && lng >= 105.8 && lng <= 107.1;
    };
    var originalLat = finiteNumber(target.lat);
    var originalLng = finiteNumber(target.lng);
    if (withinBinhDuong(originalLat, originalLng)) {
      return { lat: originalLat, lng: originalLng, hasOriginal: true };
    }
    var centerLat = finiteNumber(center.lat);
    var centerLng = finiteNumber(center.lng);
    if (withinBinhDuong(centerLat, centerLng)) {
      return { lat: centerLat, lng: centerLng, hasOriginal: false };
    }
    return { lat: 11.02, lng: 106.63, hasOriginal: false };
  }

  function trimNumber(value, decimals) {
    var number = finiteNumber(value);
    if (number === null) return "";
    return Number(number.toFixed(decimals)).toLocaleString("vi-VN", {
      maximumFractionDigits: decimals
    });
  }

  function hiddenMarkerLabel() {
    return { visible: false, kind: "", line1: "", line2: "" };
  }

  function markerLabelModel(group, zoom) {
    if (!group) return hiddenMarkerLabel();
    var precision = group.precision === "nearby" ? "road" : group.precision;
    var count = safeCount(group.listing_count);
    var isPriceLabel = precision === "exact"
      || (precision === "road" && count === 1);
    if (!isPriceLabel) {
      var priorities = { road: 2, landmark: 3, ward: 4 };
      if (!count || priorities[precision] === undefined) {
        return hiddenMarkerLabel();
      }
      return {
        visible: true,
        kind: "count",
        priority: priorities[precision],
        line1: count + " tin",
        line2: "",
        width: COUNT_LABEL_WIDTH,
        height: COUNT_LABEL_HEIGHT,
        anchorY: COUNT_LABEL_ANCHOR_Y
      };
    }
    if (Number(zoom) < PRICE_LABEL_MIN_ZOOM) return hiddenMarkerLabel();
    var price = finiteNumber(group.price_ty);
    var area = finiteNumber(group.area_m2);
    var pricePerM2 = finiteNumber(group.price_per_m2);
    if (
      (pricePerM2 === null || pricePerM2 <= 0)
      && price > 0
      && area > 0
    ) {
      pricePerM2 = price * 1000 / area;
    }
    if (!(price > 0) || !(area > 0) || !(pricePerM2 > 0)) {
      return hiddenMarkerLabel();
    }
    return {
      visible: true,
      kind: "price",
      priority: precision === "exact" ? 0 : 1,
      line1: trimNumber(price, 2) + " tỷ · " + trimNumber(area, 1) + "m²",
      line2: trimNumber(pricePerM2, 1) + "tr/m²",
      width: PRICE_LABEL_WIDTH,
      height: PRICE_LABEL_HEIGHT,
      anchorY: PRICE_LABEL_ANCHOR_Y
    };
  }

  function labelRectCollides(candidate, existingRects, gap) {
    var safeGap = Math.max(finiteNumber(gap) || 0, 0);
    var rects = Array.isArray(existingRects) ? existingRects : [];
    return rects.some(function (rect) {
      return !(
        candidate.right + safeGap <= rect.left
        || candidate.left - safeGap >= rect.right
        || candidate.bottom + safeGap <= rect.top
        || candidate.top - safeGap >= rect.bottom
      );
    });
  }

  function markerLabelRect(point, model) {
    var width = model && finiteNumber(model.width);
    var height = model && finiteNumber(model.height);
    var anchorY = model && finiteNumber(model.anchorY);
    width = width > 0 ? width : COUNT_LABEL_WIDTH;
    height = height > 0 ? height : COUNT_LABEL_HEIGHT;
    anchorY = anchorY > 0 ? anchorY : COUNT_LABEL_ANCHOR_Y;
    return {
      left: point.x - (width / 2),
      right: point.x + (width / 2),
      top: point.y - anchorY,
      bottom: point.y - anchorY + height
    };
  }

  function markerLabelClassName(group, model) {
    var precision = group && group.precision === "nearby"
      ? "road"
      : String((group && group.precision) || "");
    return "listing-map-marker-label listing-map-marker-label-"
      + model.kind + " listing-map-marker-label-precision-" + precision;
  }

  function closerInitialZoom(fittedZoom) {
    var zoom = finiteNumber(fittedZoom);
    if (zoom === null) return INITIAL_MAP_MIN_ZOOM;
    return Math.min(
      Math.max(zoom + 1, INITIAL_MAP_MIN_ZOOM),
      INITIAL_MAP_MAX_ZOOM
    );
  }

  function batchRanges(total, batchSize) {
    var safeTotal = safeCount(total);
    var safeBatch = Math.max(safeCount(batchSize) || 1, 1);
    var ranges = [];
    for (var start = 0; start < safeTotal; start += safeBatch) {
      ranges.push([start, Math.min(start + safeBatch, safeTotal)]);
    }
    return ranges;
  }

  function nextBatch(total, start, batchSize) {
    var safeTotal = safeCount(total);
    var safeStart = Math.min(safeCount(start), safeTotal);
    var safeBatch = Math.max(safeCount(batchSize) || 1, 1);
    var end = Math.min(safeStart + safeBatch, safeTotal);
    return {
      start: safeStart,
      end: end,
      done: end >= safeTotal
    };
  }

  function canContinueMarkerRender(
    isOpen,
    expectedGeneration,
    currentGeneration,
    hasMarkerLayer
  ) {
    return Boolean(
      isOpen
      && hasMarkerLayer
      && expectedGeneration === currentGeneration
    );
  }

  function mobileSheetModel(expanded, viewKind) {
    var isExpanded = Boolean(expanded);
    var isDirectory = String(viewKind || "directory") === "directory";
    return {
      expanded: isExpanded,
      state: isExpanded ? "expanded" : "collapsed",
      ariaExpanded: isExpanded ? "true" : "false",
      label: isExpanded
        ? "Thu gọn"
        : (isDirectory ? "Xem danh sách vị trí" : "Mở rộng")
    };
  }

  function sheetExpandedForView(kind, currentExpanded) {
    if (["items-loading", "items", "items-error", "admin-edit"].indexOf(kind) >= 0) {
      return true;
    }
    return Boolean(currentExpanded);
  }

  function selectedSheetActionModel(viewKind) {
    return {
      backLabel: "← Tất cả vị trí",
      retryLabel: viewKind === "items-error" ? "Thử lại" : null
    };
  }

  function normalizeAccuracyRadius(value) {
    var number = Number(value);
    if (!Number.isFinite(number) || number <= 0) return 0;
    return Math.min(Math.round(number), 20000);
  }

  function locationTargetZoom(currentZoom) {
    var zoom = finiteNumber(currentZoom);
    return Math.max(zoom === null ? 0 : zoom, 16);
  }

  function geolocationErrorMessage(error) {
    var code = Number(error && error.code);
    if (code === 1) return "Vị trí đang bị chặn. Hãy cho phép Vị trí trong cài đặt trang web của trình duyệt rồi thử lại.";
    if (code === 2) return "Không xác định được vị trí.";
    if (code === 3) return "Định vị quá thời gian, hãy thử lại.";
    return "Không thể định vị lúc này.";
  }

  function isCurrentLocationCallback(
    requestId,
    activeRequestId,
    isOpen,
    hasMap
  ) {
    return Boolean(
      requestId === activeRequestId
      && isOpen
      && hasMap
    );
  }

  function safeTrackingContext(input) {
    input = input || {};
    var output = {};
    var mode = normalizeMode(input.mode);
    if (mode) output.mode = mode;
    if (
      ["exact", "road", "landmark", "ward"]
        .indexOf(input.precision) >= 0
    ) {
      output.precision = input.precision;
    }
    [
      "listing_count",
      "mapped_count",
      "unmapped_count",
      "group_count"
    ].forEach(function (key) {
      if (Object.prototype.hasOwnProperty.call(input, key)) {
        output[key] = safeCount(input[key]);
      }
    });
    if (Array.isArray(input.layer_ids)) {
      output.layer_ids = input.layer_ids
        .map(String)
        .filter(function (value) {
          return SAFE_ID_PATTERN.test(value);
        })
        .slice(0, 12);
    }
    if (VALID_BASE_LAYERS.indexOf(input.base_layer_id) >= 0) {
      output.base_layer_id = input.base_layer_id;
    }
    if (SAFE_ID_PATTERN.test(String(input.close_reason || ""))) {
      output.close_reason = String(input.close_reason);
    }
    return output;
  }

  function emitTrack(action, context) {
    if (!root) return;
    var allowed = [
      "listing_map_opened",
      "listing_map_closed",
      "listing_map_base_layer_changed",
      "listing_map_group_selected",
      "listing_map_retry"
    ];
    if (allowed.indexOf(action) < 0) return;
    try {
      if (typeof root.track === "function") {
        root.track(action, { context: safeTrackingContext(context) });
      }
    } catch (error) {
      // Telemetry is best effort and must never block the map.
    }
  }

  function vendorConfig() {
    return (root && root.RADAR_MAP_VENDOR) || {};
  }

  function appendVendorStyle(doc, config) {
    var existing = doc.querySelector("link[data-radar-leaflet-style]");
    if (existing) return Promise.resolve(existing);
    return new Promise(function (resolve, reject) {
      var link = doc.createElement("link");
      link.rel = "stylesheet";
      link.href = config.url;
      link.integrity = config.integrity;
      link.crossOrigin = "anonymous";
      link.dataset.radarLeafletStyle = "true";
      link.onload = function () { resolve(link); };
      link.onerror = function () {
        link.remove();
        reject(new Error("Leaflet stylesheet failed to load"));
      };
      doc.head.appendChild(link);
    });
  }

  function appendVendorScript(doc, config) {
    if (root && root.L) return Promise.resolve(root.L);
    var existing = doc.querySelector("script[data-radar-leaflet-script]");
    if (existing) {
      return new Promise(function (resolve, reject) {
        existing.addEventListener("load", function () {
          resolve(root.L);
        }, { once: true });
        existing.addEventListener("error", function () {
          reject(new Error("Leaflet script failed to load"));
        }, { once: true });
      });
    }
    return new Promise(function (resolve, reject) {
      var script = doc.createElement("script");
      script.src = config.url;
      script.integrity = config.integrity;
      script.crossOrigin = "anonymous";
      script.async = true;
      script.dataset.radarLeafletScript = "true";
      script.onload = function () {
        if (root.L) resolve(root.L);
        else reject(new Error("Leaflet did not initialize"));
      };
      script.onerror = function () {
        script.remove();
        reject(new Error("Leaflet script failed to load"));
      };
      doc.body.appendChild(script);
    });
  }

  function loadLeaflet() {
    if (!root || !root.document) {
      return Promise.reject(new Error("Leaflet requires a browser"));
    }
    if (root.L) return Promise.resolve(root.L);
    if (leafletPromise) return leafletPromise;
    var config = vendorConfig();
    if (
      !config.leafletScript
      || !config.leafletStyle
      || !config.leafletScript.url
      || !config.leafletStyle.url
    ) {
      return Promise.reject(new Error("Missing Leaflet vendor configuration"));
    }
    leafletPromise = Promise.all([
      appendVendorStyle(root.document, config.leafletStyle),
      appendVendorScript(root.document, config.leafletScript)
    ]).then(function () {
      return root.L;
    }).catch(function (error) {
      leafletPromise = null;
      throw error;
    });
    return leafletPromise;
  }

  function element(id) {
    return root && root.document
      ? root.document.getElementById(id)
      : null;
  }

  function setListingsVisible(visible) {
    visible = Boolean(visible);
    if (state.listingsVisible === visible) return visible;
    state.listingsVisible = visible;
    if(!visible){state.groupPanelOpen=false;if(state.workspace)state.workspace.classList.toggle('has-group-panel',false);}
    if (state.workspace) state.workspace.classList.toggle('listings-hidden', !visible);
    if (!visible) {
      setMapTask('listings',false);
      setMapTask('group-items',false);
      ++summarySequence; ++itemSequence;
      if (state.summaryController) state.summaryController.abort();
      if (state.itemController) state.itemController.abort();
      root.clearTimeout(state.viewportTimer);
      state.pendingViewportKey = null; state.loadedViewportKey = null;
      cancelMarkerRender(); clearMarkerLabels();
      state.markerLabelGroups = [];
      if (state.markerLayer) state.markerLayer.clearLayers();
      closePreview();
      if (state.adminEdit) cancelAdminEdit();
      state.selectedGroup = null; state.summary = null; state.recentPayload = null;
      setMobileSheetExpanded(false);
      setPanelView('recent-loading');
    } else if (state.open) {
      if (state.map) state.map.invalidateSize({pan: false});
      requestSummary();
    }
    if (state.map) state.map.fire('planning:listings-visibility', {visible:visible});
    syncMapUrl();
    return visible;
  }

  function setGroupPanelOpen(visible) {
    var changed=state.groupPanelOpen!==Boolean(visible);
    state.groupPanelOpen = Boolean(visible);
    if(state.workspace)state.workspace.classList.toggle('has-group-panel',state.groupPanelOpen);
    if(changed&&state.map)state.map.invalidateSize({pan:false});
  }

  function setMapTask(key,busy,label) {
    if(state.map&&state.map.fire)state.map.fire('planning:busy',{key:key,busy:busy,label:label});
  }

  function setFocusMode(enabled) {
    state.focusMode = Boolean(enabled);
    if (state.workspace) {
      state.workspace.classList.toggle("is-focus-mode", state.focusMode);
      state.workspace.setAttribute('aria-modal',state.focusMode ? 'true' : 'false');
    }
    if (root && root.document && root.document.body) {
      root.document.body.classList.toggle(
        "listing-map-focus-mode",
        state.focusMode
      );
    }
    var button = element("listingMapFocusButton");
    var label = element("listingMapFocusLabel");
    if (button) {
      button.setAttribute("aria-pressed", state.focusMode ? "true" : "false");
      button.setAttribute(
        "aria-label",
        state.focusMode
          ? "Hiện bộ lọc và danh sách deal"
          : "Tập trung bản đồ"
      );
    }
    if (label) {
      label.textContent = state.focusMode ? "Hiện bảng" : "Toàn màn hình";
    }
    if (state.map && root && typeof root.setTimeout === "function") {
      root.setTimeout(function () {
        if (state.map) state.map.invalidateSize({ pan: false });
      }, 0);
    }
    return state.focusMode;
  }

  function toggleFocusMode() {
    if (!state.open) return false;
    return setFocusMode(!state.focusMode);
  }

  function toggleFilters() {
    if (state.focusMode && root.innerWidth > 1024) {
      root.document.body.classList.toggle('listing-map-filter-open');
    } else if (typeof root.toggleMenu === 'function') root.toggleMenu();
    root.setTimeout(function () {
      if (state.map) state.map.invalidateSize({pan:false});
    },320);
  }

  function outsideFilters(target, sidebar, trigger) {
    return !!target && (!sidebar || !sidebar.contains(target)) && (!trigger || !trigger.contains(target));
  }

  function onOutsideFilterPointer(event) {
    if (!state.open) return;
    var sidebar=element('sidebar'),body=root.document.body;
    if (!body.classList.contains('listing-map-filter-open') && !(sidebar&&sidebar.classList.contains('show'))) return;
    if (!outsideFilters(event.target,sidebar,root.document.querySelector('.planning-filter-button'))) return;
    body.classList.remove('listing-map-filter-open');
    if (sidebar&&sidebar.classList.contains('show')&&typeof root.hideSidebarMobile==='function')root.hideSidebarMobile();
    root.setTimeout(function(){if(state.map)state.map.invalidateSize({pan:false});},320);
  }

  function observeMapSize(map, environment) {
    var env = environment || root;
    var container = map.getContainer();
    var width = container.clientWidth, height = container.clientHeight;
    var disposed = false;
    function resize() {
      if (disposed || !container.clientWidth || !container.clientHeight) return;
      if (width === container.clientWidth && height === container.clientHeight) return;
      width = container.clientWidth;
      height = container.clientHeight;
      map.invalidateSize({pan: false});
    }
    if (typeof env.ResizeObserver === 'function') {
      var observer = new env.ResizeObserver(resize);
      observer.observe(container);
      return function () { disposed = true; observer.disconnect(); };
    }
    env.addEventListener('resize', resize);
    return function () { disposed = true; env.removeEventListener('resize', resize); };
  }

  function setStatus(text, busy) {
    var status = element("listingMapStatus");
    if (!status) return;
    status.textContent = String(text || "");
    status.setAttribute("aria-busy", busy ? "true" : "false");
    setMapTask('listings',Boolean(busy),text);
  }

  function clearElement(target) {
    if (!target) return;
    while (target.firstChild) target.removeChild(target.firstChild);
  }

  function create(tag, className, text) {
    var node = root.document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function isAdminUser() {
    return Boolean(root && String(root.USER_TIER || "") === "admin");
  }

  function syncAdminEditModeToggle() {
    var toggle = element("listingMapEditModeToggle");
    if (!toggle) return;
    var model = adminEditModeModel(root && root.USER_TIER, state.adminEditMode);
    toggle.hidden = !model.visible;
    toggle.textContent = model.label;
    toggle.setAttribute("aria-pressed", model.ariaPressed);
    toggle.setAttribute(
      "aria-label",
      model.enabled ? "Tắt chế độ sửa định vị" : "Bật chế độ sửa định vị"
    );
    toggle.classList.toggle("is-active", model.enabled);
  }

  function toggleAdminEditMode() {
    if (!isAdminUser() || !state.open) return false;
    state.adminEditMode = !state.adminEditMode;
    if (!state.adminEditMode && state.adminEdit) {
      cancelAdminEdit();
    }
    syncAdminEditModeToggle();
    return state.adminEditMode;
  }

  function isMobileViewport() {
    return Boolean(state.mediaQuery && state.mediaQuery.matches);
  }

  function activePanel() {
    return element(activePanelId(isMobileViewport()));
  }

  function inactivePanel() {
    return element(activePanelId(!isMobileViewport()));
  }

  function clearPanels() {
    clearElement(element("listingMapPanel"));
    clearElement(element("listingMapMobileSheet"));
  }

  function cancelDirectoryRender() {
    state.directoryGeneration += 1;
    if (state.directoryFrameId !== null) {
      if (typeof root.cancelAnimationFrame === "function") {
        root.cancelAnimationFrame(state.directoryFrameId);
      } else {
        root.clearTimeout(state.directoryFrameId);
      }
    }
    state.directoryFrameId = null;
  }

  function scheduleDirectoryChunk(callback) {
    if (typeof root.requestAnimationFrame === "function") {
      state.directoryFrameId = root.requestAnimationFrame(callback);
      return;
    }
    state.directoryFrameId = root.setTimeout(callback, 0);
  }

  function appendDirectoryGroups(list, groups) {
    cancelDirectoryRender();
    var generation = state.directoryGeneration;
    var index = 0;

    function appendChunk() {
      if (!state.open || generation !== state.directoryGeneration) return;
      var end = Math.min(index + DIRECTORY_FRAME_CHUNK_SIZE, groups.length);
      var fragment = root.document.createDocumentFragment();
      for (; index < end; index += 1) {
        fragment.appendChild(groupButton(groups[index]));
      }
      list.appendChild(fragment);
      if (index < groups.length) {
        scheduleDirectoryChunk(appendChunk);
      } else {
        state.directoryFrameId = null;
      }
    }

    appendChunk();
  }

  function renderRetry(target, message, retry, retryContext) {
    clearElement(target);
    var box = create("div", "listing-map-error");
    box.appendChild(create("strong", "", message));
    var button = create("button", "listing-map-retry", "Thử lại");
    button.type = "button";
    button.addEventListener("click", function () {
      emitTrack("listing_map_retry", retryContext || {});
      retry();
    });
    box.appendChild(button);
    target.appendChild(box);
  }

  function fetchJson(url, controller) {
    return root.fetch(url, {
      signal: controller.signal,
      cache: "no-store",
      credentials: "same-origin"
    }).then(function (response) {
      if (!response.ok) {
        throw new Error(response.status + " " + response.statusText);
      }
      return response.json();
    });
  }

  function fetchAdminJson(url, method, payload) {
    return root.fetch(url, {
      method: method,
      cache: "no-store",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: payload === undefined ? undefined : JSON.stringify(payload)
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (data) {
        if (!response.ok) {
          var error = new Error(data.error || response.statusText || "request_failed");
          error.code = data.error || "request_failed";
          error.status = response.status;
          throw error;
        }
        return data;
      });
    });
  }

  function adminErrorMessage(error) {
    var code = String((error && error.code) || "");
    var messages = {
      coordinate_not_found: "Không đọc được tọa độ. Hãy dán lat,lng hoặc link Google Maps đầy đủ.",
      invalid_coordinates: "Tọa độ chưa hợp lệ.",
      coordinate_mismatch: "Tọa độ nhập tay không khớp link đã dán.",
      coordinate_out_of_bounds: "Vị trí nằm ngoài vùng phục vụ Bình Dương.",
      invalid_verification_source: "Hãy chọn nguồn xác minh.",
      note_required: "Hãy nhập ghi chú xác minh.",
      invalid_evidence_url: "Link bằng chứng chưa hợp lệ.",
      listing_not_found: "Không tìm thấy mã tin này.",
      location_not_found: "Marker không còn tồn tại. Hãy tải lại Maps.",
      override_not_found: "Vị trí này chưa có chỉnh sửa thủ công.",
      admin_required: "Phiên admin đã hết hạn. Hãy đăng nhập lại."
    };
    return messages[code] || "Không lưu được vị trí. Hãy thử lại.";
  }

  function markerRadius(precision, zoom) {
    var baseRadius = precision === "ward"
      ? 8
      : (precision === "landmark" ? 7 : 6);
    var numericZoom = Number(zoom);
    if (numericZoom >= CLOSE_MARKER_HIGH_ZOOM) return baseRadius + 2;
    if (numericZoom >= CLOSE_MARKER_MEDIUM_ZOOM) return baseRadius + 1;
    return baseRadius;
  }

  function markerStyle(precision, zoom) {
    if (precision === "exact") {
      return {
        radius: markerRadius(precision, zoom),
        color: "#047857",
        weight: 2,
        fillColor: "#10b981",
        fillOpacity: 0.86
      };
    }
    if (precision === "road") {
      return {
        radius: markerRadius(precision, zoom),
        color: "#3730a3",
        weight: 2,
        fillColor: "#6366f1",
        fillOpacity: 0.84
      };
    }
    if (precision === "landmark") {
      return {
        radius: markerRadius(precision, zoom),
        color: "#be123c",
        weight: 2,
        fillColor: "#fb7185",
        fillOpacity: 0.84
      };
    }
    return {
      radius: markerRadius(precision, zoom),
      color: "#b45309",
      weight: 2,
      fillColor: "#f59e0b",
      fillOpacity: 0.82
    };
  }

  function activateBaseLayer(layerId) {
    var safeId = normalizeBaseLayer(layerId);
    var layer = state.baseLayers[safeId];
    if (!state.map || !layer) return;
    Object.keys(state.baseLayers).forEach(function (key) {
      var candidate = state.baseLayers[key];
      if (key !== safeId && state.map.hasLayer(candidate)) {
        state.map.removeLayer(candidate);
      }
    });
    if (!state.map.hasLayer(layer)) layer.addTo(state.map);
    state.activeBaseLayer = safeId;
    syncMapUrl();
  }

  function setLocationButtonLoading(loading) {
    setMapTask('location',Boolean(loading),'Đang xác định vị trí…');
    var headerButton=root.document&&root.document.getElementById('listingMapLocateArea');
    if(headerButton){headerButton.disabled=Boolean(loading);headerButton.setAttribute('aria-busy',String(Boolean(loading)));}
    if (!state.locationButton) return;
    state.locationButton.disabled = Boolean(loading);
    state.locationButton.setAttribute(
      "aria-busy",
      loading ? "true" : "false"
    );
    state.locationButton.classList.toggle("is-loading", Boolean(loading));
  }

  function showMapFeedback(message, kind) {
    if (!state.mapFeedbackElement) return;
    if (state.mapFeedbackTimer !== null) {
      root.clearTimeout(state.mapFeedbackTimer);
    }
    state.mapFeedbackElement.textContent = String(message || "");
    state.mapFeedbackElement.dataset.kind = kind || "info";
    state.mapFeedbackElement.hidden = false;
    state.mapFeedbackTimer = root.setTimeout(function () {
      state.mapFeedbackTimer = null;
      if (state.mapFeedbackElement) state.mapFeedbackElement.hidden = true;
    }, 2500);
  }

  function clearUserLocation() {
    state.locationRequestId += 1;
    if(state.locationAreaRequest){state.locationAreaRequest.abort();state.locationAreaRequest=null;}
    if (state.map && state.userLocationMarker) {
      state.map.removeLayer(state.userLocationMarker);
    }
    if (state.map && state.userAccuracyCircle) {
      state.map.removeLayer(state.userAccuracyCircle);
    }
    state.userLocationMarker = null;
    state.userAccuracyCircle = null;
    setLocationButtonLoading(false);
    if (state.mapFeedbackTimer !== null) {
      root.clearTimeout(state.mapFeedbackTimer);
      state.mapFeedbackTimer = null;
    }
    state.mapFeedbackElement = null;
    state.locationButton = null;
    state.shareButton = null;
    state.mapActionControl = null;
  }

  function requestUserLocation(selectArea) {
    var geolocation = root.navigator && root.navigator.geolocation;
    if (!geolocation || typeof geolocation.getCurrentPosition !== "function") {
      showMapFeedback("Trình duyệt không hỗ trợ định vị.", "error");
      return;
    }
    state.locationRequestId += 1;
    if(state.locationAreaRequest)state.locationAreaRequest.abort();
    var requestId = state.locationRequestId;
    setLocationButtonLoading(true);
    showMapFeedback("Hãy chọn Cho phép nếu trình duyệt hỏi quyền truy cập vị trí.", "info");
    // Calling this from the user click lets the browser request permission.
    geolocation.getCurrentPosition(function (position) {
      if (!isCurrentLocationCallback(
        requestId,
        state.locationRequestId,
        state.open,
        Boolean(state.map)
      )) return;
      var latitude = finiteNumber(position && position.coords && position.coords.latitude);
      var longitude = finiteNumber(position && position.coords && position.coords.longitude);
      if (latitude === null || longitude === null) {
        setLocationButtonLoading(false);
        showMapFeedback("Không xác định được vị trí.", "error");
        return;
      }
      if (state.userLocationMarker) {
        state.map.removeLayer(state.userLocationMarker);
      }
      if (state.userAccuracyCircle) {
        state.map.removeLayer(state.userAccuracyCircle);
      }
      state.userAccuracyCircle = root.L.circle([latitude, longitude], {
        radius: normalizeAccuracyRadius(position.coords.accuracy),
        className: "listing-map-user-accuracy",
        color: "#2563eb",
        fillColor: "#60a5fa",
        fillOpacity: 0.12,
        opacity: 0.38,
        weight: 1,
        interactive: false
      }).addTo(state.map);
      state.userLocationMarker = root.L.circleMarker(
        [latitude, longitude],
        {
          radius: 7,
          className: "listing-map-user-location",
          color: "#ffffff",
          fillColor: "#2563eb",
          fillOpacity: 1,
          opacity: 1,
          weight: 3,
          interactive: false
        }
      ).addTo(state.map);
      state.map.setView(
        [latitude, longitude],
        locationTargetZoom(state.map.getZoom())
      );
      if(selectArea===true){
        var request=new root.AbortController();state.locationAreaRequest=request;
        root.fetch('/api/planning/locate-area.json',{method:'POST',credentials:'omit',cache:'no-store',signal:request.signal,
          headers:{'Content-Type':'application/json'},body:JSON.stringify({latitude:latitude,longitude:longitude})})
          .then(function(response){if(!response.ok)throw new Error('Area lookup unavailable');return response.json();})
          .then(function(data){
            if(!isCurrentLocationCallback(requestId,state.locationRequestId,state.open,Boolean(state.map)))return;
            if(data.matched&&typeof data.province==='string'&&typeof data.district==='string'){
              state.map.fire('planning:locate-area',{province:data.province,district:data.district,position:[latitude,longitude]});
              showMapFeedback('Đã chọn khu vực theo vị trí của bạn.','success');
            }else showMapFeedback('Đã tới vị trí của bạn; chưa xác định được khu vực. Anh/chị có thể chọn khu vực thủ công.','info');
          }).catch(function(error){
            if(error.name!=='AbortError'&&isCurrentLocationCallback(requestId,state.locationRequestId,state.open,Boolean(state.map)))
              showMapFeedback('Đã tới vị trí; chưa tra được khu vực. Vui lòng chọn khu vực thủ công.','error');
          }).finally(function(){
            if(state.locationAreaRequest===request)state.locationAreaRequest=null;
            if(isCurrentLocationCallback(requestId,state.locationRequestId,state.open,Boolean(state.map)))setLocationButtonLoading(false);
          });
        return;
      }
      setLocationButtonLoading(false);
      showMapFeedback("Đã xác định vị trí của bạn.", "success");
    }, function (error) {
      if (!isCurrentLocationCallback(
        requestId,
        state.locationRequestId,
        state.open,
        Boolean(state.map)
      )) return;
      setLocationButtonLoading(false);
      showMapFeedback(geolocationErrorMessage(error), "error");
    }, {
      enableHighAccuracy: true,
      timeout: 10000,
      maximumAge: 0
    });
  }

  function copyShareUrl(url) {
    var navigatorObject = root.navigator || {};
    if (
      navigatorObject.clipboard
      && typeof navigatorObject.clipboard.writeText === "function"
    ) {
      return navigatorObject.clipboard.writeText(url);
    }
    return new Promise(function (resolve, reject) {
      var textarea = root.document.createElement("textarea");
      textarea.value = url;
      textarea.readOnly = true;
      textarea.setAttribute("aria-hidden", "true");
      textarea.style.position = "fixed";
      textarea.style.opacity = "0";
      root.document.body.appendChild(textarea);
      textarea.select();
      try {
        if (!root.document.execCommand("copy")) {
          throw new Error("copy_failed");
        }
        resolve();
      } catch (error) {
        reject(error);
      } finally {
        textarea.remove();
      }
    });
  }

  function shareCurrentMap() {
    syncMapUrl();
    var shareUrl = root.location && root.location.href;
    if (!shareUrl) {
      showMapFeedback("Không thể tạo liên kết, hãy thử lại.", "error");
      return;
    }
    var navigatorObject = root.navigator || {};
    if (typeof navigatorObject.share === "function") {
      try {
        Promise.resolve(navigatorObject.share({
          title: "Radar BĐS Maps",
          url: shareUrl
        })).catch(function (error) {
          if (!error || error.name !== "AbortError") {
            showMapFeedback("Không thể chia sẻ, hãy thử lại.", "error");
          }
        });
      } catch (error) {
        showMapFeedback("Không thể chia sẻ, hãy thử lại.", "error");
      }
      return;
    }
    copyShareUrl(shareUrl).then(function () {
      showMapFeedback("Đã sao chép", "success");
    }).catch(function () {
      showMapFeedback("Không thể sao chép, hãy thử lại.", "error");
    });
  }

  function mountMapActionControls(L) {
    var MapActions = L.Control.extend({
      options: { position: "topleft" },
      onAdd: function () {
        var container = L.DomUtil.create(
          "div",
          "leaflet-bar listing-map-map-actions"
        );
        var locate = L.DomUtil.create(
          "button",
          "listing-map-control-button listing-map-locate-button",
          container
        );
        locate.type = "button";
        locate.title = "Vị trí của tôi";
        locate.setAttribute("aria-label", "Vị trí của tôi");
        locate.setAttribute("aria-busy", "false");
        locate.innerHTML = '<span aria-hidden="true">⌖</span>';
        var share = L.DomUtil.create(
          "button",
          "listing-map-control-button listing-map-share-button",
          container
        );
        share.type = "button";
        share.title = "Chia sẻ";
        share.setAttribute("aria-label", "Chia sẻ");
        share.innerHTML = '<span aria-hidden="true">↗</span>';
        var feedback = L.DomUtil.create(
          "div",
          "listing-map-feedback",
          container
        );
        feedback.hidden = true;
        feedback.setAttribute("role", "status");
        feedback.setAttribute("aria-live", "polite");
        L.DomEvent.disableClickPropagation(container);
        L.DomEvent.disableScrollPropagation(container);
        L.DomEvent.on(locate, "click", requestUserLocation);
        L.DomEvent.on(share, "click", shareCurrentMap);
        state.locationButton = locate;
        state.shareButton = share;
        state.mapFeedbackElement = feedback;
        return container;
      }
    });
    state.mapActionControl = new MapActions();
    state.mapActionControl.addTo(state.map);
  }

  function initMap(L, openingBounds) {
    var canvas = element("listingMapCanvas");
    if (!canvas) throw new Error("Missing listing map canvas");
    if (state.disposePlanningOverlay) state.disposePlanningOverlay();
    state.disposePlanningOverlay = null;
    if (state.map) {
      clearUserLocation();
      state.map.remove();
    }
    if (state.disposeMapResize) state.disposeMapResize();
    state.map = L.map(canvas, mapOptions());
    state.disposeMapResize = observeMapSize(state.map, root);
    var filterSummary = element('listingMapFilterSummary');
    if (filterSummary) {
      L.DomEvent.disableClickPropagation(filterSummary);
      L.DomEvent.disableScrollPropagation(filterSummary);
    }
    // SVG paths catch clicks only on markers, leaving empty map space to parcels.
    state.markerRenderer = L.svg({pane: 'markerPane'});
    var definitions = mapBaseLayers();
    state.baseLayers = {
      street: L.tileLayer(definitions.street.url, definitions.street),
      satellite: L.tileLayer(
        definitions.satellite.url,
        definitions.satellite
      )
    };
    bindSatelliteLabels(L, state.map, state.baseLayers.satellite);
    var currentMap = state.map;
    Object.keys(state.baseLayers).forEach(function(id){
      var base=state.baseLayers[id];
      base.on('loading',function(){if(state.map===currentMap&&state.activeBaseLayer===id)setMapTask('basemap',true,'Đang tải bản đồ nền…');});
      base.on('load',function(){if(state.map===currentMap&&state.activeBaseLayer===id)setMapTask('basemap',false);});
      base.on('remove',function(){if(state.map===currentMap)setMapTask('basemap',false);});
    });
    bindStreetTileFallback(currentMap, state.baseLayers.street, definitions.street, function (message) {
      if (state.map === currentMap && state.activeBaseLayer === "street") setStatus(message, false);
    });
    state.activeBaseLayer = state.sharedView ? state.sharedView.base : defaultBaseLayer(state.planningTheme);
    state.baseLayers[state.activeBaseLayer].addTo(state.map);
    state.baseLayerControl = L.control.layers({
      "Bản đồ đường phố": state.baseLayers.street,
      "Ảnh vệ tinh": state.baseLayers.satellite
    }, null, { position: "topright", collapsed: true }).addTo(state.map);
    var baseToggle = state.baseLayerControl.getContainer().querySelector('.leaflet-control-layers-toggle');
    if (baseToggle) {
      baseToggle.setAttribute('aria-label', 'Bản đồ nền');
      baseToggle.title = 'Bản đồ nền';
    }
    syncBaseLayerControl();
    state.map.on("baselayerchange", function (event) {
      var selected = event.layer === state.baseLayers.satellite
        ? "satellite"
        : "street";
      state.activeBaseLayer = selected;
      syncMapUrl();
      emitTrack("listing_map_base_layer_changed", {
        mode: state.snapshot && state.snapshot.mode,
        base_layer_id: selected,
        layer_ids: [selected]
      });
    });
    state.baseLayers.satellite.on("tileerror", function () {
      if (state.activeBaseLayer === "satellite") {
        activateBaseLayer("street");
        setStatus(
          "Ảnh vệ tinh không tải được; đã chuyển về bản đồ đường phố.",
          false
        );
      }
    });
    state.markerLayer = L.layerGroup().addTo(state.map);
    state.markerLabelLayer = L.layerGroup().addTo(state.map);
    mountMapActionControls(L);
    if (state.map.attributionControl) {
      var attribution=state.map.attributionControl.getContainer();
      var sources=root.document.createElement('details'),sourceToggle=root.document.createElement('summary');
      sources.className='listing-map-attribution leaflet-control';
      sourceToggle.textContent='ⓘ';sourceToggle.setAttribute('aria-label','Nguồn bản đồ');sourceToggle.title='Nguồn bản đồ';
      attribution.parentNode.appendChild(sources);sources.appendChild(sourceToggle);sources.appendChild(attribution);
      L.DomEvent.disableClickPropagation(sources);L.DomEvent.disableScrollPropagation(sources);
    }
    state.map.on("zoomend", function () {
      refreshMarkerRadii();
      scheduleMarkerLabelRefresh();
    });
    state.map.on("moveend", scheduleMarkerLabelRefresh);
    if (openingBounds) frameOpeningArea(L);
    else state.map.setView([11.02, 106.63], 11);
    if (state.sharedView) state.map.setView(state.sharedView.center,state.sharedView.zoom,{animate:false});
    state.map.on('movestart', function () {
      root.clearTimeout(state.viewportTimer);
      if (state.summaryController) state.summaryController.abort();
      ++summarySequence; state.pendingViewportKey = null;
    });
    state.map.on('dragstart', function () {
      // Programmatic framing, parcel selection and zooming keep the sidebar scope.
      if (!state.browseViewport) {
        state.browseViewport = true;
        renderMapScopeControls();
      }
    });
    state.map.on('moveend', function () {
      syncMapUrl();
      root.clearTimeout(state.viewportTimer);
      if (!state.listingsVisible) return;
      state.viewportTimer = root.setTimeout(function () {
        if (!state.open || state.adminEdit) return;
        var view = currentViewSnapshot();
        var key = view && buildSummaryUrl(view);
        if (key && key !== state.loadedViewportKey && key !== state.pendingViewportKey) requestSummary();
      },350);
    });
    if ((root.RADAR_PLANNING_PILOT || root.RADAR_PLANNING_CONFIG) && root.RadarPlanningOverlay) {
      state.disposePlanningOverlay = root.RadarPlanningOverlay.mount(state.map, L, root, {
        initialTheme: state.planningTheme,
        autoTheme: state.autoPlanningTheme,
        initialRegion: state.initialRegion && state.initialRegion.id,
        initialArea: state.initialPlanningArea,
        areaSlot: root.document.getElementById('listingMapAreaHost'),
        listingsVisible: state.listingsVisible,
        onToggleListings: function () { return setListingsVisible(!state.listingsVisible); },
        onThemeEnabled: function (theme) { state.planningTheme=theme; syncMapUrl(); },
        onThemeDisabled: function (theme) { if(state.planningTheme===theme){state.planningTheme=null;syncMapUrl();} },
        onAreaChange: function (area) {
          if(!area.location){state.locationRequestId++;if(state.locationAreaRequest)state.locationAreaRequest.abort();setLocationButtonLoading(false);}
          state.initialPlanningArea=area;
          if (area.province !== 'binh-duong') setListingsVisible(false);
          syncMapUrl();
        },
        onToggleFilters: toggleFilters
      });
    }
    syncMapUrl();
    if(state.locateOnOpen){state.locateOnOpen=false;requestUserLocation(true);}
    root.setTimeout(function () {
      if (state.map) state.map.invalidateSize({pan: false});
    }, 0);
  }

  function refreshMarkerRadii() {
    if (!state.map || !state.markerLayer) return;
    var zoom = state.map.getZoom();
    state.markerLayer.eachLayer(function (layer) {
      if (!layer || typeof layer.setRadius !== "function") return;
      layer.setRadius(markerRadius(layer._radarPrecision, zoom));
    });
  }

  function clearAdminEditLayers() {
    if (state.map && state.adminMapClickHandler) {
      state.map.off("click", state.adminMapClickHandler);
    }
    if (state.map && state.adminOldMarker) {
      state.map.removeLayer(state.adminOldMarker);
    }
    if (state.map && state.adminDraftMarker) {
      state.map.removeLayer(state.adminDraftMarker);
    }
    state.adminMapClickHandler = null;
    state.adminOldMarker = null;
    state.adminDraftMarker = null;
  }

  function syncAdminCoordinateFields() {
    var target = activePanel();
    if (!target || !state.adminEdit) return;
    var latInput = target.querySelector("[data-map-admin-lat]");
    var lngInput = target.querySelector("[data-map-admin-lng]");
    if (latInput) latInput.value = Number(state.adminEdit.lat).toFixed(7);
    if (lngInput) lngInput.value = Number(state.adminEdit.lng).toFixed(7);
  }

  function updateAdminDraftPoint(lat, lng) {
    lat = finiteNumber(lat);
    lng = finiteNumber(lng);
    if (!state.adminEdit || lat === null || lng === null) return false;
    state.adminEdit.lat = lat;
    state.adminEdit.lng = lng;
    if (state.adminDraftMarker) {
      state.adminDraftMarker.setLatLng([lat, lng]);
    }
    syncAdminCoordinateFields();
    return true;
  }

  function mountAdminEditLayers() {
    if (!state.map || !state.adminEdit || !root.L) return;
    clearAdminEditLayers();
    var edit = state.adminEdit;
    if (edit.hasOriginal) {
      state.adminOldMarker = root.L.circleMarker(
        [edit.originalLat, edit.originalLng],
        {
          radius: 8,
          color: "#64748b",
          fillColor: "#94a3b8",
          fillOpacity: 0.35,
          opacity: 0.75,
          weight: 2,
          interactive: false
        }
      ).addTo(state.map);
    }
    state.adminDraftMarker = root.L.marker([edit.lat, edit.lng], {
      draggable: true,
      keyboard: true,
      zIndexOffset: 1800,
      icon: root.L.divIcon({
        className: "listing-map-admin-draft-icon",
        html: '<span aria-hidden="true"></span>',
        iconSize: [24, 24],
        iconAnchor: [12, 12]
      })
    }).addTo(state.map);
    state.adminDraftMarker.on("dragend", function (event) {
      var point = event.target.getLatLng();
      updateAdminDraftPoint(point.lat, point.lng);
    });
    state.adminMapClickHandler = function (event) {
      if (!state.adminEdit || !event || !event.latlng) return;
      updateAdminDraftPoint(event.latlng.lat, event.latlng.lng);
    };
    state.map.on("click", state.adminMapClickHandler);
  }

  function adminStateUrl(target) {
    var params = new URLSearchParams();
    if (target.kind === "group") {
      params.set("location_key", target.locationKey);
    } else {
      params.set("listing_id", String(target.listingId));
    }
    return "/admin/api/map-location-overrides?" + params.toString();
  }

  function beginAdminEdit(target) {
    if (!isAdminUser() || !state.map || !target) return;
    var center = state.map.getCenter();
    var draftPoint = adminDraftPoint(target, center);
    state.adminReturnView = state.panelView
      && state.panelView.kind !== "items-loading"
      ? state.panelView
      : { kind: "directory", group: null, payload: null };
    state.adminEditToken += 1;
    var token = state.adminEditToken;
    state.adminEdit = {
      target: target,
      lat: draftPoint.lat,
      lng: draftPoint.lng,
      originalLat: draftPoint.hasOriginal ? draftPoint.lat : null,
      originalLng: draftPoint.hasOriginal ? draftPoint.lng : null,
      hasOriginal: draftPoint.hasOriginal,
      override: null,
      loading: true,
      saving: false,
      error: "",
      form: null
    };
    setPanelView("admin-edit", null, null);
    mountAdminEditLayers();
    fetchAdminJson(adminStateUrl(target), "GET").then(function (payload) {
      if (!state.adminEdit || token !== state.adminEditToken) return;
      state.adminEdit.override = target.kind === "group"
        ? payload.group
        : payload.listing;
      if (state.adminEdit.override && state.adminEdit.override.active) {
        state.adminEdit.lat = Number(state.adminEdit.override.lat);
        state.adminEdit.lng = Number(state.adminEdit.override.lng);
      }
      state.adminEdit.loading = false;
      renderActiveView();
      mountAdminEditLayers();
    }).catch(function (error) {
      if (!state.adminEdit || token !== state.adminEditToken) return;
      state.adminEdit.loading = false;
      state.adminEdit.error = adminErrorMessage(error);
      renderActiveView();
      mountAdminEditLayers();
    });
  }

  function cancelAdminEdit() {
    state.adminEditToken += 1;
    clearAdminEditLayers();
    var returnView = state.adminReturnView || { kind: "directory" };
    state.adminEdit = null;
    state.adminReturnView = null;
    state.panelView = returnView;
    renderActiveView();
  }

  function appendAdminField(form, labelText, input) {
    var field = create("label", "listing-map-admin-field");
    field.appendChild(create("span", "", labelText));
    field.appendChild(input);
    form.appendChild(field);
    return input;
  }

  function adminInput(type, name, value) {
    var input = create("input", "listing-map-admin-input");
    input.type = type;
    input.name = name;
    input.value = value === undefined || value === null ? "" : String(value);
    return input;
  }

  function rememberAdminForm(form) {
    if (!state.adminEdit || !form) return null;
    var values = {
      lat: form.elements.lat && form.elements.lat.value,
      lng: form.elements.lng && form.elements.lng.value,
      coordinateInput: form.elements.coordinate_input
        && form.elements.coordinate_input.value,
      verificationSource: form.elements.verification_source
        && form.elements.verification_source.value,
      note: form.elements.note && form.elements.note.value,
      evidenceUrl: form.elements.evidence_url
        && form.elements.evidence_url.value
    };
    state.adminEdit.form = values;
    return values;
  }

  function refreshAfterAdminEdit(target, wasReset) {
    clearAdminEditLayers();
    state.adminEdit = null;
    state.adminReturnView = null;
    return requestSummary({ preserveViewport: true });
  }

  function submitAdminEdit(form, reset) {
    if (!state.adminEdit || state.adminEdit.saving) return;
    var edit = state.adminEdit;
    var endpoint = adminOverrideEndpoint(edit.target);
    if (!endpoint) return;
    var method = reset ? "DELETE" : "PUT";
    var payload;
    if (reset) {
      payload = edit.target.kind === "group"
        ? { location_key: edit.target.locationKey }
        : {};
    } else {
      var values = rememberAdminForm(form);
      if (values.coordinateInput) {
        var parsed = parseAdminCoordinateInput(values.coordinateInput);
        if (!parsed) {
          edit.error = "Không đọc được tọa độ từ nội dung đã dán.";
          renderActiveView();
          mountAdminEditLayers();
          return;
        }
        values.lat = parsed.lat;
        values.lng = parsed.lng;
        edit.lat = parsed.lat;
        edit.lng = parsed.lng;
      }
      payload = buildAdminOverridePayload(values);
      if (!payload) {
        edit.error = "Hãy nhập đủ tọa độ, nguồn xác minh và ghi chú.";
        renderActiveView();
        mountAdminEditLayers();
        return;
      }
      if (edit.target.kind === "group") {
        payload.location_key = edit.target.locationKey;
      }
    }
    edit.saving = true;
    edit.error = "";
    renderActiveView();
    mountAdminEditLayers();
    fetchAdminJson(endpoint, method, payload).then(function () {
      if (!state.adminEdit) return;
      showMapFeedback(
        reset ? "Đã khôi phục vị trí tự động." : "Đã cập nhật vị trí.",
        "success"
      );
      return refreshAfterAdminEdit(edit.target, reset);
    }).catch(function (error) {
      if (!state.adminEdit) return;
      state.adminEdit.saving = false;
      state.adminEdit.error = adminErrorMessage(error);
      renderActiveView();
      mountAdminEditLayers();
    });
  }

  function renderAdminEditorInto(target) {
    if (!target || !state.adminEdit) return;
    cancelDirectoryRender();
    clearElement(target);
    var edit = state.adminEdit;
    var model = adminEditorModel(edit.target, edit.override);
    var shell = create("div", "listing-map-admin-editor");
    if (isMobileSheet(target)) appendSheetHandle(shell);
    var back = create("button", "listing-map-back", "← Quay lại");
    back.type = "button";
    back.addEventListener("click", cancelAdminEdit);
    shell.appendChild(back);
    shell.appendChild(create("h3", "", model.heading));
    shell.appendChild(create("p", "listing-map-admin-target", model.targetLabel));
    if (edit.loading) {
      shell.appendChild(create("p", "listing-map-admin-help", "Đang tải trạng thái vị trí..."));
      target.appendChild(shell);
      return;
    }
    if (edit.override && edit.override.active) {
      shell.appendChild(create("span", "listing-map-admin-badge", "Đã sửa thủ công"));
    }
    var form = create("form", "listing-map-admin-form");
    form.noValidate = true;
    var coordinateInput = adminInput(
      "text",
      "coordinate_input",
      edit.form ? edit.form.coordinateInput : ""
    );
    coordinateInput.placeholder = "11.052345,106.666789 hoặc link Google Maps";
    appendAdminField(form, "Tọa độ hoặc link Google Maps", coordinateInput);
    var coordinateGrid = create("div", "listing-map-admin-coordinate-grid");
    var latInput = adminInput("number", "lat", edit.lat.toFixed(7));
    latInput.step = "0.0000001";
    latInput.dataset.mapAdminLat = "true";
    var lngInput = adminInput("number", "lng", edit.lng.toFixed(7));
    lngInput.step = "0.0000001";
    lngInput.dataset.mapAdminLng = "true";
    appendAdminField(coordinateGrid, "Vĩ độ", latInput);
    appendAdminField(coordinateGrid, "Kinh độ", lngInput);
    form.appendChild(coordinateGrid);
    form.appendChild(create(
      "p",
      "listing-map-admin-help",
      "Kéo marker tím hoặc chấm trực tiếp lên bản đồ để đổi vị trí."
    ));
    var source = create("select", "listing-map-admin-input");
    source.name = "verification_source";
    [
      ["", "Chọn nguồn xác minh"],
      ["seller_confirmed", "Môi giới/chủ đất xác nhận"],
      ["site_visit", "Khảo sát thực tế"],
      ["google_maps", "Google Maps"],
      ["document", "Giấy tờ"],
      ["other", "Khác"]
    ].forEach(function (entry) {
      var option = create("option", "", entry[1]);
      option.value = entry[0];
      source.appendChild(option);
    });
    source.value = edit.form
      ? edit.form.verificationSource
      : String((edit.override && edit.override.verification_source) || "");
    appendAdminField(form, "Nguồn xác minh", source);
    var note = create("textarea", "listing-map-admin-input");
    note.name = "note";
    note.maxLength = 500;
    note.rows = 3;
    note.value = edit.form
      ? edit.form.note
      : String((edit.override && edit.override.note) || "");
    appendAdminField(form, "Ghi chú xác minh", note);
    var evidence = adminInput(
      "url",
      "evidence_url",
      edit.form
        ? edit.form.evidenceUrl
        : String((edit.override && edit.override.evidence_url) || "")
    );
    evidence.placeholder = "https://... (không bắt buộc)";
    appendAdminField(form, "Link bằng chứng", evidence);
    if (edit.error) {
      var error = create("p", "listing-map-admin-error", edit.error);
      error.setAttribute("role", "alert");
      form.appendChild(error);
    }
    var actions = create("div", "listing-map-admin-actions");
    var save = create("button", "listing-map-admin-save", edit.saving ? "Đang lưu..." : model.saveLabel);
    save.type = "submit";
    save.disabled = edit.saving;
    actions.appendChild(save);
    if (model.canReset) {
      var reset = create("button", "listing-map-admin-reset", "Khôi phục tự động");
      reset.type = "button";
      reset.disabled = edit.saving;
      reset.addEventListener("click", function () {
        if (root.confirm("Khôi phục vị trí tự động cho mục này?")) {
          submitAdminEdit(form, true);
        }
      });
      actions.appendChild(reset);
    }
    form.appendChild(actions);
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      submitAdminEdit(form, false);
    });
    coordinateInput.addEventListener("change", function () {
      if (!coordinateInput.value.trim()) return;
      var parsed = parseAdminCoordinateInput(coordinateInput.value);
      if (parsed) updateAdminDraftPoint(parsed.lat, parsed.lng);
    });
    [latInput, lngInput].forEach(function (input) {
      input.addEventListener("change", function () {
        updateAdminDraftPoint(latInput.value, lngInput.value);
      });
    });
    shell.appendChild(form);
    target.appendChild(shell);
    if (isMobileSheet(target)) target.scrollTop = 0;
  }

  function groupButton(group) {
    var copy = precisionCopy(group.precision);
    var button = create("button", "listing-map-group-button");
    button.type = "button";
    button.setAttribute(
      "aria-label",
      copy.badge + ": " + group.label + ", "
        + safeCount(group.listing_count) + " tin"
    );
    var header = create("span", "listing-map-group-button-head");
    header.appendChild(create("strong", "", group.label || copy.badge));
    if (isAdminUser() && group.manual_override) {
      header.appendChild(create(
        "span",
        "listing-map-admin-badge",
        "Đã sửa thủ công"
      ));
    }
    header.appendChild(create(
      "span",
      "listing-map-count-badge",
      safeCount(group.listing_count)
    ));
    button.appendChild(header);
    button.appendChild(create("small", "", copy.badge));
    button.addEventListener("click", function () {
      selectGroup(group);
    });
    return button;
  }

  function isMobileSheet(target) {
    return Boolean(target && target.id === "listingMapMobileSheet");
  }

  function setMobileSheetExpanded(expanded) {
    var model = mobileSheetModel(
      expanded,
      state.panelView && state.panelView.kind
    );
    var sheet = element("listingMapMobileSheet");
    state.sheetExpanded = model.expanded;
    if (!sheet) return;
    sheet.classList.toggle("is-expanded", model.expanded);
    sheet.dataset.state = model.state;
    Array.prototype.forEach.call(
      sheet.querySelectorAll("[data-listing-map-sheet-toggle]"),
      function (toggle) {
        toggle.setAttribute("aria-expanded", model.ariaExpanded);
        toggle.textContent = model.label;
      }
    );
  }

  function appendSheetHandle(shell) {
    var handle = create("div", "listing-map-sheet-handle");
    handle.setAttribute("aria-hidden", "true");
    shell.appendChild(handle);
  }

  function createSheetToggle() {
    var model = mobileSheetModel(
      state.sheetExpanded,
      state.panelView && state.panelView.kind
    );
    var toggle = create(
      "button",
      "listing-map-sheet-toggle",
      model.label
    );
    toggle.type = "button";
    toggle.dataset.listingMapSheetToggle = "true";
    toggle.setAttribute("aria-expanded", model.ariaExpanded);
    toggle.addEventListener("click", function () {
      setMobileSheetExpanded(!state.sheetExpanded);
    });
    return toggle;
  }

  function createSelectedGroupBackButton() {
    var button = create(
      "button",
      "listing-map-back",
      selectedSheetActionModel("items").backLabel
    );
    button.type = "button";
    button.addEventListener("click", function () {
      state.selectedGroup = null;
      setPanelView("directory");
    });
    return button;
  }

  function appendSelectedSheetHeader(shell, back) {
    appendSheetHandle(shell);
    var actions = create("div", "listing-map-sheet-actions");
    actions.appendChild(back);
    actions.appendChild(createSheetToggle());
    shell.appendChild(actions);
  }

  function panelCloseButton() {
    var button=create('button','listing-map-panel-close','×');button.type='button';button.setAttribute('aria-label','Ẩn danh sách tin trên bản đồ');
    button.addEventListener('click',function(){setGroupPanelOpen(false);setMobileSheetExpanded(false);});return button;
  }

  function appendPanelTabs(shell, viewKind) {
    var model = panelTabModel(viewKind);
    var header = create("div", "listing-map-panel-heading");
    var titleWrap = create("div", "listing-map-panel-title");
    titleWrap.appendChild(create("h3", "", model.active === 'recent'
      ? (state.browseViewport ? 'Tin mới trong vùng nhìn' : 'Tin theo bộ lọc') : model.title));
    if (model.active === "recent") {
      var unmapped = safeCount(
        state.summary && state.summary.summary
          && state.summary.summary.unmapped_count
      );
      if (unmapped > 0) {
        titleWrap.appendChild(create(
          "span",
          "listing-map-unmapped-note",
          unmapped + " tin chưa đủ vị trí"
        ));
      }
    }
    if(state.groupPanelOpen)titleWrap.appendChild(panelCloseButton());
    header.appendChild(titleWrap);
    var tabs = create("div", "listing-map-panel-tabs");
    tabs.setAttribute("role", "tablist");
    tabs.setAttribute("aria-label", "Chế độ xem danh sách trên bản đồ");
    var recent = create("button", "", "Mới nhất");
    recent.type = "button";
    recent.setAttribute("role", "tab");
    recent.setAttribute("aria-pressed", model.recentPressed);
    recent.classList.toggle("is-active", model.active === "recent");
    recent.addEventListener("click", showRecent);
    var locations = create("button", "", "Theo vị trí");
    locations.type = "button";
    locations.setAttribute("role", "tab");
    locations.setAttribute("aria-pressed", model.locationsPressed);
    locations.classList.toggle("is-active", model.active === "locations");
    locations.addEventListener("click", showLocations);
    tabs.appendChild(recent);
    tabs.appendChild(locations);
    header.appendChild(tabs);
    shell.appendChild(header);
  }

  function renderRecentInto(target, payload) {
    if (!target) return;
    cancelDirectoryRender();
    clearElement(target);
    var shell = create("div", "listing-map-recent");
    if (isMobileSheet(target)) {
      appendSheetHandle(shell);
      shell.appendChild(createSheetToggle());
    }
    appendPanelTabs(shell, "recent");
    var list = create("div", "listing-map-item-list listing-map-recent-list");
    var sourceItems = state.snapshot && state.snapshot.mode === "all"
      ? (payload.listings || [])
      : (payload.signals || []);
    sourceItems.map(recentItemModel).forEach(function (item) {
      var card = create("button", "listing-map-item-card listing-map-recent-card");
      card.type = "button";
      if (item.thumbnail) {
        var image = create("img", "listing-map-item-thumb");
        image.src = item.thumbnail;
        image.alt = "";
        image.loading = "lazy";
        image.addEventListener('error', function () { image.remove(); });
        card.appendChild(image);
      }
      var content = create("span", "listing-map-item-content");
      var priceLine = create("span", "listing-map-recent-price");
      priceLine.appendChild(create(
        "strong",
        "",
        item.price_ty ? item.price_ty + " tỷ" : "Chưa rõ giá"
      ));
      if (item.area_m2) {
        priceLine.appendChild(create("span", "", item.area_m2 + " m²"));
      }
      if (item.mos_pct) {
        priceLine.appendChild(create(
          "span",
          "listing-map-item-mos",
          "MOS " + Number(item.mos_pct).toFixed(1) + "%"
        ));
      }
      content.appendChild(priceLine);
      content.appendChild(create(
        "span",
        "listing-map-item-meta",
        [item.ward, item.road_name].filter(Boolean).join(" · ")
          || item.title
      ));
      content.appendChild(create("small", "", cardDateText(item)));
      card.appendChild(content);
      card.addEventListener("click", function () { openItem(item); });
      list.appendChild(card);
    });
    if (!list.childNodes.length) {
      list.appendChild(create(
        "p",
        "listing-map-empty",
        state.browseViewport ? 'Chưa có tin đủ vị trí trong vùng nhìn. Thử kéo hoặc thu nhỏ bản đồ.' : 'Chưa có tin đủ vị trí phù hợp với bộ lọc hiện tại.'
      ));
    }
    shell.appendChild(list);
    target.appendChild(shell);
  }

  function renderRecentLoadingInto(target) {
    if (!target) return;
    clearElement(target);
    var shell = create("div", "listing-map-recent listing-map-recent-loading");
    if (isMobileSheet(target)) {
      appendSheetHandle(shell);
      shell.appendChild(createSheetToggle());
    }
    appendPanelTabs(shell, "recent-loading");
    for (var index = 0; index < 4; index += 1) {
      shell.appendChild(create("div", "listing-map-recent-skeleton"));
    }
    target.appendChild(shell);
  }

  function renderRecentErrorInto(target) {
    if (!target) return;
    clearElement(target);
    var shell = create("div", "listing-map-recent");
    if (isMobileSheet(target)) appendSheetHandle(shell);
    appendPanelTabs(shell, "recent-error");
    var error = create("div", "listing-map-error");
    error.appendChild(create("strong", "", "Không tải được deal mới nhất."));
    var retry = create("button", "listing-map-retry", "Thử lại");
    retry.type = "button";
    retry.addEventListener("click", requestRecent);
    error.appendChild(retry);
    shell.appendChild(error);
    target.appendChild(shell);
  }

  function renderGroupDirectoryInto(target, payload) {
    if (!target) return;
    var summary = payload.summary || {};
    cancelDirectoryRender();
    clearElement(target);
    var shell = create("div", "listing-map-directory");
    if (isMobileSheet(target)) {
      appendSheetHandle(shell);
      shell.appendChild(createSheetToggle());
    }
    appendPanelTabs(shell, "directory");
    var stats = create("div", "listing-map-summary-grid");
    [
      ["Đã định vị", safeCount(summary.mapped)],
      ["Chưa định vị", safeCount(summary.unmapped_count)],
      ["Theo đường", safeCount(summary.road_count)],
      ["Theo khu vực", safeCount(summary.landmark_count)],
      ["Theo phường", safeCount(summary.ward_count)]
    ].forEach(function (entry) {
      var card = create("div", "listing-map-summary-card");
      card.appendChild(create("span", "", entry[0]));
      card.appendChild(create("strong", "", entry[1]));
      stats.appendChild(card);
    });
    shell.appendChild(stats);
    if (isAdminUser()) {
      var adminLookup = create("form", "listing-map-admin-id-lookup");
      var listingIdInput = adminInput("number", "listing_id", "");
      listingIdInput.min = "1";
      listingIdInput.placeholder = "Mã tin, ví dụ 63565";
      listingIdInput.setAttribute("aria-label", "Mã tin cần cập nhật vị trí");
      var lookupButton = create(
        "button",
        "listing-map-admin-lookup-button",
        "Cập nhật theo mã tin"
      );
      lookupButton.type = "submit";
      adminLookup.appendChild(listingIdInput);
      adminLookup.appendChild(lookupButton);
      adminLookup.addEventListener("submit", function (event) {
        event.preventDefault();
        var listingId = validListingId({ id: listingIdInput.value });
        if (!listingId) {
          listingIdInput.setCustomValidity("Hãy nhập mã tin hợp lệ.");
          listingIdInput.reportValidity();
          return;
        }
        listingIdInput.setCustomValidity("");
        beginAdminEdit({
          kind: "listing",
          listingId: listingId,
          label: "",
          lat: null,
          lng: null
        });
      });
      shell.appendChild(adminLookup);
    }
    var heading = create(
      "h3",
      "listing-map-directory-title",
      "Chọn một vị trí để xem tin"
    );
    shell.appendChild(heading);
    var list = create("div", "listing-map-group-list");
    var model = panelRenderModel(
      isMobileViewport(),
      payload.locations || [],
      state.directoryVisibleCount
    );
    if (model.groups.length) {
      appendDirectoryGroups(list, model.groups);
    } else {
      list.appendChild(create(
        "p",
        "listing-map-empty",
        "Bộ lọc hiện tại chưa có lô đất xác định được vị trí."
      ));
    }
    shell.appendChild(list);
    if (model.remaining > 0) {
      var more = create(
        "button",
        "listing-map-show-more",
        "Xem thêm " + model.remaining + " vị trí"
      );
      more.type = "button";
      more.addEventListener("click", function () {
        var scrollTop = target.scrollTop;
        state.directoryVisibleCount = model.nextVisible;
        renderActiveView();
        var nextTarget = activePanel();
        if (nextTarget) nextTarget.scrollTop = scrollTop;
      });
      shell.appendChild(more);
    }
    target.appendChild(shell);
  }

  function makeTooltip(group) {
    var wrapper = create("div", "listing-map-tooltip");
    wrapper.appendChild(create(
      "strong",
      "",
      group.label || precisionCopy(group.precision).badge
    ));
    wrapper.appendChild(create(
      "span",
      "",
      precisionCopy(group.precision).badge + " · "
        + safeCount(group.listing_count) + " tin"
        + (group.favorite_count ? " · " + group.favorite_count + " tin đã lưu" : "")
    ));
    return wrapper;
  }

  function cancelMarkerRender() {
    state.markerGeneration += 1;
    if (state.markerFrameId !== null) {
      if (typeof root.cancelAnimationFrame === "function") {
        root.cancelAnimationFrame(state.markerFrameId);
      } else {
        root.clearTimeout(state.markerFrameId);
      }
    }
    state.markerFrameId = null;
    state.markerRenderCount = 0;
  }

  function cancelMarkerLabelRefresh() {
    if (state.markerLabelFrameId !== null) {
      if (typeof root.cancelAnimationFrame === "function") {
        root.cancelAnimationFrame(state.markerLabelFrameId);
      } else {
        root.clearTimeout(state.markerLabelFrameId);
      }
    }
    state.markerLabelFrameId = null;
  }

  function clearMarkerLabels() {
    cancelMarkerLabelRefresh();
    if (state.markerLabelLayer) state.markerLabelLayer.clearLayers();
    state.markerLabelsByGroup.clear();
    state.markerLabelZoom = null;
  }

  function scheduleMarkerBatch(callback) {
    if (typeof root.requestAnimationFrame === "function") {
      state.markerFrameId = root.requestAnimationFrame(callback);
      return;
    }
    state.markerFrameId = root.setTimeout(callback, 0);
  }

  function markerLabelHtml(model) {
    if (model.kind === "count") {
      return '<span class="listing-map-marker-label-count-text">'
        + model.line1 + "</span>";
    }
    return (
      '<span class="listing-map-marker-label-main">' + model.line1 + '</span>'
      + '<span class="listing-map-marker-label-sub">' + model.line2 + '</span>'
    );
  }

  function refreshMarkerLabels() {
    if (!state.listingsVisible || !state.map || !state.markerLabelLayer || !root.L) return;
    var zoom = state.map.getZoom();
    if (zoom !== state.markerLabelZoom) {
      clearMarkerLabels();
      state.markerLabelZoom = zoom;
    }
    var visible = new Set();

    var occupied = [];
    var size = typeof state.map.getSize === "function"
      ? state.map.getSize()
      : { x: 0, y: 0 };
    var candidates = state.markerLabelGroups.map(function (group) {
      return { group: group, model: markerLabelModel(group, zoom) };
    }).filter(function (candidate) {
      return candidate.model.visible;
    }).sort(function (left, right) {
      return left.model.priority - right.model.priority;
    });
    candidates.forEach(function (candidate) {
      var group = candidate.group;
      var model = candidate.model;
      var lat = Number(group.lat);
      var lng = Number(group.lng);
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) return;
      var point = state.map.latLngToContainerPoint([lat, lng]);
      var rect = markerLabelRect(point, model);
      if (
        size.x
        && (
          rect.right < -model.width
          || rect.left > size.x + model.width
          || rect.bottom < -model.height
          || rect.top > size.y + model.height
        )
      ) {
        return;
      }
      if (labelRectCollides(rect, occupied, MARKER_LABEL_COLLISION_GAP)) {
        return;
      }
      occupied.push(rect);
      visible.add(group);
      if (state.markerLabelsByGroup.has(group)) return;
      var labelMarker = root.L.marker([lat, lng], {
        interactive: true,
        keyboard: false,
        bubblingMouseEvents: false,
        zIndexOffset: 1000,
        icon: root.L.divIcon({
          className: markerLabelClassName(group, model),
          html: markerLabelHtml(model),
          iconSize: [model.width, model.height],
          iconAnchor: [model.width / 2, model.anchorY]
        })
      });
      labelMarker.on("click", function () {
        selectGroup(group);
      });
      labelMarker.addTo(state.markerLabelLayer);
      state.markerLabelsByGroup.set(group, labelMarker);
    });
    state.markerLabelsByGroup.forEach(function (marker, group) {
      if (visible.has(group)) return;
      state.markerLabelLayer.removeLayer(marker);
      state.markerLabelsByGroup.delete(group);
    });
  }

  function scheduleMarkerLabelRefresh() {
    if (!state.open || !state.listingsVisible || !state.map || !state.markerLabelLayer) return;
    cancelMarkerLabelRefresh();
    var callback = function () {
      state.markerLabelFrameId = null;
      refreshMarkerLabels();
    };
    if (typeof root.requestAnimationFrame === "function") {
      state.markerLabelFrameId = root.requestAnimationFrame(callback);
      return;
    }
    state.markerLabelFrameId = root.setTimeout(callback, 0);
  }

  function addMarker(group) {
    var lat = Number(group.lat);
    var lng = Number(group.lng);
    if (group.favorite_count > 0) {
      var title = group.label + ' · ' + group.favorite_count + ' tin đã lưu';
      var heart = root.L.marker([lat, lng], {
        icon: root.L.divIcon({className:'listing-map-favorite-pin', html:'♥', iconSize:[24,24], iconAnchor:[12,12]}),
        title: title, alt: title, bubblingMouseEvents: false
      });
      heart.on('add', function () { heart.getElement().setAttribute('aria-label', title); });
      heart.on('click', function () { selectGroup(group); });
      heart.bindTooltip(function () { return makeTooltip(group); });
      heart.addTo(state.markerLayer);
      return;
    }
    var marker = root.L.circleMarker(
      [lat, lng],
      Object.assign(markerStyle(group.precision, state.map.getZoom()), {
        renderer: state.markerRenderer, pane: 'markerPane', bubblingMouseEvents: false
      })
    );
    marker._radarPrecision = group.precision;
    marker.bindTooltip(function () { return makeTooltip(group); });
    marker.on("click", function () {
      selectGroup(group);
    });
    marker.on("add", function () {
      var markerElement = marker.getElement();
      if (!markerElement) return;
      markerElement.setAttribute("tabindex", "0");
      markerElement.setAttribute("role", "button");
      markerElement.setAttribute(
        "aria-label",
        precisionCopy(group.precision).badge + ", "
          + safeCount(group.listing_count) + " tin"
      );
      markerElement.addEventListener("keydown", function (event) {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          selectGroup(group);
        }
      });
    });
    marker.addTo(state.markerLayer);
  }

  function setSummaryStatus(payload) {
    var summary = (payload && payload.summary) || {};
    if (payload && payload.viewport) {
      setStatus(safeCount(summary.mapped) + (state.browseViewport ? ' tin trong vùng nhìn' : ' tin theo bộ lọc') + ' · ' + (payload.locations || []).length + ' vị trí'
        + (payload.truncated ? '. Đang giới hạn 1.000 vị trí; phóng to để xem chi tiết.' : '.'), false);
      return;
    }
    setStatus(
      "Đã định vị " + safeCount(summary.mapped) + "/"
        + safeCount(summary.total) + " tin; "
        + safeCount(summary.unmapped_count) + " tin chưa đủ vị trí.",
      false
    );
  }

  function renderMarkerBatch(context) {
    if (!canContinueMarkerRender(
      state.open,
      context.generation,
      state.markerGeneration,
      Boolean(state.markerLayer)
    )) return;

    var batch = nextBatch(
      context.groups.length,
      context.index,
      MARKER_BATCH_SIZE
    );
    for (; context.index < batch.end; context.index += 1) {
      addMarker(context.groups[context.index]);
    }
    state.markerRenderCount = context.index;

    if (!batch.done) {
      setStatus(
        "Đang hiển thị " + context.index + "/"
          + context.groups.length + " vị trí...",
        true
      );
      scheduleMarkerBatch(function () {
        renderMarkerBatch(context);
      });
      return;
    }
    state.markerFrameId = null;
    setSummaryStatus(state.summary);
    scheduleMarkerLabelRefresh();
  }

  function renderMarkers(payload, options) {
    options = options || {};
    if (!state.listingsVisible || !state.map || !state.markerLayer) return;
    cancelMarkerRender();
    state.markerLayer.clearLayers();
    clearMarkerLabels();
    var bounds = [];
    var groups = (payload.locations || []).filter(function (group) {
      var lat = Number(group.lat);
      var lng = Number(group.lng);
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) return false;
      bounds.push([lat, lng]);
      return true;
    });
    state.markerLabelGroups = groups.slice();
    if (bounds.length && !options.preserveViewport) {
      state.map.fitBounds(bounds, {
        padding: [38, 38],
        maxZoom: 16,
        animate: false
      });
      state.map.setZoom(closerInitialZoom(state.map.getZoom()), {
        animate: false
      });
    } else if (!bounds.length && !options.preserveViewport) {
      state.map.setView([11.02, 106.63], 11);
    }
    var context = {
      generation: state.markerGeneration,
      groups: groups,
      index: 0
    };
    renderMarkerBatch(context);
  }

  function validListingId(item) {
    var id = Number(item && item.id);
    return Number.isInteger(id) && id > 0 ? id : null;
  }

  function itemModalProxy(targetRoot, item) {
    var win = targetRoot || root;
    var doc = win && win.document;
    if (!doc || typeof doc.createElement !== "function") return null;
    var proxy = doc.createElement("button");
    proxy.dataset.id = String(item.id || "");
    proxy.dataset.title = String(item.title || "");
    proxy.dataset.primary = String(item.thumbnail || "");
    proxy.dataset.price = String(item.price_ty || "");
    proxy.dataset.area = String(item.area_m2 || "");
    proxy.dataset.ward = String(item.ward || "");
    proxy.dataset.road = String(item.road_name || "");
    proxy.dataset.ptype = String(item.prop_type || "");
    proxy.dataset.propLabel = String(item.prop_type_label || "");
    proxy.dataset.mos = String(item.mos_pct || 0);
    proxy.dataset.mosPctDisplay = String(item.mos_pct || 0);
    proxy.dataset.source = String(item.source || "");
    proxy.dataset.time = String(item.days_ago || "");
    proxy.dataset.cardDateReason = String(item.card_date_reason || "posted");
    return proxy;
  }

  function isSingleListingGroup(group) {
    return Boolean(group) && safeCount(group.listing_count) === 1;
  }

  function singleGroupItem(group, payload) {
    if (!isSingleListingGroup(group)) return null;
    var items = payload && Array.isArray(payload.items) ? payload.items : [];
    if (items.length !== 1 || !validListingId(items[0])) return null;
    return items[0];
  }

  function groupSelectionOutcome(group, payload) {
    var directItem = singleGroupItem(group, payload);
    if (directItem) return { kind: "preview", item: directItem };
    if (isSingleListingGroup(group) && (!payload
      || !Array.isArray(payload.items) || payload.items.length === 0)) {
      return { kind: "items-error", item: null };
    }
    return { kind: "items", item: null };
  }

  function adminGroupSelectionOutcome(group, adminEditMode, payload) {
    return adminEditTargetKind(group, adminEditMode) === "listing"
      ? "listing-editor" : groupSelectionOutcome(group, payload).kind;
  }

  function openListingFromMap(targetRoot, item) {
    var win = targetRoot || root;
    if (!validListingId(item) || !win || typeof win.openListingModal !== "function") {
      return false;
    }
    var proxy = itemModalProxy(win, item);
    if (!proxy) return false;
    win.openListingModal(proxy);
    return true;
  }

  function previewRows(item) {
    function positive(value) {
      var number = Number(value);
      return Number.isFinite(number) && number > 0 ? number : null;
    }
    function format(value) {
      return value.toLocaleString("vi-VN", { maximumFractionDigits: 2 });
    }
    var area = positive(item.area_m2);
    var frontage = positive(item.frontage_m);
    var depth = positive(item.depth_m);
    var thoCu = positive(item.tho_cu_m2);
    var ratio = positive(item.tho_cu_ratio);
    var noThoCu = [item.tho_cu_m2, item.tho_cu_ratio].some(function (value) {
      return value !== null && value !== undefined && value !== ""
        && Number(value) === 0;
    });
    var fair = positive(item.fair_ppm2);
    var price = positive(item.price_ty);
    var areaText = area ? format(area) + " m²" : "Chưa rõ";
    if (frontage && depth) {
      areaText += " · " + format(frontage) + " × " + format(depth) + " m";
    }
    var mos = Number(item.mos_pct);
    return [
      ["Giá rao", price ? format(price) + " tỷ" : "Chưa rõ"],
      ["Diện tích", areaText],
      ["Thổ cư", item.tho_cu_label || (thoCu ? format(thoCu) + " m²"
        : (ratio ? format(ratio * 100) + "%" : (noThoCu ? "0 m²" : "Chưa rõ")))],
      ["Vị trí", [item.ward, item.road_name].filter(Boolean).join(" · ") || "Chưa rõ"],
      ["Loại hình", item.prop_type_label || "Chưa rõ"],
      ["Định giá", fair && area ? format(fair * area / 1000) + " tỷ"
        : (fair ? format(fair) + " triệu/m²" : "Chưa có")],
      ["Biên an toàn", fair && Number.isFinite(mos) ? format(mos) + "%" : "Chưa có"]
    ];
  }

  function previewModel(item) {
    var rows = previewRows(item);
    var area = Number(item.area_m2);
    var frontage = Number(item.frontage_m);
    var depth = Number(item.depth_m);
    var areaChip = Number.isFinite(area) && area > 0 ? rows[1][1] : "";
    if (Number.isFinite(frontage) && frontage > 0
        && Number.isFinite(depth) && depth > 0) {
      var format = function (value) {
        return value.toLocaleString("vi-VN", { maximumFractionDigits: 2 });
      };
      areaChip = format(frontage) + "×" + format(depth)
        + (areaChip ? " (" + format(area) + " m²)" : "");
    }
    var thoCu = rows[2][1];
    var chips = [
      ["ward", item.ward],
      ["area", areaChip],
      ["road", item.road_name],
      ["type", item.prop_type_label],
      ["tho-cu", thoCu === "Chưa rõ" ? ""
        : (/^TC(?:\s|$)/i.test(thoCu) ? thoCu : "TC " + thoCu)]
    ].filter(function (chip) { return chip[1]; }).map(function (chip) {
      return { kind: chip[0], text: chip[1] };
    });
    return {
      price: rows[0][1],
      valuation: rows[5][1],
      safety: rows[6][1],
      chips: chips
    };
  }

  function closePreview(restoreFocus) {
    var preview = state.preview;
    state.preview = null;
    if (state.workspace) state.workspace.classList.remove("has-preview");
    if (preview && state.map) state.map.closePopup(preview);
    if (restoreFocus && state.previewFocus && state.previewFocus.isConnected) {
      state.previewFocus.focus();
    }
    state.previewFocus = null;
  }

  function previewGallery(item, dismiss) {
    var media = create("div", "listing-map-preview-media");
    var photo = create("img", "listing-map-preview-photo");
    photo.alt = "Ảnh tin rao";
    photo.decoding = "async";
    var empty = create("span", "listing-map-preview-empty", "Chưa có ảnh");
    var actions = create("div", "listing-map-preview-actions");
    if (root.favoriteButtonHtml) {
      actions.innerHTML = root.favoriteButtonHtml(item.id);
      actions.firstElementChild.setAttribute("aria-label", "Yêu thích tin rao");
    }
    actions.appendChild(dismiss);
    var index = 0;
    var images = item.thumbnail ? [item.thumbnail] : [];
    var count = create("span", "listing-map-photo-count");
    count.setAttribute("aria-live", "polite");
    function step(delta) {
      if (images.length > 1) {
        index = (index + delta + images.length) % images.length;
        draw();
      }
    }
    function arrow(delta, label, symbol) {
      var btn = create("button", "listing-map-photo-arrow", symbol);
      btn.type = "button";
      btn.setAttribute("aria-label", label);
      btn.addEventListener("click", function () { step(delta); });
      return btn;
    }
    var prev = arrow(-1, "Ảnh trước", "‹");
    var next = arrow(1, "Ảnh tiếp theo", "›");
    function draw() {
      var src = images[index];
      if (src && photo.getAttribute("src") !== src) photo.src = src;
      photo.hidden = !src;
      empty.hidden = !!src;
      media.classList.toggle("has-photo", !!src);
      prev.hidden = next.hidden = count.hidden = images.length < 2;
      count.textContent = (index + 1) + " / " + images.length;
    }
    photo.addEventListener("error", function () {
      images.splice(index, 1);
      index = Math.max(0, Math.min(index, images.length - 1));
      draw();
    });
    var start;
    photo.addEventListener("touchstart", function (e) {
      start = e.touches.length === 1 ? e.touches[0] : null;
    }, {passive: true});
    photo.addEventListener("touchend", function (e) {
      if (!start) return;
      var dx = e.changedTouches[0].clientX - start.clientX;
      var dy = e.changedTouches[0].clientY - start.clientY;
      if (Math.abs(dx) > 35 && Math.abs(dx) > Math.abs(dy)) step(dx < 0 ? 1 : -1);
      start = null;
    }, {passive: true});
    media.addEventListener("keydown", function (e) {
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      e.preventDefault();
      e.stopPropagation();
      step(e.key === "ArrowRight" ? 1 : -1);
    });
    media.append(photo, empty, actions, prev, next, count);
    draw();
    var controller = new AbortController();
    return {
      element: media,
      close: function () { controller.abort(); },
      load: function (popup) {
        fetch("/api/listing/" + item.id + "?fields=images", {signal: controller.signal})
          .then(function (r) { return r.ok ? r.json() : null; })
          .then(function (data) {
            if (state.preview !== popup || !data || !Array.isArray(data.imgs)) return;
            var album = Array.from(new Set(data.imgs.filter(Boolean)));
            if (!album.length) return;
            var first = album[0].split("?")[0].split("/").pop().replace(/\.[^.]+$/, "");
            if (images.length && item.thumbnail.split("?")[0].endsWith("/thumbs/" + first + ".webp")) {
              album[0] = item.thumbnail;
            }
            images = album;
            draw();
            popup.update();
          }).catch(function () { /* Keep the thumbnail when the album is unavailable. */ });
      }
    };
  }

  function openPreview(item, group) {
    if (!validListingId(item) || !state.map) return false;
    closePreview();
    state.previewFocus = root.document.activeElement;
    var preview = create("section", "listing-map-preview");
    preview.setAttribute("aria-label", "Thông tin nhanh tin rao");
    var header = create("div", "listing-map-preview-header");
    var title = create("button", "listing-map-preview-title", item.title || "Tin rao");
    title.type = "button";
    title.addEventListener("click", function () {
      if (openListingFromMap(root, item)) closePreview();
    });
    header.appendChild(title);
    var dismiss = create("button", "listing-map-preview-close", "×");
    dismiss.type = "button";
    dismiss.setAttribute("aria-label", "Đóng thông tin nhanh");
    dismiss.addEventListener("click", function () { closePreview(true); });
    var gallery = previewGallery(item, dismiss);
    preview.appendChild(gallery.element);
    preview.appendChild(header);
    var model = previewModel(item);
    var prices = create("div", "listing-map-preview-prices");
    [
      ["Giá rao", model.price, "price"],
      ["Định giá", model.valuation, "valuation"],
      ["Biên an toàn", model.safety, "safety"]
    ]
      .forEach(function (entry) {
        var card = create("div", "listing-map-preview-price listing-map-preview-price-" + entry[2]);
        card.appendChild(create("span", "listing-map-preview-price-label", entry[0]));
        card.appendChild(create("strong", "listing-map-preview-price-value", entry[1]));
        prices.appendChild(card);
      });
    preview.appendChild(prices);
    var chips = create("div", "listing-map-preview-chips");
    model.chips.forEach(function (chip) {
      chips.appendChild(create("span", "listing-map-preview-chip listing-map-preview-chip-" + chip.kind, chip.text));
    });
    preview.appendChild(chips);
    var precision = precisionCopy(group.precision);
    var location = create("div", "listing-map-preview-location");
    location.appendChild(create("strong", "", precision.badge));
    location.appendChild(create("p", "", precision.detail));
    if (root.RADAR_PARCEL_PILOT && root.RadarPlanningParcels && state.disposePlanningOverlay) {
      var check = create("button", "listing-map-check-location", "Kiểm tra vị trí");
      check.type = "button";
      check.addEventListener("click", function () {
        closePreview();
        state.map.fire("planning:check-location", { precision: precision, exact: group.precision === "exact" });
      });
      location.appendChild(check);
    }
    preview.appendChild(location);
    var popup = root.L.popup({
      closeButton: false,
      className: "listing-map-preview-popup",
      // Leave room for the floating area selector and base-layer control.
      autoPanPaddingTopLeft: [5, 90],
      autoPanPaddingBottomRight: [state.map.getSize().x >= 480 ? 116 : 5, 12],
      maxWidth: 340,
      autoPan: true
    }).setLatLng([Number(group.lat), Number(group.lng)]).setContent(preview);
    popup.on("remove", function () {
      gallery.close();
      if (state.preview === popup) closePreview(true);
    });
    state.preview = popup;
    state.workspace.classList.add("has-preview");
    popup.openOn(state.map);
    gallery.load(popup);
    if (root.RadarFavorites) root.RadarFavorites.load();
    title.focus({ preventScroll: true });
    return true;
  }

  function openItem(item) {
    closePreview();
    setMapTask('group-items',false);
    itemSequence += 1;
    if (state.itemController) state.itemController.abort();
    return openListingFromMap(root, item);
  }

  function renderItemsInto(target, group, payload) {
    if (!target) return;
    cancelDirectoryRender();
    clearElement(target);
    var shell = create("div", "listing-map-items");
    var back = createSelectedGroupBackButton();
    if (isMobileSheet(target)) {
      appendSelectedSheetHeader(shell, back);
    } else {
      shell.appendChild(back);
    }
    appendPanelTabs(shell, "items");
    shell.appendChild(create("h3", "", group.label));
    shell.appendChild(create(
      "p",
      "listing-map-precision-copy",
      precisionCopy(group.precision).badge + ". "
        + precisionCopy(group.precision).detail
    ));
    if (isAdminUser() && state.adminEditMode) {
      shell.appendChild(create("p", "listing-map-admin-help",
        "Chọn tin bên dưới để sửa định vị riêng. Sửa điểm chung sẽ di chuyển cả nhóm."));
    }
    var groupActions = adminEditActionModel(root && root.USER_TIER, group, null);
    if (groupActions.canEditGroup) {
      var editGroup = create(
        "button",
        "listing-map-admin-edit-group",
        group.manual_override ? "Sửa điểm chung" : "Sửa điểm chung"
      );
      editGroup.type = "button";
      editGroup.addEventListener("click", function () {
        beginAdminEdit({
          kind: "group",
          locationKey: group.location_key,
          label: group.label,
          lat: group.lat,
          lng: group.lng
        });
      });
      shell.appendChild(editGroup);
      if (group.manual_override === "group") {
        shell.appendChild(create(
          "span",
          "listing-map-admin-badge",
          "Đã sửa thủ công"
        ));
      }
    }
    var list = create("div", "listing-map-item-list");
    (payload.items || []).forEach(function (item) {
      var itemAction = adminEditActionModel(root && root.USER_TIER, group, item);
      function editItem() {
        beginAdminEdit({
          kind: "listing",
          listingId: item.id,
          label: item.title || "",
          lat: group.lat,
          lng: group.lng
        });
      }
      var cardShell = create("div", "listing-map-item-shell");
      var card = create("button", "listing-map-item-card");
      card.type = "button";
      if (item.thumbnail) {
        var image = create("img", "listing-map-item-thumb");
        image.src = item.thumbnail;
        image.alt = "";
        image.loading = "lazy";
        card.appendChild(image);
      }
      var content = create("span", "listing-map-item-content");
      content.appendChild(create("strong", "", item.title || "Tin rao"));
      content.appendChild(create(
        "span",
        "listing-map-item-meta",
        [
          item.price_ty ? item.price_ty + " tỷ" : "Chưa rõ giá",
          item.area_m2 ? item.area_m2 + " m²" : "Chưa rõ diện tích",
          item.prop_type_label || "",
          item.ward || "",
          item.road_name || ""
        ].filter(Boolean).join(" · ")
      ));
      if (state.snapshot.mode === "signals") {
        content.appendChild(create(
          "span",
          "listing-map-item-mos",
          "MOS " + Number(item.mos_pct || 0).toFixed(1) + "%"
        ));
      }
      if (item.days_ago !== null && item.days_ago !== undefined) {
        content.appendChild(create(
          "small",
          "",
          cardDateText(item)
        ));
      }
      card.appendChild(content);
      card.addEventListener("click", function () {
        if (state.adminEditMode && itemAction.canEditListing) editItem();
        else openPreview(item, group);
      });
      cardShell.appendChild(card);
      if (itemAction.canEditListing) {
        var itemAdminRow = create("div", "listing-map-item-admin-row");
        if (item.manual_override === "listing") {
          itemAdminRow.appendChild(create(
            "span",
            "listing-map-admin-badge",
            "Đã sửa thủ công"
          ));
        }
        var editListing = create(
          "button",
          "listing-map-admin-edit-listing",
          itemAction.listingLabel
        );
        editListing.type = "button";
        editListing.addEventListener("click", editItem);
        itemAdminRow.appendChild(editListing);
        cardShell.appendChild(itemAdminRow);
      }
      list.appendChild(cardShell);
    });
    if (!list.childNodes.length) {
      list.appendChild(create(
        "p",
        "listing-map-empty",
        "Không còn tin phù hợp trong nhóm này."
      ));
    }
    shell.appendChild(list);
    if (safeCount(payload.pages) > 1) {
      var page = safeCount(payload.page) || 1;
      var pagination = create("nav", "listing-map-items-pagination");
      pagination.setAttribute("aria-label", "Các trang tin tại vị trí này");
      var previous = create("button", "listing-map-items-page", "Trang trước");
      previous.type = "button";
      previous.disabled = page <= 1;
      previous.addEventListener("click", function () { selectGroup(group, page - 1); });
      pagination.appendChild(previous);
      pagination.appendChild(create("span", "", "Trang " + page + "/" + safeCount(payload.pages)));
      var next = create("button", "listing-map-items-page", "Trang sau");
      next.type = "button";
      next.disabled = page >= safeCount(payload.pages);
      next.addEventListener("click", function () { selectGroup(group, page + 1); });
      pagination.appendChild(next);
      shell.appendChild(pagination);
    }
    target.appendChild(shell);
    if (isMobileSheet(target)) target.scrollTop = 0;
  }

  function renderItemsLoadingInto(target, group) {
    if (!target) return;
    cancelDirectoryRender();
    clearElement(target);
    var shell = create("div", "listing-map-panel-loading");
    shell.setAttribute('aria-busy','true');
    if(state.groupPanelOpen)shell.appendChild(panelCloseButton());
    if (isMobileSheet(target)) {
      appendSelectedSheetHeader(shell, createSelectedGroupBackButton());
    }
    shell.appendChild(create("strong", "", group.label));
    shell.appendChild(create("span", "", "Đang tải các lô đất..."));
    target.appendChild(shell);
    if (isMobileSheet(target)) target.scrollTop = 0;
  }

  function renderItemsErrorInto(target, group) {
    if (isMobileSheet(target)) {
      cancelDirectoryRender();
      clearElement(target);
      var shell = create("div", "listing-map-error");
      appendSelectedSheetHeader(shell, createSelectedGroupBackButton());
      shell.appendChild(create(
        "strong",
        "",
        "Không tải được các lô đất tại vị trí này."
      ));
      var retry = create(
        "button",
        "listing-map-retry",
        selectedSheetActionModel("items-error").retryLabel
      );
      retry.type = "button";
      retry.addEventListener("click", function () {
        emitTrack("listing_map_retry", {
          mode: state.snapshot && state.snapshot.mode,
          precision: group.precision,
          listing_count: group.listing_count
        });
        selectGroup(group);
      });
      shell.appendChild(retry);
      target.appendChild(shell);
      target.scrollTop = 0;
      return;
    }
    renderRetry(
      target,
      "Không tải được các lô đất tại vị trí này.",
      function () { selectGroup(group); },
      {
        mode: state.snapshot && state.snapshot.mode,
        precision: group.precision,
        listing_count: group.listing_count
      }
    );
    if (isMobileSheet(target)) target.scrollTop = 0;
  }

  function renderSummaryErrorInto(target) {
    renderRetry(
      target,
      "Không tải được dữ liệu bản đồ.",
      requestSummary,
      { mode: state.snapshot && state.snapshot.mode }
    );
  }

  function renderLibraryErrorInto(target) {
    renderRetry(
      target,
      "Bản đồ chưa tải được. Danh sách tin vẫn hoạt động bình thường.",
      function () { startMapLoad(state.snapshot); },
      { mode: state.snapshot && state.snapshot.mode }
    );
  }

  function renderActiveView() {
    var target = activePanel();
    clearElement(inactivePanel());
    if (!target) return;
    var view = state.panelView || { kind: "directory" };
    if (isMobileViewport()) {
      setMobileSheetExpanded(sheetExpandedForView(
        view.kind,
        state.sheetExpanded
      ));
    }
    if (view.kind === "recent") {
      renderRecentInto(target, view.payload || state.recentPayload || {});
      return;
    }
    if (view.kind === "recent-loading") {
      renderRecentLoadingInto(target);
      return;
    }
    if (view.kind === "recent-error") {
      renderRecentErrorInto(target);
      return;
    }
    if (view.kind === "items") {
      renderItemsInto(target, view.group, view.payload || { items: [] });
      return;
    }
    if (view.kind === "admin-edit") {
      renderAdminEditorInto(target);
      return;
    }
    if (view.kind === "items-loading") {
      renderItemsLoadingInto(target, view.group);
      return;
    }
    if (view.kind === "items-error") {
      renderItemsErrorInto(target, view.group);
      return;
    }
    if (view.kind === "summary-error") {
      renderSummaryErrorInto(target);
      return;
    }
    if (view.kind === "library-error") {
      renderLibraryErrorInto(target);
      return;
    }
    renderGroupDirectoryInto(target, state.summary || {
      summary: {}, locations: []
    });
  }

  function setPanelView(kind, group, payload) {
    state.panelView = {
      kind: kind,
      group: group || null,
      payload: payload || null
    };
    renderActiveView();
  }

  function showRecent() {
    state.selectedGroup = null;
    if (state.recentPayload) {
      setPanelView("recent", null, state.recentPayload);
      return;
    }
    setPanelView("recent-loading");
    requestRecent();
  }

  function showLocations() {
    state.selectedGroup = null;
    setPanelView("directory");
  }

  function selectGroup(group, page) {
    if (!state.open || !state.listingsVisible || !state.snapshot) return;
    closePreview();
    state.selectedGroup = group;
    if(state.map&&state.map.fire)state.map.fire('planning:listing-selected');
    setGroupPanelOpen(!isSingleListingGroup(group)||state.adminEditMode);
    var adminTargetKind = adminEditTargetKind(group, state.adminEditMode);
    var singleListingGroup = isSingleListingGroup(group);
    if (!singleListingGroup || adminTargetKind === "listing") {
      setMobileSheetExpanded(true);
      setPanelView("items-loading", group);
    }
    itemSequence += 1;
    var sequence = itemSequence;
    if (state.itemController) state.itemController.abort();
    state.itemController = new AbortController();
    var controller = state.itemController;
    var url = buildItemsUrl(
      state.viewSnapshot || state.snapshot,
      group.location_key,
      page || 1,
      20
    );
    if (!url) return;
    emitTrack("listing_map_group_selected", {
      mode: state.snapshot.mode,
      precision: group.precision,
      listing_count: group.listing_count,
      base_layer_id: state.activeBaseLayer,
      layer_ids: [state.activeBaseLayer]
    });
    setMapTask('group-items',true,'Đang tải tin tại vị trí này…');
    fetchJson(url, controller).then(function (payload) {
      if (!state.open || sequence !== itemSequence) return;
      if (adminTargetKind === "listing") {
        var listingItem = singleGroupItem(group, payload);
        if (listingItem) {
          setPanelView("items", group, payload);
          beginAdminEdit({
            kind: "listing",
            listingId: listingItem.id,
            label: listingItem.title || listingItem.name || "",
            lat: group.lat,
            lng: group.lng
          });
          return;
        }
        setPanelView("items-error", group);
        return;
      }
      var outcome = groupSelectionOutcome(group, payload);
      if (outcome.kind === "preview" && openPreview(outcome.item, group)) {
        return;
      }
      if (outcome.kind === "items-error") {
        setPanelView("items-error", group);
        return;
      }
      setPanelView("items", group, payload);
    }).catch(function (error) {
      if (error && error.name === "AbortError") return;
      if (!state.open || sequence !== itemSequence) return;
      setPanelView("items-error", group);
    }).finally(function(){if(sequence===itemSequence)setMapTask('group-items',false);});
  }

  function renderSummary(payload, options) {
    state.summary = payload;
    renderMarkers(payload, options);
    if (state.panelView && state.panelView.kind === "directory") {
      renderActiveView();
    } else if (
      state.panelView
      && String(state.panelView.kind || "").indexOf("recent") === 0
    ) {
      renderActiveView();
    }
  }

  function requestRecent() {
    return state.open && state.map ? requestSummary() : Promise.resolve();
  }

  function requestSummary(options) {
    options = options || {};
    if (!state.open || !state.listingsVisible || !state.snapshot) return Promise.resolve();
    var view = currentViewSnapshot();
    if (!view) return Promise.resolve();
    var viewKey = buildSummaryUrl(view);
    state.viewSnapshot = view;
    summarySequence += 1;
    var sequence = summarySequence;
    if (state.summaryController) state.summaryController.abort();
    state.summaryController = new AbortController();
    var controller = state.summaryController;
    state.pendingViewportKey = viewKey;
    setStatus(state.browseViewport ? 'Đang cập nhật tin trong vùng nhìn…' : 'Đang cập nhật tin theo bộ lọc…', true);
    return fetchJson(viewKey + '&include_recent=1', controller)
      .then(function (payload) {
        if (!state.open || !state.listingsVisible || sequence !== summarySequence) return;
        state.loadedViewportKey = viewKey; state.pendingViewportKey = null;
        if (payload.recent) {
          state.recentPayload = {};
          state.recentPayload[state.snapshot.mode === 'all' ? 'listings' : 'signals'] = payload.recent.items || [];
          if (!state.adminEdit && !(state.groupPanelOpen && state.selectedGroup)) {
            ++itemSequence; if (state.itemController) state.itemController.abort();
            state.selectedGroup = null;
            state.panelView = {kind:'recent',group:null,payload:state.recentPayload};
          }
        }
        renderSummary(payload, {preserveViewport:true});
        return payload;
      })
      .catch(function (error) {
        if (error && error.name === "AbortError") return;
        if (!state.open || sequence !== summarySequence) return;
        state.pendingViewportKey = null;
        setStatus("Không tải được dữ liệu vị trí.", false);
        setPanelView("summary-error");
      });
  }

  function captureDashboardState() {
    var activeTab = root.document.querySelector(".tab-content.active");
    state.previousTab = activeTab
      ? activeTab.id.replace(/^tab-/, "")
      : "signals";
    var nestedScroll = state.previousTab === "all"
      ? activeTab && activeTab.querySelector(".table-scroll")
      : null;
    state.scrollElement = nestedScroll || activeTab;
    state.scrollTop = state.scrollElement
      ? state.scrollElement.scrollTop
      : 0;
    state.previousFocus = root.document.activeElement;
  }

  function startMapLoad(safe) {
    var loadSequence = ++mapLoadSequence;
    var mapReady = false;
    state.initialController = new AbortController();
    var opening = state.initialRegion ? Promise.resolve({bounds: state.initialRegion.bounds})
      : fetchJson(initialBoundsUrl(safe), state.initialController).catch(function () {return {};});
    return Promise.all([loadLeaflet(), opening]).then(function (result) {
      if (!state.open || loadSequence !== mapLoadSequence) return;
      state.initialBounds = result[1].bounds || null;
      initMap(result[0], state.initialBounds);
      renderMapScopeControls();
      mapReady = true;
      if (state.planningTheme) root.RadarUsageStep?.('map_ready');
      return requestSummary();
    }).catch(function () {
      if (!state.open || loadSequence !== mapLoadSequence) return;
      setStatus("Không thể tải thư viện bản đồ.", false);
      setPanelView("library-error");
      if (!mapReady && state.planningTheme) root.RadarUsageStep?.('map_error');
      return undefined;
    });
  }

  function open(snapshot, options) {
    options = options || {};
    var safe = normalizedSnapshot(snapshot);
    if (!safe) return Promise.reject(new Error("Unsupported map mode"));
    var workspace = element("listingMapWorkspace");
    if (!workspace) return Promise.reject(new Error("Missing map workspace"));

    if (state.open) {
      close({ reason: "replace", skipHistory: true, restore: false });
    }
    captureDashboardState();
    if (typeof root.hideSidebarMobile === "function") root.hideSidebarMobile();
    state.open = true;
    state.sharedView = options.initialSharedOpen ? sharedMapView(root.location.href) : null;
    state.locateOnOpen = options.locateArea === true && !state.sharedView && (options.planningTheme === "auto" || VALID_PLANNING_THEMES.indexOf(options.planningTheme)>=0);
    if (state.sharedView && VALID_PLANNING_THEMES.indexOf(state.sharedView.theme)>=0) options.planningTheme=state.sharedView.theme;
    var explicitPlanning = VALID_PLANNING_THEMES.indexOf(options.planningTheme) >= 0;
    state.planningTheme = explicitPlanning ? options.planningTheme : "land_use_2030";
    if (state.sharedView && state.sharedView.theme==='none') state.planningTheme=null;
    var filterProvince=(root.RADAR_LANDUSE_AREAS||[]).find(function(p){return p.id===new URLSearchParams(safe.query).get('province');});
    if(!options.planningRegion&&!state.sharedView&&filterProvince&&filterProvince.id!=='binh-duong')options.planningRegion=filterProvince.region_id;
    var regions = Array.isArray(root.RADAR_PLANNING_REGIONS) ? root.RADAR_PLANNING_REGIONS : [];
    state.initialRegion = state.planningTheme && regions.find(function (r) { return r.id === options.planningRegion; }) || null;
    state.initialPlanningArea = root.RadarPlanningArea && root.RadarPlanningArea.initial(root.RADAR_LANDUSE_AREAS, options.planningRegion);
    if (state.sharedView) {
      var province=(root.RADAR_LANDUSE_AREAS || []).find(function(p){return p.id===state.sharedView.province;});
      if (province) {
        var district=province.districts.find(function(d){return d.id===state.sharedView.district;});
        state.initialPlanningArea={province:province.id,district:district?district.id:'',region_id:province.region_id,
          bounds:district?district.bounds:(province.focus_bounds||province.bounds),max_zoom:13};
      }
    }
    state.autoPlanningTheme = !explicitPlanning && !(state.sharedView && state.sharedView.theme === 'none');
    if (state.autoPlanningTheme && state.initialPlanningArea) {
      state.planningTheme = root.RadarPlanningArea.defaultTheme(state.initialPlanningArea.province);
    }
    var filteredWards = new URLSearchParams(safe.query).getAll('ward').filter(Boolean);
    if (!options.planningRegion && filteredWards.length) state.initialRegion = null;
    if (state.initialPlanningArea && (!state.initialRegion || state.planningTheme === 'land_use_2030') && !(!options.planningRegion && filteredWards.length)) {
      state.initialRegion = {id:state.initialPlanningArea.region_id, bounds:state.initialPlanningArea.bounds, max_zoom:state.initialPlanningArea.max_zoom};
    }
    state.listingsVisible = !explicitPlanning && options.planningTheme !== 'auto';
    if (state.sharedView) state.listingsVisible=state.sharedView.listings;
    else if (state.initialPlanningArea && state.initialPlanningArea.province !== 'binh-duong') state.listingsVisible=false;
    state.initialSharedOpen = Boolean(options.initialSharedOpen);
    state.entrySnapshot = safe;
    state.snapshot = safe;
    state.browseViewport = false;
    state.viewSnapshot = null; state.loadedViewportKey = null; state.pendingViewportKey = null;
    state.workspace = workspace;
    state.groupPanelOpen = false; workspace.classList.toggle('has-group-panel',false);
    state.summary = null;
    state.recentPayload = null;
    state.selectedGroup = null;
    state.adminEditMode = false;
    state.adminEdit = null;
    state.adminReturnView = null;
    state.panelView = { kind: "recent-loading", group: null, payload: null };
    state.directoryVisibleCount = DIRECTORY_BATCH_SIZE;
    state.dashboardSyncNeeded = false;
    setMobileSheetExpanded(false);
    setFocusMode(true);
    workspace.classList.toggle('listings-hidden', !state.listingsVisible);
    workspace.hidden = false;
    root.document.body.classList.add("listing-map-open");
    var filterSummary = element("listingMapFilterSummary");
    if (filterSummary) filterSummary.textContent = filterSummaryText(safe);
    syncAdminEditModeToggle();
    var launcher = element("listingMapLauncher");
    if (launcher) launcher.setAttribute("aria-expanded", "true");
    var closeButton = element("listingMapClose");
    if (closeButton) closeButton.focus();

    if (!options.fromPopstate && !state.initialSharedOpen) {
      root.history.pushState(
        { radarListingMap: true },
        "",
        buildMapShareUrl(safe,root.location.href)
      );
      state.historyPushed = true;
    } else if (state.initialSharedOpen) {
      root.history.replaceState(
        sharedMapHistoryState(root.history.state, true),
        "",
        root.location.href
      );
    }
    emitTrack("listing_map_opened", {
      mode: safe.mode,
      base_layer_id: defaultBaseLayer(state.planningTheme),
      layer_ids: [defaultBaseLayer(state.planningTheme)]
    });

    return startMapLoad(safe);
  }

  function refresh(snapshot, options) {
    options = options || {};
    var safe = normalizedSnapshot(snapshot);
    if (!state.open || !safe) return Promise.resolve();
    closePreview();
    state.initialRegion = null;
    var province=(root.RADAR_LANDUSE_AREAS||[]).find(function(p){return p.id===new URLSearchParams(safe.query).get('province');});
    var provinceChanged=province&&new URLSearchParams(state.snapshot.query).get('province')!==province.id;
    if(provinceChanged&&state.initialPlanningArea&&province.id!==state.initialPlanningArea.province&&root.RadarPlanningArea){
      state.initialPlanningArea=root.RadarPlanningArea.initial(root.RADAR_LANDUSE_AREAS,province.region_id);
      if(state.map)state.map.fire('planning:locate-area',{province:province.id,district:''});
    }
    if(state.initialPlanningArea&&state.initialPlanningArea.province!=='binh-duong')state.initialRegion={id:state.initialPlanningArea.region_id,bounds:state.initialPlanningArea.bounds,max_zoom:13};
    state.entrySnapshot = safe;
    state.snapshot = safe;
    state.browseViewport = false;
    state.loadedViewportKey = null; state.pendingViewportKey = null;
    ++summarySequence; ++itemSequence;
    if (state.summaryController) state.summaryController.abort();
    if (state.itemController) state.itemController.abort();
    if (state.initialController) state.initialController.abort();
    root.clearTimeout(state.viewportTimer);
    state.recentPayload = null; state.selectedGroup = null; state.summary = null;
    cancelMarkerRender(); clearMarkerLabels();
    if (state.markerLayer) state.markerLayer.clearLayers();
    setPanelView('recent-loading');
    state.dashboardSyncNeeded = state.dashboardSyncNeeded
      || Boolean(options.markDashboardDirty);
    if (!state.map) return startMapLoad(safe);
    var controller = state.initialController = new AbortController();
    renderMapScopeControls();
    var opening=state.initialRegion?Promise.resolve({bounds:state.initialRegion.bounds}):fetchJson(initialBoundsUrl(safe), controller);
    return opening.then(function (payload) {
      if (!state.open || state.entrySnapshot !== safe) return;
      state.initialBounds = payload.bounds;
      if (state.browseViewport) return;
      frameOpeningArea(root.L);
      return requestSummary();
    }).catch(function (error) {
      if (error && error.name === 'AbortError') return;
      if (state.open && state.entrySnapshot === safe) return requestSummary();
    });
  }

  function isOpen() {
    return Boolean(state.open);
  }

  function close(options) {
    options = options || {};
    if (!state.open) return;
    var snapshot = state.snapshot;
    var wasInitialSharedOpen = state.initialSharedOpen;
    var reason = options.reason || "button";
    var closingBaseLayer = state.activeBaseLayer;
    var shouldRefreshDashboard = state.dashboardSyncNeeded
      && reason !== "replace";
    state.open = false;
    ++mapLoadSequence;
    summarySequence += 1;
    itemSequence += 1;
    if (state.summaryController) state.summaryController.abort();
    if (state.initialController) state.initialController.abort();
    root.clearTimeout(state.viewportTimer);
    if (state.itemController) state.itemController.abort();
    state.summaryController = null;
    state.itemController = null;
    cancelDirectoryRender();
    cancelMarkerRender();
    state.adminEditToken += 1;
    clearAdminEditLayers();
    state.adminEdit = null;
    state.adminReturnView = null;
    clearMarkerLabels();
    if (state.markerLayer) state.markerLayer.clearLayers();
    clearUserLocation();
    closePreview();
    if (state.disposePlanningOverlay) state.disposePlanningOverlay();
    state.disposePlanningOverlay = null;
    if (state.disposeMapResize) state.disposeMapResize();
    state.disposeMapResize = null;
    if (state.map) state.map.remove();
    state.map = null;
    state.baseLayerControl = null;
    state.markerRenderer = null;
    state.markerLayer = null;
    state.markerLabelLayer = null;
    state.markerLabelGroups = [];
    state.baseLayers = {};
    state.activeBaseLayer = "street";
    clearPanels();
    setStatus("", false);
    if (state.workspace) state.workspace.hidden = true;
    setMobileSheetExpanded(false);
    setFocusMode(false);
    root.document.body.classList.remove("listing-map-open");
    root.document.body.classList.remove("listing-map-filter-open");
    if (typeof root.hideSidebarMobile === "function") root.hideSidebarMobile();
    var launcher = element("listingMapLauncher");
    if (launcher) launcher.setAttribute("aria-expanded", "false");

    if (options.restore !== false) {
      var activeTab = root.document.querySelector(".tab-content.active");
      var activeTabId = activeTab
        ? activeTab.id.replace(/^tab-/, "")
        : "";
      if (
        activeTabId !== state.previousTab
        && typeof root.switchTab === "function"
      ) {
        root.switchTab(state.previousTab, null);
      }
      if (state.scrollElement) {
        state.scrollElement.scrollTop = state.scrollTop;
      }
      if (
        state.previousFocus
        && root.document.contains(state.previousFocus)
        && typeof state.previousFocus.focus === "function"
      ) {
        state.previousFocus.focus();
      }
    }
    emitTrack("listing_map_closed", {
      mode: snapshot && snapshot.mode,
      close_reason: reason,
      base_layer_id: closingBaseLayer,
      layer_ids: [closingBaseLayer]
    });
    var shouldConsumeHistory = (
      state.historyPushed
      && !options.fromPopstate
      && !options.skipHistory
      && root.history.state
      && root.history.state.radarListingMap
    );
    var shouldReplaceSharedUrl = (
      wasInitialSharedOpen
      && !options.fromPopstate
      && !options.skipHistory
    );
    state.historyPushed = false;
    state.initialSharedOpen = false;
    state.snapshot = null;
    state.entrySnapshot = null; state.viewSnapshot = null;
    state.loadedViewportKey = null; state.pendingViewportKey = null;
    state.summary = null;
    state.recentPayload = null;
    state.selectedGroup = null;
    state.adminEditMode = false;
    state.panelView = { kind: "directory", group: null, payload: null };
    state.dashboardSyncNeeded = false;
    syncAdminEditModeToggle();
    if (shouldReplaceSharedUrl) {
      root.history.replaceState(
        sharedMapHistoryState(root.history.state, false),
        "",
        urlWithoutMapFlag(root.location.href)
      );
    } else if (shouldConsumeHistory) {
      root.history.back();
    }
    if (shouldRefreshDashboard && typeof root.applyFilters === "function") {
      root.setTimeout(function () { root.applyFilters(); }, 0);
    }
  }

  function focusableElements() {
    if (!state.workspace) return [];
    return Array.prototype.slice.call(state.workspace.querySelectorAll(
      'button:not([disabled]), [href], input:not([disabled]), '
      + 'select:not([disabled]), textarea:not([disabled]), '
      + '[tabindex]:not([tabindex="-1"])'
    )).filter(function (node) {
      return !node.hidden && node.getAttribute("aria-hidden") !== "true";
    });
  }

  function isSignalModalOpen() {
    var doc = root && root.document;
    if (!doc) return false;
    var modal = doc.getElementById("signalModal");
    if (!modal) return false;
    return modal.classList.contains("show")
      || modal.style.display === "flex"
      || modal.style.display === "block";
  }

  function shouldCloseMapOnPopstate(event, isOpen) {
    if (!isOpen) return false;
    var nextState = event && event.state ? event.state : {};
    if (nextState.radarListingMap || nextState.signalModal) return false;
    return true;
  }

  function onKeydown(event) {
    if (!state.open || isSignalModalOpen()) return;
    if (event.key === "Escape") {
      var sidebar = element('sidebar');
      if (root.document.body.classList.contains("listing-map-filter-open")) {
        root.document.body.classList.remove("listing-map-filter-open"); event.preventDefault(); return;
      }
      if (sidebar && sidebar.classList.contains('show') && typeof root.hideSidebarMobile === 'function') {
        root.hideSidebarMobile(); return;
      }
      event.preventDefault();
      if (state.preview) {
        closePreview(true);
        return;
      }
      if (state.adminEdit) {
        cancelAdminEdit();
        return;
      }
      close({ reason: "escape" });
      return;
    }
    if (event.key !== "Tab") return;
    var filterSidebar = element("sidebar");
    if (root.document.body.classList.contains("listing-map-filter-open") || (filterSidebar && filterSidebar.classList.contains("show"))) return;
    if (!state.focusMode) return;
    var focusable = focusableElements();
    if (!focusable.length) return;
    var first = focusable[0];
    var last = focusable[focusable.length - 1];
    if (event.shiftKey && root.document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && root.document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  function syncBaseLayerControl() {
    if (!state.baseLayerControl) return;
    state.baseLayerControl.collapse();
  }

  function bind(doc, win) {
    if (bound || !doc || !win) return;
    bound = true;
    state.mediaQuery = typeof win.matchMedia === "function"
      ? win.matchMedia(MOBILE_MEDIA_QUERY)
      : { matches: false };
    state.mediaQueryHandler = function () {
      if (!state.open) return;
      if (state.mediaQuery.matches && !state.focusMode) setFocusMode(true);
      syncBaseLayerControl();
      renderActiveView();
      root.setTimeout(function () {
        if (state.map) state.map.invalidateSize({pan: false});
      }, 0);
    };
    if (typeof state.mediaQuery.addEventListener === "function") {
      state.mediaQuery.addEventListener("change", state.mediaQueryHandler);
    } else if (typeof state.mediaQuery.addListener === "function") {
      state.mediaQuery.addListener(state.mediaQueryHandler);
    }
    doc.addEventListener("keydown", onKeydown);
    doc.addEventListener('pointerdown',onOutsideFilterPointer,true);
    win.addEventListener("popstate", function (event) {
      if (shouldCloseMapOnPopstate(event, state.open)) {
        close({
          reason: "browser_back",
          fromPopstate: true,
          skipHistory: true
        });
      }
    });
  }

  return {
    locateArea: function(){requestUserLocation(true);},
    observeMapSize: observeMapSize,
    normalizeMode: normalizeMode,
    buildSummaryUrl: buildSummaryUrl,
    viewportSnapshot: viewportSnapshot,
    initialBoundsUrl: initialBoundsUrl,
    buildItemsUrl: buildItemsUrl,
    buildRecentUrl: buildRecentUrl,
    buildMapShareUrl: buildMapShareUrl,
    sharedMapView: sharedMapView,
    urlWithoutMapFlag: urlWithoutMapFlag,
    sharedMapHistoryState: sharedMapHistoryState,
    normalizeBaseLayer: normalizeBaseLayer,
    cardDateText: cardDateText,
    mapBaseLayers: mapBaseLayers,
    bindStreetTileFallback: bindStreetTileFallback,
    mapOptions: mapOptions,
    safeTrackingContext: safeTrackingContext,
    precisionCopy: precisionCopy,
    normalizeAccuracyRadius: normalizeAccuracyRadius,
    locationTargetZoom: locationTargetZoom,
    geolocationErrorMessage: geolocationErrorMessage,
    isCurrentLocationCallback: isCurrentLocationCallback,
    activePanelId: activePanelId,
    directoryWindow: directoryWindow,
    panelRenderModel: panelRenderModel,
    panelTabModel: panelTabModel,
    filterSummaryText: filterSummaryText,
    recentItemModel: recentItemModel,
    previewRows: previewRows,
    previewModel: previewModel,
    adminEditActionModel: adminEditActionModel,
    adminEditModeModel: adminEditModeModel,
    adminEditTargetKind: adminEditTargetKind,
    parseAdminCoordinateInput: parseAdminCoordinateInput,
    buildAdminOverridePayload: buildAdminOverridePayload,
    adminOverrideEndpoint: adminOverrideEndpoint,
    adminDraftPoint: adminDraftPoint,
    adminEditorModel: adminEditorModel,
    markerLabelModel: markerLabelModel,
    markerLabelRect: markerLabelRect,
    markerLabelClassName: markerLabelClassName,
    markerRadius: markerRadius,
    markerStyle: markerStyle,
    closerInitialZoom: closerInitialZoom,
    labelRectCollides: labelRectCollides,
    batchRanges: batchRanges,
    nextBatch: nextBatch,
    canContinueMarkerRender: canContinueMarkerRender,
    mobileSheetModel: mobileSheetModel,
    sheetExpandedForView: sheetExpandedForView,
    selectedSheetActionModel: selectedSheetActionModel,
    isSingleListingGroup: isSingleListingGroup,
    singleGroupItem: singleGroupItem,
    groupSelectionOutcome: groupSelectionOutcome,
    adminGroupSelectionOutcome: adminGroupSelectionOutcome,
    openListingFromMap: openListingFromMap,
    shouldCloseMapOnPopstate: shouldCloseMapOnPopstate,
    loadLeaflet: loadLeaflet,
    toggleAdminEditMode: toggleAdminEditMode,
    toggleFocusMode: toggleFocusMode,
    toggleFilters: toggleFilters,
    outsideFilters: outsideFilters,
    showRecent: showRecent,
    showLocations: showLocations,
    isOpen: isOpen,
    refresh: refresh,
    refreshFavorites: requestRecent,
    open: open,
    close: close,
    bind: bind
  };
});
