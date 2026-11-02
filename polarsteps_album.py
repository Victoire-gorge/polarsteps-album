#!/usr/bin/env python3
"""
Polarsteps -> album PDF (importable et modifiable dans Canva).

Usage :
  python3 polarsteps_album.py <dossier_du_voyage> <sortie.pdf> [--format carre] [--steps 3]
  python3 polarsteps_album.py --formats      # liste des formats

<dossier_du_voyage> = le dossier du voyage dans l'export Polarsteps
(celui qui contient trip.json, locations.json et un sous-dossier par étape).
"""
import argparse, datetime as dt, html, json, math, os, re, sys, tempfile, warnings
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
TITLE_FONT = "Lora"     # existe dans Canva
BODY_FONT = "Inter"     # existe dans Canva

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


def prep_image(src: Path, out_dir: Path, max_px=2000):
    out = out_dir / (src.stem.split("_")[0] + ".jpg")
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    im.thumbnail((max_px, max_px))
    im.save(out, "JPEG", quality=85, optimize=True)
    return out, im.size


# ---------------------------------------------------------------- cartes
def _world():
    import geopandas as gpd
    return gpd.read_file(gpd.datasets.get_path("naturalearth_lowres"))


def draw_map(route, steps, out, highlight=None, size=(7, 8.5), mini=False, visited=()):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    pts = route or [(s["location"]["lon"], s["location"]["lat"]) for s in steps]
    lons = [p[0] for p in pts] + [s["location"]["lon"] for s in steps]
    lats = [p[1] for p in pts] + [s["location"]["lat"] for s in steps]
    x0, x1, y0, y1 = min(lons), max(lons), min(lats), max(lats)
    # cadrage au ratio de l'image
    pad = 0.12 * max(x1 - x0, y1 - y0, 1)
    x0, x1, y0, y1 = x0 - pad, x1 + pad, y0 - pad, y1 + pad
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    ratio = size[0] / size[1]
    w, h = x1 - x0, y1 - y0
    if w / h > ratio:
        h = w / ratio
    else:
        w = h * ratio
    x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2

    fig = plt.figure(figsize=size, dpi=300 if not mini else 250)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_facecolor("#DCEBF2")
    world = _world()
    # pays traversés : nom anglais fourni par Polarsteps (location.detail)
    names = {s["location"].get("detail") for s in steps}
    world["vis"] = world["name"].isin(names)
    world[~world["vis"]].plot(ax=ax, color="#F4F1EA", edgecolor="#C9C3B6", linewidth=0.5 if not mini else 0.6)
    world[world["vis"]].plot(ax=ax, color="#FBE3D9", edgecolor="#C9C3B6", linewidth=0.5 if not mini else 0.6)
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=ACCENT, linewidth=1.6 if not mini else 2.2, solid_capstyle="round", alpha=0.95)
    for i, s in enumerate(steps):
        lx, ly = s["location"]["lon"], s["location"]["lat"]
        if mini:
            if s is highlight:
                continue
            ax.plot(lx, ly, "o", ms=3, color="white", mec=ACCENT, mew=1)
        else:
            ax.plot(lx, ly, "o", ms=5, color="white", mec=ACCENT, mew=1.4, zorder=5)
    if highlight is not None:
        lx, ly = highlight["location"]["lon"], highlight["location"]["lat"]
        ax.plot(lx, ly, "o", ms=11, color=ACCENT, mec="white", mew=2.2, zorder=6)
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.axis("off")
    fig.savefig(out, dpi=fig.dpi, facecolor="#DCEBF2")
    plt.close(fig)


# ---------------------------------------------------------------- mise en page
def photo_page(imgs, landscape_page=False):
    """imgs: liste de (chemin, (w,h)). Renvoie le HTML d'une page de photos (1 à 4)."""
    n = len(imgs)
    cells = [f'<div class="ph"><img src="{p.name}"></div>' for p, _ in imgs]
    if n == 1:
        cls = "g1"
    elif n == 2:
        land = all(w >= h for _, (w, h) in imgs)
        cls = "g2v" if land and not landscape_page else "g2h"
    elif n == 3:
        cls = "g3l" if landscape_page else "g3"
    else:
        cls = "g4"
    return f'<section class="page photos {cls}">{"".join(cells)}</section>'


def chunk(lst):
    """Répartit les photos en pages de 1 à 4, en évitant une photo seule à la fin."""
    out, i = [], 0
    while i < len(lst):
        rest = len(lst) - i
        k = 4 if rest > 5 or rest == 4 else (3 if rest == 5 or rest == 3 else rest)
        out.append(lst[i:i + k]); i += k
    return out


CSS = """
@page { size: __W__mm __H__mm; margin: 0 }
* { box-sizing: border-box; margin: 0; padding: 0 }
body { font-family: '__BODY__', sans-serif; color: __INK__; background: __PAPER__ }
.page { width: __W__mm; height: __H__mm; position: relative; overflow: hidden; page-break-after: always; background: __PAPER__ }
img { display: block; width: 100%; height: 100%; object-fit: cover }

/* couverture */
.cover img { position: absolute; inset: 0 }
.cover .band { position: absolute; left: 0; right: 0; bottom: 0; padding: 16mm 16mm 18mm;
  background: linear-gradient(to top, rgba(0,0,0,.72), rgba(0,0,0,0)); color: #fff }
.cover h1 { font-family: '__TITLE__', serif; font-size: 40pt; line-height: 1.05; font-weight: 700 }
.cover .sub { font-size: 13pt; margin-top: 4mm; opacity: .95 }
.cover .dates { font-size: 10pt; letter-spacing: .18em; text-transform: uppercase; margin-top: 6mm; opacity: .9 }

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
.step .hero { flex: 0 0 auto; border-radius: 1.5mm; overflow: hidden; margin-bottom: 7mm }
.step .col { flex: 1 1 auto; display: flex; flex-direction: column; min-height: 0; min-width: 0 }
.land .step { flex-direction: row; padding: 12mm }
.land .step .hero { height: auto !important; margin: 0 9mm 0 0 }
.step .head { display: flex; gap: 6mm; align-items: flex-start; padding-bottom: 5mm; border-bottom: 1px solid __LINE__; margin-bottom: 6mm }
.step .head .meta { flex: 1 }
.step .num { font-size: 8.5pt; letter-spacing: .2em; text-transform: uppercase; color: __ACCENT__; font-weight: 600 }
.step h3 { font-family: '__TITLE__', serif; font-size: 21pt; line-height: 1.15; margin: 2mm 0 2.5mm; font-weight: 700 }
.step .where { font-size: 10pt; color: __MUTED__; line-height: 1.5 }
.step .mini { flex: 0 0 30mm; height: 30mm; border-radius: 50%; overflow: hidden; border: 1px solid __LINE__ }
.step .text { flex: 1 1 auto; min-height: 0; column-count: 2; column-gap: 8mm; font-size: __FS__pt; line-height: 1.5; overflow: hidden; column-fill: auto }
.step .text p { margin-bottom: 2.4mm; text-align: left; hyphens: auto }

/* pages photo */
.photos { padding: 10mm; display: grid; gap: 4mm }
.photos .ph { overflow: hidden; border-radius: 1.5mm }
.g1 { grid-template: 1fr / 1fr }
.g2v { grid-template: 1fr 1fr / 1fr }
.g2h { grid-template: 1fr / 1fr 1fr }
.g3 { grid-template: 1.4fr 1fr / 1fr 1fr } .g3 .ph:first-child { grid-column: 1 / 3 }
.g4 { grid-template: 1fr 1fr / 1fr 1fr }
.g3l { grid-template: 1fr 1fr / 1.5fr 1fr } .g3l .ph:first-child { grid-row: 1 / 3 }
.wide .grid { grid-template-columns: 1fr 1fr 1fr; margin-top: 10mm }
.wide .stat { padding: 7mm 0 }
.wide .stats { padding: 16mm 18mm }

/* fin */
.end { display: flex; align-items: center; justify-content: center; text-align: center; padding: 30mm }
.end .t { font-family: '__TITLE__', serif; font-size: 30pt; font-weight: 700 }
.end .s { color: __MUTED__; margin-top: 4mm; font-size: 11pt }
"""


def build(folder, out_pdf, n_steps=None, page_w=210, page_h=280):
    folder = Path(folder)
    trip, steps, route = load_trip(folder)
    tz = trip.get("timezone_id") or "Europe/Paris"
    all_steps = steps
    work = Path(tempfile.mkdtemp(prefix="album_"))
    landscape = page_w / page_h > 1.15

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
        cands = [(p, sz) for s in all_steps for p, sz in s["_imgs"] if sz[1] >= sz[0]] or \
                [(p, sz) for s in all_steps for p, sz in s["_imgs"]]
        cover = cands[0][0] if cands else None

    d0, _ = fr_date(all_steps[0]["start_time"], all_steps[0].get("timezone_id"))
    d1, _ = fr_date(all_steps[-1]["start_time"], all_steps[-1].get("timezone_id"))
    first = dt.datetime.fromtimestamp(all_steps[0]["start_time"]).date()
    last = dt.datetime.fromtimestamp(all_steps[-1]["start_time"]).date()
    days = (last - first).days + 1
    title = trip.get("name", "Mon voyage")
    pages = []

    pages.append(f"""<section class="page cover">{f'<img src="{cover.name}">' if cover else ''}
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
        imgs = list(s["_imgs"])
        desc_len = len(s.get("description") or "")
        # au-delà d'une certaine longueur de texte (selon la surface de la page), la photo
        # principale passe dans les pages photos pour laisser toute la place au récit
        hero_max = 2600 * (page_w * page_h) / (210 * 280) * (1.25 if landscape else 1)
        hero = imgs.pop(0) if imgs and desc_len <= hero_max else None
        pages.append(f"""<section class="page step" data-step="{idx}">
          {f'<div class="hero"><img src="{hero[0].name}"></div>' if hero else ''}
          <div class="col"><div class="head"><div class="meta"><div class="num">Étape {idx} · {date}</div>
            <h3>{esc(s.get("display_name") or s.get("name"))}</h3>
            <div class="where">{flag(cc)} {esc(loc.get("name"))}, {esc(COUNTRIES_FR.get(cc, loc.get("detail")))}{temp}</div></div>
            <div class="mini"><img src="{mini.name}"></div></div>
          <div class="text">{paragraphs(s.get("description"))}</div></div></section>""")
        for grp in chunk(imgs):
            pages.append(photo_page(grp, landscape))

    pages.append(f"""<section class="page end"><div><div class="t">Fin du voyage</div>
      <div class="s">{d0} — {d1}</div></div></section>""")

    # tailles (texte, marges) proportionnelles au petit côté de la page ; 21 cm = référence
    k = max(0.72, min(1.35, min(page_w, page_h) / 210))
    kt = max(0.9, min(1.15, k))   # le texte du récit varie moins, pour rester lisible
    css = re.sub(r"(\d+(?:\.\d+)?)(pt|mm)\b", lambda m: f"{float(m.group(1)) * k:.2f}{m.group(2)}", CSS)
    css = (css.replace("__W__", str(page_w)).replace("__H__", str(page_h)).replace("__BODY__", BODY_FONT)
           .replace("__TITLE__", TITLE_FONT).replace("__INK__", INK).replace("__MUTED__", MUTED)
           .replace("__LINE__", LINE).replace("__ACCENT__", ACCENT).replace("__PAPER__", PAPER).replace("__FS__", f"{9.5 * kt:.2f}"))
    doc = f"<!doctype html><html lang='fr'><meta charset='utf-8'><style>{css}</style><body class='{"land wide" if landscape else ("wide" if page_w / page_h >= 0.9 else "")}'>{''.join(pages)}</body></html>"
    (work / "album.html").write_text(doc)

    # ---- rendu + ajustement automatique des textes trop longs
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto((work / "album.html").as_uri())
        pg.wait_for_load_state("networkidle")
        report = pg.evaluate("""([land, k, kt]) => {
          const MM = 96 / 25.4, out = [];
          const queue = [...document.querySelectorAll('.step')];
          while (queue.length) {
            const page = queue.shift();
            const t = page.querySelector('.text'), h = page.querySelector('.hero');
            const cols = () => { t.style.columnCount = Math.max(1, Math.round(t.clientWidth / MM / (85 * k))); };
            const over = () => { cols(); return t.scrollWidth > t.clientWidth + 2 || t.scrollHeight > t.clientHeight + 2
                                               || page.scrollHeight > page.clientHeight + 2 || page.scrollWidth > page.clientWidth + 2; };
            let size = land ? 58 : 200;            // % de largeur (paysage) ou mm de hauteur (portrait)
            const min = land ? 30 : 45 * k, stepv = land ? 3 : 5;
            const apply = () => { if (!h) return; if (land) h.style.flex = '0 0 ' + size + '%'; else h.style.height = size + 'mm'; };
            apply();
            while (h && over() && size > min) { size -= stepv; apply(); }
            let fs = parseFloat(t.style.fontSize) || 9.5 * kt;
            while (over() && fs > 8.5 * kt) { fs -= 0.25; t.style.fontSize = fs + 'pt'; }
            // texte encore trop long : la suite passe sur une page "(suite)"
            if (over()) {
              const cont = document.createElement('section');
              cont.className = 'page step cont'; cont.dataset.step = page.dataset.step.split(' (')[0] + ' (suite)';
              const head = page.querySelector('.head').cloneNode(true);
              const num = head.querySelector('.num'); if (!num.textContent.endsWith(' · suite')) num.textContent += ' · suite';
              const col = document.createElement('div'); col.className = 'col';
              const t2 = document.createElement('div'); t2.className = 'text'; t2.style.fontSize = fs + 'pt';
              col.append(head, t2); cont.append(col); page.after(cont);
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
            out.push({step: page.dataset.step, hero: h ? Math.round(size) + (land ? '%' : 'mm') : '-', fs: +fs.toFixed(2), overflow: over()});
          }
          return out;
        }""", [landscape, k, kt])
        pg.pdf(path=str(out_pdf), width=f"{page_w}mm", height=f"{page_h}mm", print_background=True)
        b.close()
    return report, work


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
    rep, work = build(a.trip_dir, a.out_pdf, a.steps, w, h)
    for r in rep:
        print(r)
    print("OK ->", a.out_pdf, "| fichiers de travail :", work)
