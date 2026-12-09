# polarsteps-album

Transforme un export Polarsteps en **album photo PDF**, dans l'esprit des livres Polarsteps, que l'on peut ensuite **importer dans Canva** pour le modifier librement (textes, photos, mise en page), puis imprimer.

## Ce que contient l'album

- une couverture photo avec le titre du voyage, le résumé et les dates ;
- une page « Le voyage en chiffres » (jours, kilomètres, pays, étapes, photos) ;
- une carte de l'itinéraire complet : tracé GPS lissé, portions non enregistrées (train de nuit, avion…) en pointillés, étapes mises en valeur avec le nom des villes (nombre de passages entre parenthèses), départ et arrivée en foncé, pays traversés colorés ;
- pour chaque étape : le titre, la date, le lieu, le drapeau, la météo, une mini-carte qui situe l'étape et le récit, **avec le plus possible de ses photos sur la même page** (jusqu'à 4) ; les photos restantes suivent immédiatement, sur des pages de 1 à 4 photos. Les photos d'une étape ne sont jamais placées avant son texte ;
- une page de fin.

Les textes longs sont ajustés automatiquement (zone photo réduite, police légèrement plus petite, puis page « suite » si besoin, qui accueille elle aussi des photos de l'étape).

## 1. Récupérer ses données Polarsteps

Sur le site Polarsteps : paramètres du compte → confidentialité → télécharger mes données.
Dans l'archive, chaque voyage est un dossier `trip/<nom-du-voyage>_<id>/` qui contient `trip.json`, `locations.json` et un sous-dossier par étape avec ses photos.

> Compte créé avec « Se connecter avec Apple » : il faut d'abord définir un mot de passe via « Mot de passe oublié » (l'adresse e-mail du compte est parfois une adresse relais `@privaterelay.appleid.com`).

## 2. Installation (une seule fois)

Il faut **Python 3.10 ou plus récent** ([python.org](https://www.python.org/downloads/)). Puis, dans le dossier du projet :

```bash
./install.sh
```

Le script crée un environnement Python propre au projet (dossier `.venv`, non versionné), y installe les bibliothèques de `requirements.txt` et le navigateur qui fabrique le PDF. Il prévient aussi si Java manque (utile seulement pour le correcteur, voir plus bas).

<details><summary>Installation manuelle (Windows, ou si vous préférez)</summary>

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```
</details>

**À chaque nouveau terminal**, réactivez l'environnement avant de lancer le script :

```bash
source .venv/bin/activate          # l'invite commence alors par (.venv)
```

Erreur `No module named 'PIL'` (ou autre module) : l'environnement n'est pas activé, ou l'installation n'a pas été faite.

Les polices **Inter** et **Lora** sont fournies dans `fonts/` (licence libre SIL OFL, voir les fichiers `OFL-*.txt`) : rien à installer. Elles existent aussi dans Canva, donc le PDF importé garde la même typographie.

Le fond de carte détaillé (Natural Earth 1:50M, ~3 Mo) est téléchargé au premier lancement puis gardé en cache dans `~/.cache/polarsteps-album/` ; sans connexion, le fond simplifié 1:110M fourni dans `data/` est utilisé. Données [Natural Earth](https://www.naturalearthdata.com), domaine public.

## 3. Générer l'album

```bash
# test rapide sur les 3 premières étapes
python3 polarsteps_album.py chemin/vers/trip/mon-voyage_123456 album_test.pdf --steps 3

# album complet
python3 polarsteps_album.py chemin/vers/trip/mon-voyage_123456 album.pdf

# choisir le format de l'album
python3 polarsteps_album.py chemin/vers/trip/mon-voyage_123456 album.pdf --format carre

# si album.pdf existe déjà, l'album est exporté en album_1.pdf, puis album_2.pdf… (rien n'est écrasé)

# lister les formats disponibles
python3 polarsteps_album.py --formats

# tout corriger avant la mise en page : césures recollées, espaces normalisées,
# orthographe et grammaire corrigées (rapport « album - relecture.html » à côté du PDF)
python3 polarsteps_album.py chemin/vers/trip/mon-voyage_123456 album.pdf --recoller-cesures --normaliser-espaces --corriger

# idem, sans Java installé (le texte est envoyé à LanguageTool en ligne)
python3 polarsteps_album.py chemin/vers/trip/mon-voyage_123456 album.pdf --recoller-cesures --normaliser-espaces --corriger --api-publique
```

### Formats

| `--format`    | Dimensions        | Remarque                              |
|---------------|-------------------|---------------------------------------|
| `portrait`    | 21 × 28 cm        | par défaut, proche des livres Polarsteps |
| `paysage`     | 28 × 21 cm        | photo à gauche, récit à droite        |
| `carre`       | 21 × 21 cm        |                                       |
| `grand-carre` | 30 × 30 cm        |                                       |
| `a4`          | 21 × 29,7 cm      |                                       |
| `a4-paysage`  | 29,7 × 21 cm      |                                       |
| `a5`          | 14,8 × 21 cm      | petit carnet                          |
| `a5-paysage`  | 21 × 14,8 cm      |                                       |
| `letter`     | 21,6 × 27,9 cm    | US Letter portrait (8,5 × 11 in)      |
| `letter-paysage` | 27,9 × 21,6 cm | US Letter paysage (11 × 8,5 in)       |
| `LxH`         | libre, en mm      | ex. `--format 200x250` (entre 80 et 600 mm) |

La mise en page s'adapte au format : marges et tailles de texte proportionnelles à la page, photo à côté du texte en paysage, grilles de photos réorientées. Choisir le format **avant** de générer : dans Canva, redimensionner un design importé déforme souvent la mise en page.

Si un récit est trop long pour la page (petits formats), la police est légèrement réduite, puis le texte continue sur une page « suite » ; il n'est jamais coupé.

### Relecture des récits (options)

Désactivées par défaut, à ajouter à la commande selon les besoins :

| Option | Effet |
|---|---|
| `--recoller-cesures` | Supprime les tirets de fin de ligne qui coupent les mots (`beau-⏎coup` → `beaucoup`) et garde les vrais traits d'union (`États-Unis`, `peut-être`, `dis-moi`, `a-t-il`, `tuk-tuk`). Le choix s'appuie sur un dictionnaire français et sur le reste du texte. |
| `--normaliser-espaces` | Espaces à la française : insécable avant `; : ! ?` et dans `« »` (« coucou ! »), pas d'espace avant `, . )` ni après `(`, une espace après la ponctuation quand un mot suit, une seule espace entre les mots, pas plus d'une ligne vide. Les liens, heures (14:30), nombres (3,5), sigles (U.S.A.) et smileys :) restent intacts. |
| `--verifier` | Vérifie orthographe, grammaire, accents et typographie avec [LanguageTool](https://languagetool.org) et écrit un rapport `… - relecture.html` à côté du PDF. Le texte de l'album n'est pas modifié. |
| `--corriger` | Comme `--verifier`, et applique dans l'album les corrections sûres (orthographe, accords, typographie). Les mots inconnus avec majuscule (noms de lieux) ne sont jamais modifiés, sauf pour ajouter un accent oublié (`Etats` → `États`). Tout ce qui a été changé est listé en vert dans le rapport. |
| `--mots-ignores fichier.txt` | Mots à ne jamais signaler (un par ligne) : noms propres, mots locaux, expressions familières. |
| `--api-publique` | Utilise LanguageTool en ligne au lieu d'une installation locale. Plus simple, mais le texte est envoyé à leurs serveurs. |

```bash
python3 polarsteps_album.py chemin/vers/trip/mon-voyage_123456 album.pdf --recoller-cesures --normaliser-espaces --corriger --mots-ignores mots_ignores.txt
```

LanguageTool en local demande Java 17 ou plus ; il télécharge environ 250 Mo au premier lancement. Aucun modèle d'IA n'est utilisé : ce sont des règles de grammaire, rapides et prévisibles. Les récits sont justifiés, sans césure automatique.

## 4. Ouvrir dans Canva

Sur l'accueil de Canva : **Importer** → choisir le PDF (ou le glisser-déposer).
Canva le convertit en design modifiable : chaque texte, photo et carte devient un élément séparé.
Limites de l'import PDF Canva : 300 Mo, 500 pages, environ 1 400 éléments.

## Photos : entières et en qualité d'origine

- **Aucune photo n'est recadrée** : chaque cadre a exactement les proportions de sa photo. Les photos d'une page sont disposées en rangées, et le regroupement (1 à 4 photos par page) est choisi pour remplir au mieux les pages. Dans Canva, c'est ensuite à vous de redimensionner ou recadrer si vous le souhaitez.
- **Aucune perte de qualité** : les fichiers JPEG d'origine sont intégrés tels quels dans le PDF (ni redimensionnés, ni recompressés). Seules les photos à faire pivoter ou qui ne sont pas en JPEG sont converties, en PNG sans perte.
- `PAGE_COST` (en haut du script) règle la densité : plus haut = plus de photos par page, plus bas = photos plus grandes et plus de pages.

## Personnalisation

En haut de `polarsteps_album.py` : couleurs (`ACCENT`, `INK`…), polices (`TITLE_FONT`, `BODY_FONT`) et noms de pays en français (`COUNTRIES_FR`).

## Limites connues

- Les photos fournies par l'export Polarsteps sont déjà réduites par Polarsteps (~1 300 à 1 700 px) : le script conserve cette qualité, mais ne peut pas faire mieux. Pour une impression en grand, remplacer les photos importantes par les originales (téléphone) dans Canva.
- L'export n'indique pas l'ordre des photos dans une étape : elles sont classées par nom de fichier.
- Les vidéos sont ignorées.
- Les étapes sans texte ni photo restent visibles sur la carte et ont leur propre page.

## Confidentialité

Ne jamais versionner ses données : l'export contient les positions GPS précises du voyage. Le `.gitignore` exclut les dossiers d'export et les PDF générés.
