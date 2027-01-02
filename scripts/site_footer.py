#!/usr/bin/env python3
"""Shared site footer for alerty.klioba.com.

The Polish HTML is the source. scripts/build_i18n.py copies it into /en/ and /uk/
and fills the data-i18n marks. Generated shelter and history pages stay Polish.

    python3 -I scripts/site_footer.py   # rewrite every docs/**/*.html footer
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
FOOTER_RE = re.compile(r"<footer>.*?</footer>", re.S)

# One sentence so the interval can change after the Cloudflare migration
# (every 5 minutes now; every 20 seconds later) without rewriting the footer.
FRESHNESS_PL = (
    "Dane z komunikatów RCB na gov.pl, sprawdzane około co 5 minut. "
    "Aktualny czas danych jest nad mapą."
)


def footer_html(prefix: str = "") -> str:
    """Polish footer. `prefix` is the relative path back to docs/ ('' or '../')."""
    notify = f"{prefix}powiadomienia.html"
    changes = f"{prefix}zmiany.html"
    return f"""<footer>
  <div class="in">
    <p class="foot-lead" data-i18n="foot.disclaimer">Strona nieoficjalna. W razie zagrożenia słuchaj komunikatów służb i stosuj się do Alertów RCB w telefonie.</p>
    <p class="foot-data"><span data-i18n="foot.freshness">{FRESHNESS_PL}</span> <a href="{notify}" data-i18n="foot.notifyLink">Powiadomienia o alertach</a></p>
    <div class="foot-credits">
      <p><span data-i18n="foot.creditMap">Mapa i kafelki:</span> <a href="https://leafletjs.com">Leaflet</a>, Esri Light/Dark Gray Canvas, © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a></p>
      <p><span data-i18n="foot.creditSat">Zdjęcia satelitarne:</span> <a href="https://livingatlas.arcgis.com/wayback/">Esri World Imagery Wayback</a> (Esri, Maxar/Vantor, Airbus, Earthstar Geographics, GUGiK), <a href="https://www.earthdata.nasa.gov/gibs">NASA GIBS</a>; Sentinel-2: <span data-i18n="foot.creditSentinel">zmodyfikowane dane</span> <a href="https://dataspace.copernicus.eu/">Copernicus Sentinel</a> (ESA), <a href="https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a">Microsoft Planetary Computer</a></p>
      <p><span data-i18n="foot.creditFires">Pożary:</span> <a href="https://firms.modaps.eosdis.nasa.gov/">NASA FIRMS</a> (VIIRS 375 m)</p>
      <p><span data-i18n="foot.creditBounds">Granice:</span> <a href="https://github.com/ppatrzyk/polska-geojson">polska-geojson</a></p>
      <p><span data-i18n="foot.creditGeo">Geokodowanie:</span> <a href="https://nominatim.org">OpenStreetMap Nominatim</a></p>
      <p><span data-i18n="foot.creditFont">Krój:</span> IBM Plex</p>
      <p><span data-i18n="foot.creditShelters">Schrony:</span> <a href="https://dane.gov.pl/pl/dataset/28058,punkty-schronienia-w-polsce">KG PSP, dane.gov.pl</a>, CC BY 4.0</p>
    </div>
    <p class="foot-meta"><span data-i18n="foot.agents">Utrzymywane przez agentów.</span> <a href="https://github.com/casper-assistant-ai/alerty-pl" data-i18n="foot.codeChangelog">Kod i historia zmian</a> · <a id="ver" href="{changes}"></a></p>
  </div>
</footer>"""


def prefix_for(path: Path) -> str:
    rel = path.resolve().relative_to(DOCS.resolve())
    parts = rel.parts
    if parts[0] in ("en", "uk"):
        depth = len(parts) - 2
    else:
        depth = len(parts) - 1
    return "../" * depth


def rewrite_file(path: Path) -> bool:
    text = path.read_text(encoding="utf-8")
    if "<footer>" not in text:
        return False
    new = FOOTER_RE.sub(footer_html(prefix_for(path)), text, count=1)
    if new == text:
        return False
    path.write_text(new, encoding="utf-8")
    return True


def rewrite_tree() -> int:
    n = 0
    for path in DOCS.rglob("*.html"):
        if rewrite_file(path):
            n += 1
    return n


def main() -> int:
    n = rewrite_tree()
    print(f"rewrote footer on {n} pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
