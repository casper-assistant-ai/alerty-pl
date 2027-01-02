// Lazy Leaflet map for the programmatic shelter pages. Leaflet, its CSS and the tiles
// load only after a click on «Pokaż mapę» or when the placeholder scrolls into view.
"use strict";

(function () {
  const box = document.getElementById("mapa");
  if (!box) return;
  const btn = document.getElementById("show-map");
  let started = false;

  const loadCss = (href) => new Promise((resolve, reject) => {
    const l = document.createElement("link");
    l.rel = "stylesheet";
    l.href = href;
    l.onload = resolve;
    l.onerror = reject;
    document.head.appendChild(l);
  });
  const loadJs = (src) => new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = src;
    s.onload = resolve;
    s.onerror = reject;
    document.body.appendChild(s);
  });

  const start = async () => {
    if (started) return;
    started = true;
    box.classList.add("is-on");
    if (btn) btn.hidden = true;
    try {
      await loadCss("/vendor/leaflet/leaflet.css");
      await loadJs("/vendor/leaflet/leaflet.js");
    } catch (e) {
      box.textContent = "Mapa nie wczytała się. Lista adresów poniżej zostaje dostępna.";
      return;
    }
    const lat = Number(box.getAttribute("data-lat"));
    const lon = Number(box.getAttribute("data-lon"));
    const zoom = Number(box.getAttribute("data-zoom") || 13);
    const map = L.map(box, { scrollWheelZoom: false }).setView([lat, lon], zoom);
    // The reference tiles sit on this pane. Without it Leaflet throws in
    // _initContainer and start() never reaches the shelter markers.
    map.createPane("labels").style.zIndex = 420;
    map.getPane("labels").style.pointerEvents = "none";
    const dark = matchMedia("(prefers-color-scheme: dark)");
    const canvas = "https://services.arcgisonline.com/ArcGIS/rest/services/Canvas";
    const tiles = () => {
      const tone = dark.matches ? "Dark" : "Light";
      return L.layerGroup([
        L.tileLayer(canvas + "/World_" + tone + "_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
          maxZoom: 19, maxNativeZoom: 16, attribution: "Esri, HERE, Garmin, © OpenStreetMap",
        }),
        L.tileLayer(canvas + "/World_" + tone + "_Gray_Reference/MapServer/tile/{z}/{y}/{x}", {
          maxZoom: 19, maxNativeZoom: 16, pane: "labels",
        }),
      ]);
    };
    let layer = tiles().addTo(map);
    dark.addEventListener("change", () => { map.removeLayer(layer); layer = tiles().addTo(map); });

    const addMarker = (p, main) => {
      const m = L.circleMarker([p.lat, p.lon], {
        radius: main ? 8 : 5, weight: 1.5, color: "#fff", fillOpacity: 0.9,
        fillColor: main ? "#c4122f" : "#2667ad",
      }).addTo(map);
      if (p.href || p.label) {
        m.bindPopup(() => {
          const a = document.createElement(p.href ? "a" : "span");
          if (p.href) a.href = p.href;
          a.textContent = p.label || "Punkt schronienia";
          return a;
        });
      }
      return m;
    };

    const src = box.getAttribute("data-points");
    if (src) {
      try {
        const pts = await (await fetch(src)).json();
        const bounds = [];
        for (const p of pts) {
          addMarker(p, !!p.main);
          bounds.push([p.lat, p.lon]);
        }
        if (bounds.length > 1) map.fitBounds(bounds, { padding: [24, 24], maxZoom: 16 });
      } catch (e) {
        addMarker({ lat, lon, label: box.getAttribute("data-label") || "" }, true);
      }
    } else {
      addMarker({ lat, lon, label: box.getAttribute("data-label") || "" }, true);
    }
    setTimeout(() => map.invalidateSize(), 50);
  };

  if (btn) btn.addEventListener("click", start);
  if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) { io.disconnect(); start(); }
    }, { rootMargin: "200px" });
    io.observe(box);
  }
})();
