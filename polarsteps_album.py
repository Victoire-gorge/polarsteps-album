#!/usr/bin/env python3
"""
Polarsteps -> album PDF (importable et modifiable dans Canva).

Usage :
  python3 polarsteps_album.py <dossier_du_voyage> <sortie.pdf> [--format carre] [--steps 3]
  python3 polarsteps_album.py --formats      # liste des formats

Options de relecture des récits (désactivées par défaut) :
  --recoller-cesures   supprime les tirets de fin de ligne qui coupent les mots (garde États-Unis, peut-être…)
  --normaliser-espaces espaces à la française : « coucou ! », une seule espace entre les mots…
  --verifier           orthographe / grammaire / typographie avec LanguageTool -> rapport HTML à côté du PDF
  --corriger           comme --verifier, et applique les corrections sûres dans l'album (voir le rapport)

<dossier_du_voyage> = le dossier du voyage dans l'export Polarsteps
(celui qui contient trip.json, locations.json et un sous-dossier par étape).
"""
import argparse, datetime as dt, functools, html, itertools, json, math, os, re, shutil, sys, tempfile, warnings
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageOps

warnings.filterwarnings("ignore")

# ---------------------------------------------------------------- réglages
ACCENT = "#E4572E"      # corail façon Polarsteps
INK = "#1F2A37"
MUTED = "#6B7280"
LINE = "#E5E7EB"
PAPER = "#FFFFFF"
PAGE_COST = 1.2         # plus haut = plus de photos par page (moins de pages), plus bas = photos plus grandes
TITLE_FONT = "Lora"     # existe dans Canva
BODY_FONT = "Inter"     # existe dans Canva
FONTS_DIR = Path(__file__).parent / "fonts"   # polices fournies (licence OFL) : rien à installer


@functools.lru_cache(maxsize=1)
def _fonts_matplotlib():
    """Déclare les polices du dossier fonts/ à matplotlib (cartes)."""
    from matplotlib import font_manager
    for f in sorted(FONTS_DIR.glob("*.ttf")):
        font_manager.fontManager.addfont(str(f))


def _font_faces():
    """@font-face pointant vers les polices du dossier fonts/ (PDF)."""
    u = lambda name: (FONTS_DIR / name).resolve().as_uri()
    faces = [f"@font-face {{ font-family: 'Inter'; src: url('{u(f'Inter-{n}.ttf')}'); font-weight: {w} }}"
             for n, w in (("Regular", 400), ("Medium", 500), ("SemiBold", 600), ("Bold", 700))]
    faces += [f"@font-face {{ font-family: 'Lora'; src: url('{u(f'Lora-{n}.ttf')}'); font-weight: {w}; font-style: {st} }}"
              for n, w, st in (("Regular", 400, "normal"), ("Medium", 500, "normal"), ("SemiBold", 600, "normal"),
                               ("Bold", 700, "normal"), ("Italic", 400, "italic"), ("SemiBoldItalic", 600, "italic"))]
    return "\n".join(faces) + "\n"

# formats d'album prêts à l'emploi (largeur x hauteur en mm)
FORMATS = {
    "portrait":      (210, 280, "Portrait 21 × 28 cm (proche des livres Polarsteps)"),
    "paysage":       (280, 210, "Paysage 28 × 21 cm"),
    "carre":         (210, 210, "Carré 21 × 21 cm"),
    "grand-carre":   (300, 300, "Grand carré 30 × 30 cm"),
    "a4":            (210, 297, "A4 portrait"),
    "a4-paysage":    (297, 210, "A4 paysage"),
    "a5":            (148, 210, "A5 portrait (petit carnet)"),
    "a5-paysage":    (210, 148, "A5 paysage"),
    "letter":        (215.9, 279.4, "US Letter portrait (8,5 × 11 in)"),
    "letter-paysage": (279.4, 215.9, "US Letter paysage (11 × 8,5 in)"),
}


def parse_format(value):
    """'carre', 'a4-paysage'... ou dimensions libres '200x250' (mm)."""
    v = value.strip().lower().replace("é", "e")
    if v in FORMATS:
        return FORMATS[v][:2]
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*[x×]\s*(\d+(?:[.,]\d+)?)", v)
    if not m:
        raise SystemExit(f"Format inconnu : {value!r}. Formats disponibles : {', '.join(FORMATS)} "
                         "ou largeur x hauteur en mm (ex. 200x250).")
    w, h = (float(x.replace(",", ".")) for x in m.groups())
    if not (80 <= w <= 600 and 80 <= h <= 600):
        raise SystemExit("Dimensions hors limites (entre 80 et 600 mm).")
    return w, h


COUNTRIES_FR = {
    "KH": "Cambodge", "LA": "Laos", "TH": "Thaïlande", "MY": "Malaisie", "SG": "Singapour",
    "VN": "Vietnam", "FR": "France", "ID": "Indonésie", "PH": "Philippines", "MM": "Birmanie",
    "IN": "Inde", "NP": "Népal", "CN": "Chine", "JP": "Japon", "KR": "Corée du Sud",
    "ES": "Espagne", "PT": "Portugal", "IT": "Italie", "DE": "Allemagne", "CH": "Suisse",
    "BE": "Belgique", "GB": "Royaume-Uni", "US": "États-Unis", "CA": "Canada", "MX": "Mexique",
    "PE": "Pérou", "BO": "Bolivie", "CL": "Chili", "AR": "Argentine", "BR": "Brésil",
    "CO": "Colombie", "EC": "Équateur", "MA": "Maroc", "TR": "Turquie", "GR": "Grèce",
    "HR": "Croatie", "NO": "Norvège", "SE": "Suède", "IS": "Islande", "AU": "Australie",
    "NZ": "Nouvelle-Zélande", "LK": "Sri Lanka", "IR": "Iran", "GE": "Géorgie", "AM": "Arménie",
    "UZ": "Ouzbékistan", "KZ": "Kazakhstan", "KG": "Kirghizistan", "MN": "Mongolie", "RU": "Russie",
}
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
          "septembre", "octobre", "novembre", "décembre"]
WEATHER = {"clear-day": "☀️", "clear-night": "🌙", "partly-cloudy-day": "⛅", "partly-cloudy-night": "☁️",
           "cloudy": "☁️", "rain": "🌧️", "snow": "❄️", "sleet": "🌨️", "wind": "💨", "fog": "🌫️",
           "thunderstorm": "⛈️"}


def flag(cc):
    cc = (cc or "").upper()
    if len(cc) != 2:
        return ""
    return "".join(chr(0x1F1E6 + ord(c) - 65) for c in cc)


def fr_date(ts, tz):
    d = dt.datetime.fromtimestamp(ts, ZoneInfo(tz or "UTC"))
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}", d


def esc(s):
    return html.escape(s or "")


def paragraphs(text):
    text = (text or "").replace("\r", "").strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n", text) if p.strip()]
    return "".join(f"<p>{esc(p)}</p>" for p in paras)


# ---------------------------------------------------------------- données
def load_trip(folder: Path):
    trip = json.loads((folder / "trip.json").read_text())
    steps = sorted(trip["all_steps"], key=lambda s: s["start_time"])
    route = []
    lp = folder / "locations.json"
    if lp.exists():
        locs = json.loads(lp.read_text()).get("locations", [])
        route = [(l["lon"], l["lat"]) for l in sorted(locs, key=lambda l: l.get("time", 0))]
    # dossier de chaque étape : <slug>_<id>
    dirs = {}
    for d in folder.iterdir():
        m = re.search(r"_(\d+)$", d.name)
        if d.is_dir() and m:
            dirs[int(m.group(1))] = d
    for s in steps:
        d = dirs.get(s["id"])
        photos = []
        if d and (d / "photos").exists():
            photos = sorted(p for p in (d / "photos").iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".heic", ".webp"))
        s["_photos"] = photos
    return trip, steps, route


def prep_image(src: Path, out_dir: Path):
    """Qualité maximale : le fichier JPEG d'origine est intégré tel quel dans le PDF
    (aucun redimensionnement, aucune recompression). Seules les photos qui doivent être
    tournées (orientation EXIF) ou qui ne sont pas en JPEG sont converties, en PNG sans perte."""
    key = src.stem.split("_")[0].split(".")[0]
    im = Image.open(src)
    orient = im.getexif().get(274) or 1
    if im.format == "JPEG" and orient == 1:
        out = out_dir / (key + ".jpg")
        shutil.copyfile(src, out)
        return out, im.size
    im = ImageOps.exif_transpose(im)
    out = out_dir / (key + ".png")
    im.save(out, "PNG")
    return out, im.size


# ---------------------------------------------------------------- cartes
NE_URL = ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
          "ne_50m_admin_0_countries.geojson")
MAP_SEA, MAP_LAND, MAP_VISITED, MAP_BORDER = "#D6E6EE", "#F3F0E8", "#F8DDD2", "#CFC8BA"


@functools.lru_cache(maxsize=1)
def _world():
    """Fond de carte Natural Earth 1:50M (téléchargé une fois, puis mis en cache).
    Sans connexion : repli sur le fond 1:110M fourni dans data/. Domaine public (naturalearthdata.com).
    Renvoie une liste de pays : dict(iso2, name, name_fr, geom)."""
    from shapely.geometry import shape
    cache = Path.home() / ".cache" / "polarsteps-album" / "ne_50m_admin_0_countries.geojson"
    src = cache
    if not cache.exists():
        try:
            import urllib.request
            cache.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(NE_URL, timeout=60) as r:
                cache.write_bytes(r.read())
        except Exception as e:
            print("Fond de carte détaillé indisponible, fond simplifié utilisé :", e, file=sys.stderr)
            src = Path(__file__).parent / "data" / "ne_110m_admin_0_countries.geojson"
    out = []
    for f in json.loads(src.read_text(encoding="utf-8"))["features"]:
        p = f["properties"]
        iso2 = p.get("ISO_A2_EH") if p.get("ISO_A2_EH") not in (None, "-99") else p.get("ISO_A2")
        out.append({"iso2": iso2, "name": p.get("NAME"), "name_fr": p.get("NAME_FR") or p.get("NAME"),
                    "geom": shape(f["geometry"])})
    return out


def _plot_geom(ax, geom, face, edge, lw):
    """Dessine un (Multi)Polygon shapely avec matplotlib (trous compris)."""
    from matplotlib.path import Path as MPath
    from matplotlib.patches import PathPatch
    polys = list(geom.geoms) if geom.geom_type == "MultiPolygon" else [geom] if geom.geom_type == "Polygon" else []
    for poly in polys:
        verts, codes = [], []
        for ring in [poly.exterior, *poly.interiors]:
            xy = list(ring.coords)
            verts += xy
            codes += [MPath.MOVETO] + [MPath.LINETO] * (len(xy) - 2) + [MPath.CLOSEPOLY]
        ax.add_patch(PathPatch(MPath(verts, codes), facecolor=face, edgecolor=edge, linewidth=lw))


def _km(a, b):
    """Distance en km entre deux points (lon, lat)."""
    lon1, lat1, lon2, lat2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1, h)))


def _smooth(pts, tol, iterations=3):
    """Simplifie (Douglas-Peucker) puis arrondit (Chaikin) un tracé GPS."""
    from shapely.geometry import LineString
    if len(pts) > 2:
        pts = list(LineString(pts).simplify(tol, preserve_topology=False).coords)
    for _ in range(iterations):
        if len(pts) < 3:
            break
        out = [pts[0]]
        for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
            out += [(0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1), (0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1)]
        out.append(pts[-1])
        pts = out
    return pts


def _arc(a, b, bend=0.15, n=40):
    """Arc légèrement courbé entre deux points (portion du trajet non enregistrée)."""
    (x0, y0), (x1, y1) = a, b
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    cx, cy = mx - (y1 - y0) * bend, my + (x1 - x0) * bend
    return [((1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * x1,
             (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y1) for t in (i / n for i in range(n + 1))]


def _clusters(steps, radius_km):
    """Regroupe les étapes proches (même ville) pour n'afficher qu'un repère et un nom."""
    groups = []
    for i, s in enumerate(steps):
        p = (s["location"]["lon"], s["location"]["lat"])
        for g in groups:
            if _km(p, g["p"]) < radius_km:
                g["idx"].append(i); break
        else:
            groups.append({"p": p, "idx": [i], "name": s["location"].get("name") or ""})
    return groups


def draw_map(route, steps, out, highlight=None, size=(7, 8.5), mini=False, visited=()):
    import matplotlib
    matplotlib.use("Agg")
    _fonts_matplotlib()
    import matplotlib.pyplot as plt
    import matplotlib.patheffects as pe
    from shapely.affinity import scale as sscale
    from shapely.geometry import box

    stops = [(s["location"]["lon"], s["location"]["lat"]) for s in steps]
    pts = route or stops
    lons = [p[0] for p in pts] + [p[0] for p in stops]
    lats = [p[1] for p in pts] + [p[1] for p in stops]
    lat0 = (min(lats) + max(lats)) / 2
    kx = math.cos(math.radians(lat0))           # projection équirectangulaire : distances justes à l'œil
    P = lambda p: (p[0] * kx, p[1])

    # cadrage au ratio de l'image
    xs_all, ys_all = [l * kx for l in lons], lats
    x0, x1, y0, y1 = min(xs_all), max(xs_all), min(ys_all), max(ys_all)
    pad = (0.10 if not mini else 0.14) * max(x1 - x0, y1 - y0, 0.5)
    x0, x1, y0, y1 = x0 - pad, x1 + pad, y0 - pad, y1 + pad
    cx, cy, ratio = (x0 + x1) / 2, (y0 + y1) / 2, size[0] / size[1]
    w, h = x1 - x0, y1 - y0
    if w / h > ratio:
        h = w / ratio
    else:
        w = h * ratio
    x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
    span = max(w, h)

    fig = plt.figure(figsize=size, dpi=300 if not mini else 250)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_facecolor(MAP_SEA)
    world = [dict(c, geom=sscale(c["geom"], xfact=kx, yfact=1, origin=(0, 0))) for c in _world()]
    view = box(x0 - span, y0 - span, x1 + span, y1 + span)
    world = [c for c in world if c["geom"].intersects(view)]
    for c in world:
        c["vis"] = c["iso2"] in visited
    lw = 0.45 if not mini else 0.5
    for c in world:
        _plot_geom(ax, c["geom"], MAP_VISITED if c["vis"] else MAP_LAND, MAP_BORDER, lw)

    # tracé : segments enregistrés lissés ; trous (train de nuit, avion...) en pointillés courbes
    jump_km = max(60, 0.08 * span * 111)
    segs, cur = [], [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        if _km(a, b) > jump_km:
            segs.append(("trace", cur)); segs.append(("saut", [a, b])); cur = [b]
        else:
            cur.append(b)
    segs.append(("trace", cur))
    route_w = 1.8 if not mini else 1.5
    drawn = []                                         # tracé dessiné (pour que les noms de pays l'évitent)
    halo = [pe.Stroke(linewidth=route_w + (2.2 if not mini else 1.6), foreground="white", alpha=0.85), pe.Normal()]
    for kind, seg in segs:
        seg = [P(p) for p in seg]
        if kind == "trace":
            if len(seg) < 2:
                continue
            seg = _smooth(seg, tol=span * 0.0015)
            drawn.append(seg)
            xs, ys = zip(*seg)
            ax.plot(xs, ys, color=ACCENT, linewidth=route_w, solid_capstyle="round", solid_joinstyle="round",
                    path_effects=halo, zorder=3)
        else:
            seg = _arc(*seg); drawn.append(seg)
            xs, ys = zip(*seg)
            ax.plot(xs, ys, color=ACCENT, linewidth=route_w * 0.8, linestyle=(0, (2, 2)), dash_capstyle="round",
                    alpha=0.9, zorder=3)

    # étapes
    if mini:
        for p in stops:
            ax.plot(*P(p), "o", ms=3.2, color="white", mec=ACCENT, mew=1.1, zorder=4)
        if highlight is not None:
            hp = P((highlight["location"]["lon"], highlight["location"]["lat"]))
            ax.plot(*hp, "o", ms=16, color=ACCENT, alpha=0.25, mew=0, zorder=5)
            ax.plot(*hp, "o", ms=10, color=ACCENT, mec="white", mew=2.2, zorder=6)
    else:
        groups = _clusters(steps, radius_km=max(8, 0.025 * span * 111))
        shadow = [pe.SimplePatchShadow(offset=(0.6, -0.6), alpha=0.25), pe.Normal()]
        placed = []                                   # boîtes des étiquettes déjà placées (coord. pixels)
        ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        from matplotlib.transforms import Bbox
        obstacles = []                                # repères des étapes : les étiquettes les évitent
        for g in groups:
            px, py = ax.transData.transform(P(g["p"]))
            r = (9 + 1.5 * min(len(g["idx"]) - 1, 4)) / 2 * fig.dpi / 72 + 2
            obstacles.append(Bbox([[px - r, py - r], [px + r, py + r]]))
        for g in groups:
            gx, gy = P(g["p"])
            first, last = 0 in g["idx"], len(steps) - 1 in g["idx"]
            ms = 9 + 1.5 * min(len(g["idx"]) - 1, 4)
            face = INK if (first or last) else "white"
            if first or last:
                ms = max(ms, 11)
            ax.plot(gx, gy, "o", ms=ms, color=face, mec=ACCENT if not (first or last) else "white",
                    mew=2.2, zorder=6, path_effects=shadow)
            label = g["name"]
            if first and last:
                label += "  ·  départ & arrivée"
            elif first:
                label += "  ·  départ"
            elif last:
                label += "  ·  arrivée"
            if len(g["idx"]) > 1:
                label += f"  ({len(g['idx'])})"
            # placement : on essaie plusieurs positions autour du repère, sans chevauchement
            best = None
            cands = []
            for d in (9, 16, 24):
                e = d * 0.8
                cands += [(d, 0, "left", "center"), (-d, 0, "right", "center"), (0, d, "center", "bottom"),
                          (0, -d, "center", "top"), (e, e, "left", "bottom"), (-e, e, "right", "bottom"),
                          (e, -e, "left", "top"), (-e, -e, "right", "top")]
            for dx, dy, ha, va in cands:
                t = ax.annotate(label, (gx, gy), xytext=(dx, dy), textcoords="offset points", ha=ha, va=va,
                                fontsize=7.5, color=INK, family=BODY_FONT, fontweight="semibold", zorder=7,
                                path_effects=[pe.withStroke(linewidth=2.8, foreground="white")])
                bb = t.get_window_extent(renderer).expanded(1.08, 1.15)
                inside = fig.bbox.contains(bb.x0, bb.y0) and fig.bbox.contains(bb.x1, bb.y1)
                own = obstacles[groups.index(g)]
                overlap = sum(bb.overlaps(o) for o in placed) + sum(bb.overlaps(o) for o in obstacles if o is not own)
                score = overlap * 10 + (0 if inside else 100) + abs(dx) / 30   # préfère les étiquettes proches
                if best is None or score < best[0]:
                    if best:
                        best[1].remove()
                    best = (score, t, bb)
                else:
                    t.remove()
                if overlap == 0 and inside and abs(dx) < 10 and abs(dy) < 10:
                    break
            placed.append(best[2])

    # noms des pays traversés, discrets, sans recouvrir les étiquettes des étapes
    if not mini:
        from shapely.geometry import Point, MultiLineString
        vbox = box(x0, y0, x1, y1)
        lines = MultiLineString([d for d in drawn if len(d) > 1])
        inv = ax.transData.inverted()
        pstops = [Point(P(p)) for p in stops]
        for c in (c for c in world if c["vis"]):
            part = c["geom"].intersection(vbox)
            if part.is_empty:
                continue
            parts = list(part.geoms) if part.geom_type == "MultiPolygon" else [part]
            part = max(parts, key=lambda g: (sum(g.contains(q) for q in pstops), g.area))
            if part.area < 0.004 * vbox.area:
                continue
            rp = part.representative_point()
            name = COUNTRIES_FR.get(c["iso2"]) or c.get("name_fr") or c["name"]
            best = None
            grid = sorted(((fx, fy) for fx in [i * 0.03 for i in range(-8, 9)] for fy in [i * 0.03 for i in range(-8, 9)]),
                          key=lambda f: f[0] ** 2 + f[1] ** 2)
            for fs, fx, fy in [(f, x, y) for f in (9, 7.5, 6.5) for x, y in grid]:   # police réduite si pays étroit
                if best is not None:
                    break
                q = (rp.x + fx * span, rp.y + fy * span)
                if not part.contains(Point(q)):
                    continue
                t = ax.text(*q, name.upper(), ha="center", va="center", fontsize=fs, color="#B48474",
                            fontweight="bold", alpha=0.6, family=BODY_FONT, zorder=2)
                bb = t.get_window_extent(renderer).expanded(1.05, 1.2)
                (bx0, by0), (bx1, by1) = inv.transform([[bb.x0, bb.y0], [bb.x1, bb.y1]])
                lbox = box(bx0, by0, bx1, by1)
                if part.contains(lbox) and not lbox.intersects(lines) and \
                        not any(bb.overlaps(o) for o in placed + obstacles):
                    best = t; placed.append(bb); continue
                t.remove()

    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.axis("off")
    fig.savefig(out, dpi=fig.dpi, facecolor=MAP_SEA)
    plt.close(fig)


# ---------------------------------------------------------------- mise en page
CSS = """
@page { size: __W__mm __H__mm; margin: 0 }
* { box-sizing: border-box; margin: 0; padding: 0 }
body { font-family: '__BODY__', sans-serif; color: __INK__; background: __PAPER__ }
.page { width: __W__mm; height: __H__mm; position: relative; overflow: hidden; page-break-after: always; background: __PAPER__ }
img { display: block; width: 100%; height: 100%; object-fit: contain }

/* couverture */
.cover { display: flex; flex-direction: column; padding: 14mm; gap: 10mm }
.land .cover { flex-direction: row; align-items: center }
.cover .cphoto { flex: 1 1 auto; min-height: 0; min-width: 0; display: flex; align-items: center; justify-content: center }
.cover .cphoto img { width: auto; height: auto; max-width: 100%; max-height: 100% }
.cover .band { flex: 0 0 auto; color: __INK__ }
.land .cover .band { flex: 0 0 38% }
.cover h1 { font-family: '__TITLE__', serif; font-size: 40pt; line-height: 1.05; font-weight: 700 }
.cover .sub { font-size: 13pt; margin-top: 4mm; color: __MUTED__ }
.cover .dates { font-size: 10pt; letter-spacing: .18em; text-transform: uppercase; margin-top: 6mm; color: __ACCENT__ }

/* stats */
.stats { padding: 22mm 18mm }
.kicker { font-size: 8.5pt; letter-spacing: .2em; text-transform: uppercase; color: __ACCENT__; font-weight: 600 }
.stats h2 { font-family: '__TITLE__', serif; font-size: 28pt; margin: 3mm 0 4mm; line-height: 1.1 }
.stats .summary { font-size: 12pt; color: __MUTED__; max-width: 150mm; line-height: 1.5 }
.grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0; margin-top: 16mm; border-top: 1px solid __LINE__ }
.stat { padding: 9mm 0; border-bottom: 1px solid __LINE__ }
.stat .n { font-family: '__TITLE__', serif; font-size: 34pt; font-weight: 700; line-height: 1 }
.stat .l { font-size: 9pt; letter-spacing: .14em; text-transform: uppercase; color: __MUTED__; margin-top: 2mm }
.countries { margin-top: 12mm; font-size: 12pt; line-height: 1.9 }

/* carte */
.map img { position: absolute; inset: 0 }
.map .label { position: absolute; left: 12mm; top: 12mm; background: #fff; padding: 4mm 6mm; border-radius: 2mm;
  box-shadow: 0 1mm 4mm rgba(0,0,0,.12) }
.map .label .t { font-family: '__TITLE__', serif; font-size: 16pt; font-weight: 700; margin-top: 1mm }

/* étape */
.step { padding: 14mm 14mm 12mm; display: flex; flex-direction: column }
.step .zone { flex: 0 0 auto; align-self: center; position: relative; margin-bottom: 7mm }
.step .zone img, .photos img { position: absolute }
.step .col { flex: 1 1 auto; display: flex; flex-direction: column; min-height: 0; min-width: 0 }
.land .step { flex-direction: row; padding: 12mm }
.land .step .zone { margin: 0 9mm 0 0 }
.step .head { display: flex; gap: 6mm; align-items: flex-start; padding-bottom: 5mm; border-bottom: 1px solid __LINE__; margin-bottom: 6mm }
.step .head .meta { flex: 1 }
.step .num { font-size: 8.5pt; letter-spacing: .2em; text-transform: uppercase; color: __ACCENT__; font-weight: 600 }
.step h3 { font-family: '__TITLE__', serif; font-size: 21pt; line-height: 1.15; margin: 2mm 0 2.5mm; font-weight: 700 }
.step .where { font-size: 10pt; color: __MUTED__; line-height: 1.5 }
.step .mini { flex: 0 0 30mm; height: 30mm; border-radius: 50%; overflow: hidden; border: 1px solid __LINE__ }
.step .text { flex: 1 1 auto; min-height: 0; column-count: 2; column-gap: 8mm; font-size: __FS__pt; line-height: 1.5; overflow: hidden; column-fill: auto }
.step .text p { margin-bottom: 2.4mm; text-align: justify; hyphens: manual }

/* pages photo */
.wide .grid { grid-template-columns: 1fr 1fr 1fr; margin-top: 10mm }
.wide .stat { padding: 7mm 0 }
.wide .stats { padding: 16mm 18mm }

/* fin */
.end { display: flex; align-items: center; justify-content: center; text-align: center; padding: 30mm }
.end .t { font-family: '__TITLE__', serif; font-size: 30pt; font-weight: 700 }
.end .s { color: __MUTED__; margin-top: 4mm; font-size: 11pt }
"""


def relire(steps, out_pdf, recoller=False, espaces=False, verifier=False, corriger=False, api_publique=False, ignores=None):
    """Nettoie / vérifie les récits avant la mise en page. Écrit un rapport HTML si --verifier/--corriger."""
    import texte
    sections, tool = [], None
    if verifier or corriger:
        try:
            tool = texte.outil(api_publique)
        except Exception as e:
            print("Correcteur indisponible (LanguageTool) :", e, file=sys.stderr)
            print("-> installez Java 17+ et `pip install language_tool_python`, ou ajoutez --api-publique.", file=sys.stderr)
    mots_ign = texte.mots_ignores(ignores) if ignores else set()
    try:
        for s in steps:
            desc, ces, rem, n_esp = s.get("description") or "", [], [], 0
            if recoller:
                desc, ces = texte.recoller_cesures(desc)
            if espaces:
                desc, n_esp = texte.normaliser_espaces(desc)
            if tool is not None:
                desc, rem = texte.verifier(desc, tool, mots_ign, corriger)
            s["description"] = desc
            sections.append((s.get("display_name") or s.get("name") or "", rem, ces, n_esp))
    finally:
        if tool is not None:
            tool.close()
    if recoller:
        print(f"Césures recollées ou conservées : {sum(len(x[2]) for x in sections)}")
    if espaces:
        print(f"Espaces corrigées : {sum(x[3] for x in sections)}")
    if tool is not None or recoller or espaces:
        chemin = Path(out_pdf).with_name(Path(out_pdf).stem + " - relecture.html")
        n = texte.rapport_html(sections, chemin)
        print(f"Rapport de relecture : {chemin} ({n} remarque{'s' if n > 1 else ''})")


def build(folder, out_pdf, n_steps=None, page_w=210, page_h=280, relecture=None):
    folder = Path(folder)
    trip, steps, route = load_trip(folder)
    if relecture and any(relecture.get(k) for k in ("recoller", "espaces", "verifier", "corriger")):
        relire(steps, out_pdf, **relecture)
    tz = trip.get("timezone_id") or "Europe/Paris"
    all_steps = steps
    work = Path(tempfile.mkdtemp(prefix="album_"))
    landscape = page_w / page_h > 1.15
    # tailles (texte, marges) proportionnelles au petit côté de la page ; 21 cm = référence
    k = max(0.72, min(1.35, min(page_w, page_h) / 210))
    kt = max(0.9, min(1.15, k))   # le texte du récit varie moins, pour rester lisible

    # ---- photos
    for s in all_steps:
        s["_imgs"] = [prep_image(p, work) for p in s["_photos"]]
    n_photos = sum(len(s["_imgs"]) for s in all_steps)

    sel = all_steps[:n_steps] if n_steps else all_steps
    visited = []
    for s in all_steps:
        cc = s["location"].get("country_code")
        if cc and cc not in visited:
            visited.append(cc)

    # ---- couverture : photo de couverture Polarsteps si on la retrouve, sinon 1re photo paysage
    cover = None
    cuuid = (trip.get("cover_photo") or {}).get("uuid") or ""
    cover_key = os.path.basename(trip.get("cover_photo_path") or "").split("_")[0]
    for s in all_steps:
        for p, sz in s["_imgs"]:
            if cover_key and p.stem == cover_key or cuuid and p.stem == cuuid:
                cover = p
    if cover is None:
        # page paysage : photo à côté du titre -> photo portrait ; sinon photo paysage au-dessus
        cands = [(p, sz) for s in all_steps for p, sz in s["_imgs"] if (sz[1] >= sz[0]) == landscape] or \
                [(p, sz) for s in all_steps for p, sz in s["_imgs"]]
        cover = cands[0][0] if cands else None

    d0, _ = fr_date(all_steps[0]["start_time"], all_steps[0].get("timezone_id"))
    d1, _ = fr_date(all_steps[-1]["start_time"], all_steps[-1].get("timezone_id"))
    first = dt.datetime.fromtimestamp(all_steps[0]["start_time"]).date()
    last = dt.datetime.fromtimestamp(all_steps[-1]["start_time"]).date()
    days = (last - first).days + 1
    title = trip.get("name", "Mon voyage")
    pages = []

    pages.append(f"""<section class="page cover">{f'<div class="cphoto"><img src="{cover.name}"></div>' if cover else ''}
      <div class="band"><h1>{esc(title)}</h1>
      {f'<div class="sub">{esc(trip.get("summary"))}</div>' if trip.get("summary") else ''}
      <div class="dates">{d0} — {d1}</div></div></section>""")

    km = round(trip.get("total_km") or 0)
    ctry = " · ".join(f"{flag(c)} {COUNTRIES_FR.get(c, c)}" for c in visited)
    pages.append(
      f"""<section class="page stats"><div class="kicker">Le voyage en chiffres</div>
      <h2>{esc(title)}</h2><div class="summary">{esc(trip.get("summary") or "")}</div>
      <div class="grid">
        <div class="stat"><div class="n">{days}</div><div class="l">jours</div></div>
        <div class="stat"><div class="n">{f"{km:,}".replace(",", " ")}</div><div class="l">kilomètres</div></div>
        <div class="stat"><div class="n">{len(visited)}</div><div class="l">pays</div></div>
        <div class="stat"><div class="n">{len(all_steps)}</div><div class="l">étapes</div></div>
        <div class="stat"><div class="n">{n_photos}</div><div class="l">photos</div></div>
        <div class="stat"><div class="n">{len([s for s in all_steps if s.get('description')])}</div><div class="l">récits</div></div>
      </div><div class="countries">{ctry}</div></section>""")

    draw_map(route, all_steps, work / "map.png", size=(page_w / 25.4, page_h / 25.4), visited=visited)
    pages.append(f"""<section class="page map"><img src="map.png">
      <div class="label"><div class="kicker">L'itinéraire</div><div class="t">{f"{km:,}".replace(",", " ")} km · {len(all_steps)} étapes</div></div></section>""")

    for s in sel:
        idx = all_steps.index(s) + 1
        mini = work / f"mini_{s['id']}.png"
        draw_map(route, all_steps, mini, highlight=s, size=(2, 2), mini=True, visited=visited)
        date, _ = fr_date(s["start_time"], s.get("timezone_id"))
        loc = s["location"]
        cc = loc.get("country_code")
        w = WEATHER.get(s.get("weather_condition") or "", "")
        temp = f" · {w} {s['weather_temperature']}°C" if s.get("weather_temperature") is not None else ""
        photos = json.dumps([{"src": p.name, "r": round(w / h, 5)} for p, (w, h) in s["_imgs"]])
        pages.append(f"""<section class="page step" data-step="{idx}">
          {f"<div class='zone' data-photos='{esc(photos)}'></div>" if s["_imgs"] else ''}
          <div class="col"><div class="head"><div class="meta"><div class="num">Étape {idx} · {date}</div>
            <h3>{esc(s.get("display_name") or s.get("name"))}</h3>
            <div class="where">{flag(cc)} {esc(loc.get("name"))}, {esc(COUNTRIES_FR.get(cc, loc.get("detail")))}{temp}</div></div>
            <div class="mini"><img src="{mini.name}"></div></div>
          <div class="text">{paragraphs(s.get("description"))}</div></div></section>""")

    pages.append(f"""<section class="page end"><div><div class="t">Fin du voyage</div>
      <div class="s">{d0} — {d1}</div></div></section>""")

    # tailles (texte, marges) proportionnelles au petit côté de la page ; 21 cm = référence
    css = re.sub(r"(\d+(?:\.\d+)?)(pt|mm)\b", lambda m: f"{float(m.group(1)) * k:.2f}{m.group(2)}", CSS)
    css = (css.replace("__W__", str(page_w)).replace("__H__", str(page_h)).replace("__BODY__", BODY_FONT)
           .replace("__TITLE__", TITLE_FONT).replace("__INK__", INK).replace("__MUTED__", MUTED)
           .replace("__LINE__", LINE).replace("__ACCENT__", ACCENT).replace("__PAPER__", PAPER).replace("__FS__", f"{9.5 * kt:.2f}"))
    doc = f"<!doctype html><html lang='fr'><meta charset='utf-8'><style>{_font_faces()}{css}</style><body class='{"land wide" if landscape else ("wide" if page_w / page_h >= 0.9 else "")}'>{''.join(pages)}</body></html>"
    (work / "album.html").write_text(doc)

    # ---- rendu + ajustement automatique des textes trop longs
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto((work / "album.html").as_uri())
        pg.wait_for_load_state("networkidle")
        report = pg.evaluate("""([land, k, kt, pageCost, pw, ph]) => {
          const MM = 96 / 25.4, out = [];

          // Photos entières : rangées justifiées, chaque cadre aux proportions exactes de sa photo
          function justified(ratios, W, H, gap) {
            const n = ratios.length; let best = null;
            for (let mask = 0; mask < (1 << (n - 1)); mask++) {
              const rows = [[0]];
              for (let i = 1; i < n; i++) { if (mask & (1 << (i - 1))) rows.push([i]); else rows[rows.length - 1].push(i); }
              let hs = rows.map(r => (W - gap * (r.length - 1)) / r.reduce((a, i) => a + ratios[i], 0));
              const avail = H - gap * (rows.length - 1), tot = hs.reduce((a, b) => a + b, 0);
              const sc = Math.min(1, avail / tot); hs = hs.map(h => h * sc);
              let area = 0; rows.forEach((r, j) => r.forEach(i => area += hs[j] * hs[j] * ratios[i]));
              if (!best || area > best.area) best = {area, rows, hs};
            }
            const {rows, hs} = best, boxes = [];
            let y = (H - hs.reduce((a, b) => a + b, 0) - gap * (rows.length - 1)) / 2;
            rows.forEach((r, j) => {
              const h = hs[j], rw = r.reduce((a, i) => a + h * ratios[i], 0) + gap * (r.length - 1);
              let x = (W - rw) / 2;
              r.forEach(i => { boxes[i] = [x, y, h * ratios[i], h]; x += h * ratios[i] + gap; });
              y += h + gap;
            });
            return {cov: best.area / (W * H), boxes};
          }
          // regroupement des photos restantes en pages de 1 à 4 (programmation dynamique)
          function chunk(photos, W, H, gap) {
            const n = photos.length, best = [[0, []]];
            for (let i = 1; i <= n; i++) {
              best[i] = null;
              for (let sz = 1; sz <= Math.min(4, i); sz++) {
                const grp = photos.slice(i - sz, i);
                const sc = best[i - sz][0] + justified(grp.map(p => p.r), W, H, gap).cov - pageCost;
                if (!best[i] || sc > best[i][0]) best[i] = [sc, best[i - sz][1].concat([grp])];
              }
            }
            return n ? best[n][1] : [];
          }
          const mkImg = (p, b, unit) => {
            const im = document.createElement('img'); im.src = p.src;
            Object.assign(im.style, {left: b[0] + unit, top: b[1] + unit, width: b[2] + unit, height: b[3] + unit});
            return im;
          };
          function photoPage(grp) {
            const m = 10 * k, gap = 4 * k, sec = document.createElement('section');
            sec.className = 'page photos';
            const L = justified(grp.map(p => p.r), pw - 2 * m, ph - 2 * m, gap);
            grp.forEach((p, i) => { const b = L.boxes[i]; sec.append(mkImg(p, [b[0] + m, b[1] + m, b[2], b[3]], 'mm')); });
            return sec;
          }

          const steps = [...document.querySelectorAll('.step')], queue = [...steps];
          while (queue.length) {
            const page = queue.shift();
            const t = page.querySelector('.text'), col = page.querySelector('.col'), zone = page.querySelector('.zone');
            const photos = zone ? JSON.parse(zone.dataset.photos) : [];
            const cols = () => { t.style.columnCount = Math.max(1, Math.round(t.clientWidth / MM / (85 * k))); };
            const over = () => { cols(); return t.scrollWidth > t.clientWidth + 2 || t.scrollHeight > t.clientHeight + 2
                                               || page.scrollHeight > page.clientHeight + 2 || page.scrollWidth > page.clientWidth + 2; };
            // Zone photo de la page texte : place maximale = hauteur (portrait) ou % de largeur (paysage).
            // On y met le plus de photos possible (jusqu'à 4) tant que chacune reste assez grande.
            let size = land ? 58 : 220, nOn = 0;
            const min = land ? 30 : 50 * k, stepv = land ? 3 : 5, minSide = 38 * k * MM, gap = 3 * k * MM;
            const layoutZone = () => {
              if (!zone) return;
              zone.replaceChildren(); zone.style.width = zone.style.height = '0px';
              const W = land ? page.clientWidth * size / 100 : col.clientWidth;
              const H = land ? col.clientHeight : size * MM;
              let L = null; nOn = 1;
              for (let n = Math.min(4, photos.length); n >= 1; n--) {
                const c = justified(photos.slice(0, n).map(p => p.r), W, H, gap);
                if (c.boxes.every(b => Math.min(b[2], b[3]) >= minSide) || n === 1) { L = c; nOn = n; break; }
              }
              const x0 = Math.min(...L.boxes.map(b => b[0])), y0 = Math.min(...L.boxes.map(b => b[1]));
              const x1 = Math.max(...L.boxes.map(b => b[0] + b[2])), y1 = Math.max(...L.boxes.map(b => b[1] + b[3]));
              zone.style.width = (x1 - x0) + 'px'; zone.style.height = (y1 - y0) + 'px';
              photos.slice(0, nOn).forEach((p, i) => { const b = L.boxes[i]; zone.append(mkImg(p, [b[0] - x0, b[1] - y0, b[2], b[3]], 'px')); });
            };
            layoutZone();
            while (zone && over() && size > min) { size -= stepv; layoutZone(); }
            let fs = parseFloat(t.style.fontSize) || 9.5 * kt;
            while (over() && fs > 8.5 * kt) { fs -= 0.25; t.style.fontSize = fs + 'pt'; }
            if (zone) page.dataset.rest = JSON.stringify(photos.slice(nOn));
            // texte encore trop long : la suite passe sur une page "(suite)"
            if (over()) {
              const cont = document.createElement('section');
              cont.className = 'page step cont'; cont.dataset.step = page.dataset.step.split(' (')[0] + ' (suite)';
              const head = page.querySelector('.head').cloneNode(true);
              const num = head.querySelector('.num'); if (!num.textContent.endsWith(' · suite')) num.textContent += ' · suite';
              const col2 = document.createElement('div'); col2.className = 'col';
              const t2 = document.createElement('div'); t2.className = 'text'; t2.style.fontSize = fs + 'pt';
              col2.append(head, t2); page.after(cont);
              // les photos restantes accompagnent aussi la page "suite"
              const rest = photos.slice(nOn);
              if (rest.length) {
                const z2 = document.createElement('div'); z2.className = 'zone';
                z2.dataset.photos = JSON.stringify(rest); cont.append(z2);
                page.dataset.rest = '[]';
              }
              cont.append(col2);
              while (over()) {
                const ps = t.querySelectorAll('p');
                const last = ps[ps.length - 1];
                if (ps.length > 1) { t2.prepend(last); continue; }
                // un seul paragraphe trop long : on le coupe entre deux mots
                const words = last.textContent.split(' ');
                const moved = [];
                while (over() && words.length > 1) { moved.unshift(words.pop()); last.textContent = words.join(' '); }
                const p2 = document.createElement('p'); p2.textContent = moved.join(' '); t2.prepend(p2);
                break;
              }
              queue.unshift(cont);
            }
            out.push({step: page.dataset.step, photos_page_texte: zone ? nOn + '/' + photos.length : '-', fs: +fs.toFixed(2), overflow: over()});
          }
          // photos restantes : pages photo juste après le texte de l'étape (et ses pages "suite")
          for (const page of document.querySelectorAll('.step')) {
            const rest = JSON.parse(page.dataset.rest || '[]');
            if (!rest.length) continue;
            let anchor = page;
            while (anchor.nextElementSibling && anchor.nextElementSibling.classList.contains('cont')) anchor = anchor.nextElementSibling;
            const m = 10 * k;
            for (const grp of chunk(rest, pw - 2 * m, ph - 2 * m, 4 * k)) { const sec = photoPage(grp); anchor.after(sec); anchor = sec; }
          }
          return out;
        }""", [landscape, k, kt, PAGE_COST, page_w, page_h])
        pg.wait_for_load_state("networkidle")
        pg.pdf(path=str(out_pdf), width=f"{page_w}mm", height=f"{page_h}mm", print_background=True)
        b.close()
    return report, work


def chemin_libre(chemin):
    """album.pdf existe déjà -> album_1.pdf, puis album_2.pdf… (rien n'est jamais écrasé)."""
    p = Path(chemin)
    if not p.exists():
        return p
    i = 1
    while (p.with_name(f"{p.stem}_{i}{p.suffix}")).exists():
        i += 1
    return p.with_name(f"{p.stem}_{i}{p.suffix}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description="Export Polarsteps -> album PDF importable dans Canva.",
        epilog="Formats : " + " | ".join(f"{k} = {v[2]}" for k, v in FORMATS.items())
               + " | ou dimensions libres en mm, ex. 200x250.")
    ap.add_argument("trip_dir", nargs="?", help="dossier du voyage (contient trip.json)")
    ap.add_argument("out_pdf", nargs="?", default="album.pdf")
    ap.add_argument("--steps", type=int, default=None, help="ne garder que les N premières étapes (test)")
    ap.add_argument("-f", "--format", default="portrait",
                    help="format de l'album : nom (portrait, paysage, carre, a4...) ou LxH en mm (défaut : portrait)")
    ap.add_argument("--formats", action="store_true", help="afficher les formats disponibles")
    rl = ap.add_argument_group("relecture des récits (désactivée par défaut)")
    rl.add_argument("--recoller-cesures", action="store_true",
                    help="supprimer les tirets de fin de ligne qui coupent les mots (garde États-Unis, peut-être…)")
    rl.add_argument("--normaliser-espaces", action="store_true",
                    help="espaces à la française : « coucou ! », « (texte) », une seule espace entre les mots…")
    rl.add_argument("--verifier", action="store_true",
                    help="vérifier orthographe, grammaire et typographie (LanguageTool) : rapport HTML, texte inchangé")
    rl.add_argument("--corriger", action="store_true",
                    help="comme --verifier, et appliquer les corrections sûres dans l'album")
    rl.add_argument("--api-publique", action="store_true",
                    help="utiliser LanguageTool en ligne au lieu d'une installation locale (le texte est envoyé à leurs serveurs)")
    rl.add_argument("--mots-ignores", default=None,
                    help="fichier texte : un mot par ligne à ne jamais signaler (noms propres, mots locaux)")
    a = ap.parse_args()
    if a.formats or not a.trip_dir:
        print("Formats disponibles (--format) :")
        for k, (fw, fh, label) in FORMATS.items():
            print(f"  {k:<12} {label}")
        print("  LxH          dimensions libres en mm, ex. 200x250")
        if not a.trip_dir:
            print("\nUsage : python3 polarsteps_album.py <dossier_du_voyage> [sortie.pdf] [--format carre]")
        sys.exit(0)
    w, h = parse_format(a.format)
    sortie = chemin_libre(a.out_pdf)
    if str(sortie) != a.out_pdf:
        print(f"{a.out_pdf} existe déjà : export vers {sortie}")
    relecture = {"recoller": a.recoller_cesures, "espaces": a.normaliser_espaces, "verifier": a.verifier, "corriger": a.corriger,
                 "api_publique": a.api_publique, "ignores": a.mots_ignores}
    rep, work = build(a.trip_dir, sortie, a.steps, w, h, relecture)
    for r in rep:
        print(r)
    print("OK ->", sortie, "| fichiers de travail :", work)
