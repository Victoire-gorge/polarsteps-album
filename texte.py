"""
Nettoyage et vérification des récits avant mise en page.

- recoller_cesures() : supprime les tirets de césure en fin de ligne (« mon-⏎tagne » -> « montagne »)
  en gardant les vrais traits d'union (« États-Unis », « peut-être », « dis-moi »).
- verifier() : correcteur orthographe / grammaire / typographie avec LanguageTool
  (rapport HTML, et corrections automatiques sur option).
"""
import html
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

# mots qui suivent un trait d'union sans être des césures : dis-moi, a-t-il, celui-ci, là-bas...
SUFFIXES = {"moi", "toi", "lui", "nous", "vous", "leur", "leurs", "y", "en", "le", "la", "les", "ci", "là", "bas",
            "t", "il", "ils", "elle", "elles", "on", "je", "tu", "même", "mêmes", "dessus", "dessous", "dedans"}
CESURE = re.compile(r"(\w+)-[ \t]*\r?\n[ \t]*(\w+)")


@lru_cache(maxsize=1)
def dictionnaire():
    """Mots français connus (pyspellchecker). Ensemble vide si la bibliothèque manque."""
    try:
        from spellchecker import SpellChecker
        return frozenset(SpellChecker(language="fr").word_frequency.dictionary.keys())
    except Exception:
        return frozenset()


def recoller_cesures(texte, dico=None):
    """« mot-⏎suite » -> « motsuite » ou « mot-suite » selon le cas. Renvoie (texte, [(avant, après)])."""
    if not texte:
        return texte, []
    texte = unicodedata.normalize("NFC", texte).replace("­", "")      # tirets conditionnels invisibles
    dico = dictionnaire() if dico is None else dico
    # le texte lui-même renseigne : un composé écrit ailleurs avec tiret, ou un mot écrit ailleurs d'un seul tenant
    composes = {m.lower() for m in re.findall(r"\w+(?:-\w+)+", CESURE.sub(" ", texte))}
    mots = {m.lower() for m in re.findall(r"\w+", CESURE.sub(" ", texte))}
    changements = []

    def choix(m):
        a, b = m.group(1), m.group(2)
        colle, tiret = a + b, f"{a}-{b}"
        if tiret.lower() in dico or tiret.lower() in composes:
            res = tiret                                    # peut-être, porte-monnaie
        elif b[:1].isupper():
            res = tiret                                    # États-Unis, Jean-Pierre, Paksé-Thateng
        elif b.lower() in SUFFIXES:
            res = tiret                                    # dis-moi, a-t-il, arc-en-ciel
        elif a.lower() == b.lower():
            res = tiret                                    # mots redoublés : tuk-tuk, pousse-pousse
        elif colle.lower() in dico or colle.lower() in mots:
            res = colle                                    # beau-⏎coup -> beaucoup
        elif a.lower() in dico and b.lower() in dico and len(a) > 2 and len(b) > 2:
            res = tiret                                    # deux vrais mots : probablement un composé
        else:
            res = colle                                    # par défaut : c'était une césure
        changements.append((m.group(0).replace("\n", "⏎"), res))
        return res

    return CESURE.sub(choix, texte), changements


# ---------------------------------------------------------------- correcteur
IGNORE_REGLES = {"WHITESPACE_RULE"}           # règles jamais appliquées automatiquement
TYPES_AUTO = {"misspelling", "typographical", "grammar"}


def outil(api_publique=False):
    """LanguageTool : local (Java ≥ 17, ~250 Mo téléchargés au 1er lancement) ou API publique en ligne
    (le texte est alors envoyé aux serveurs de LanguageTool)."""
    import language_tool_python as ltp
    return ltp.LanguageToolPublicAPI("fr") if api_publique else ltp.LanguageTool("fr")


def mots_ignores(chemin):
    p = Path(chemin)
    if not p.exists():
        return set()
    return {l.strip().lower() for l in p.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")}


def _sans_accents(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _ajoute_seulement_des_accents(mot, sugg):
    """Etats -> États : oui. Paksé -> Pakse : non (on n'enlève jamais un accent à un nom propre)."""
    return (_sans_accents(mot).lower() == _sans_accents(sugg).lower()
            and len(unicodedata.normalize("NFD", sugg)) > len(unicodedata.normalize("NFD", mot)))


def verifier(texte, tool, ignores=frozenset(), corriger=False):
    """Renvoie (texte éventuellement corrigé, [remarques]). Une remarque = dict(message, extrait, suggestions, appliquee)."""
    if not texte or not texte.strip():
        return texte, []
    remarques, a_appliquer = [], []
    for m in tool.check(texte):
        mot = texte[m.offset:m.offset + m.errorLength]
        if mot.lower() in ignores:
            continue
        sugg = list(m.replacements[:3])
        auto = (corriger and sugg and m.ruleId not in IGNORE_REGLES
                and getattr(m, "ruleIssueType", "") in TYPES_AUTO
                # un mot inconnu avec majuscule est sans doute un nom propre (Paksong, Thateng) : on n'y touche pas,
                # sauf pour lui ajouter un accent oublié (Etats -> États)
                and not (getattr(m, "ruleIssueType", "") == "misspelling" and mot[:1].isupper()
                         and not _ajoute_seulement_des_accents(mot, sugg[0])))
        debut, fin = max(0, m.offset - 40), min(len(texte), m.offset + m.errorLength + 40)
        remarques.append({"message": m.message, "mot": mot, "suggestions": sugg, "appliquee": bool(auto),
                          "extrait": (texte[debut:m.offset], mot, texte[m.offset + m.errorLength:fin]),
                          "type": getattr(m, "ruleIssueType", ""), "regle": m.ruleId})
        if auto:
            a_appliquer.append((m.offset, m.errorLength, sugg[0]))
    for off, n, rep in sorted(a_appliquer, reverse=True):      # de la fin vers le début : les positions restent justes
        texte = texte[:off] + rep + texte[off + n:]
    return texte, remarques


def rapport_html(sections, chemin):
    """sections = [(titre d'étape, [remarques], [césures], nb d'espaces corrigées)] -> page HTML lisible."""
    e = html.escape
    out = ["<!doctype html><meta charset='utf-8'><title>Relecture de l'album</title>",
           "<style>body{font:15px/1.5 system-ui,sans-serif;max-width:900px;margin:40px auto;padding:0 16px;color:#222}"
           "h1{font-size:24px}h2{font-size:17px;margin-top:32px;border-bottom:1px solid #ddd}"
           ".r{margin:10px 0;padding:8px 12px;border-left:4px solid #E4572E;background:#fbf7f3}"
           ".r.ok{border-color:#4E8F5F;background:#f3f8f4}mark{background:#ffd9cc}.s{color:#4E8F5F;font-weight:600}"
           ".m{color:#666;font-size:13px}.c{font-family:ui-monospace,monospace;font-size:13px;color:#555}</style>",
           "<h1>Relecture de l'album</h1><p class='m'>En vert : corrigé automatiquement. En orange : à vérifier. "
           "Pour qu'un mot ne soit plus signalé (nom propre, mot local…), ajoutez-le dans <b>mots_ignores.txt</b>.</p>"]
    total = 0
    for titre, rem, ces, *rest in sections:
        n_esp = rest[0] if rest else 0
        if not rem and not ces and not n_esp:
            continue
        out.append(f"<h2>{e(titre)}</h2>")
        if n_esp:
            out.append(f"<div class='r ok c'>espaces corrigées : {n_esp}</div>")
        for avant, apres in ces:
            out.append(f"<div class='r ok c'>césure : {e(avant)} → <b>{e(apres)}</b></div>")
        for r in rem:
            total += 1
            a, mot, b = r["extrait"]
            sug = " / ".join(e(s) for s in r["suggestions"]) or "—"
            out.append(f"<div class='r{' ok' if r['appliquee'] else ''}'>…{e(a)}<mark>{e(mot)}</mark>{e(b)}…<br>"
                       f"<span class='m'>{e(r['message'])}</span><br>"
                       f"{'corrigé en' if r['appliquee'] else 'suggestion'} : <span class='s'>{sug if not r['appliquee'] else e(r['suggestions'][0])}</span></div>")
    if total == 0:
        out.append("<p>Aucune remarque. 🎉</p>")
    Path(chemin).write_text("\n".join(out), encoding="utf-8")
    return total


# ---------------------------------------------------------------- espaces (typographie française)
NBSP = " "                       # espace insécable : la ponctuation ne part jamais seule à la ligne
_URL = re.compile(r"(?:https?://|www\.)\S+|\S+@\S+\.\w+")
_SMILEY = re.compile(r"[:;=]-?[)(DPpOo3/\\|*]|<3|\^\^|xD|XD")


def normaliser_espaces(texte):
    """Espaces à la française. Renvoie (texte, nombre d'endroits modifiés).
    - une seule espace entre les mots, rien en fin de ligne, au plus une ligne vide d'affilée
    - espace insécable avant ; : ! ? et à l'intérieur de « »
    - pas d'espace avant , . … ) ni après (
    - espace après , ; ! ? » quand un mot suit directement
    Les liens, e-mails, heures (14:30), nombres (3,5) et smileys :) ne sont pas touchés."""
    if not texte:
        return texte, 0
    gardes = []                                    # ce qui ne doit pas bouger est mis de côté

    def garder(m):
        gardes.append(m.group(0))
        return f"{len(gardes) - 1}"

    t = _SMILEY.sub(garder, _URL.sub(garder, texte))
    avant = t
    SP = "[  ]"                                  # espace normale ou insécable
    t = t.replace("\t", " ").replace(" ", " ").replace(" ", NBSP)
    t = re.sub(SP + "{2,}", " ", t)                                      # espaces multiples
    t = re.sub(SP + "+\n", "\n", t)                                      # fin de ligne
    t = re.sub("\n" + SP + "+", "\n", t)                                 # début de ligne
    t = re.sub(r"\n{3,}", "\n\n", t)                                     # lignes vides
    t = re.sub(SP + r"+([,.…)\]])", r"\1", t)                            # pas d'espace avant , . … )
    t = re.sub(r"([(\[])" + SP + "+", r"\1", t)                          # ni après (
    t = re.sub(r"(?<=\S)" + SP + r"*([;!?]+)", NBSP + r"\1", t)          # mot! -> mot !
    t = re.sub(r"(?<=[^\s:])" + SP + r"*:(?=\s|$|[\"“«'])", NBSP + ":", t)   # mot: -> mot :  (pas 14:30)
    t = re.sub(r":(?=[\"“«])", ": ", t)                                  # dit:"oui" -> dit : "oui"
    t = re.sub("«" + SP + "*", "«" + NBSP, t)
    t = re.sub(SP + "*»", NBSP + "»", t)
    t = re.sub(r"»(?=[^\W_])", "» ", t)                                  # »dit -> » dit
    t = re.sub(r"(?<=[^\W\d_]),(?=[^\W\d_])", ", ", t)                   # mot,mot -> mot, mot  (pas 3,5)
    t = re.sub(r"([;!?])(?=[^\W\d_])", r"\1 ", t)                        # mot!mot -> mot! mot
    t = re.sub(r"(?<=[a-zà-ÿ)])\.(?=[A-ZÀ-Ý][a-zà-ÿ])", ". ", t)            # fin.Début -> fin. Début  (pas U.S.A.)
    t = re.sub("^" + SP + "+|" + SP + "+$", "", t)
    n = _diff(avant, t)
    t = re.sub("(\\d+)", lambda m: gardes[int(m.group(1))], t)
    return t, n


def _diff(a, b):
    """Nombre d'endroits modifiés (pour le rapport)."""
    import difflib
    return sum(1 for op in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op[0] != "equal")
