# polarsteps-album

Transforme un export Polarsteps en **album photo PDF**, dans l'esprit des livres Polarsteps, que l'on peut ensuite **importer dans Canva** pour le modifier librement (textes, photos, mise en page), puis imprimer.

## Ce que contient l'album

- une couverture photo avec le titre du voyage, le résumé et les dates ;
- une page « Le voyage en chiffres » (jours, kilomètres, pays, étapes, photos) ;
- une carte de l'itinéraire complet ;
- pour chaque étape : une grande photo, le titre, la date, le lieu, le drapeau, la météo, une mini-carte qui situe l'étape, le texte sur deux colonnes, puis des pages de photos (1 à 4 par page) ;
- une page de fin.

Les textes trop longs sont ajustés automatiquement (photo principale réduite, puis police légèrement plus petite) pour tenir sur la page.

## 1. Récupérer ses données Polarsteps

Sur le site Polarsteps : paramètres du compte → confidentialité → télécharger mes données.
Dans l'archive, chaque voyage est un dossier `trip/<nom-du-voyage>_<id>/` qui contient `trip.json`, `locations.json` et un sous-dossier par étape avec ses photos.

> Compte créé avec « Se connecter avec Apple » : il faut d'abord définir un mot de passe via « Mot de passe oublié » (l'adresse e-mail du compte est parfois une adresse relais `@privaterelay.appleid.com`).

## 2. Installation

```bash
pip install -r requirements.txt
playwright install chromium
```

Pour un rendu identique dans Canva, installer les polices **Inter** et **Lora** (gratuites sur Google Fonts), qui existent aussi dans Canva.

## 3. Générer l'album

```bash
# test rapide sur les 3 premières étapes
python3 polarsteps_album.py chemin/vers/trip/mon-voyage_123456 album_test.pdf --steps 3

# album complet
python3 polarsteps_album.py chemin/vers/trip/mon-voyage_123456 album.pdf

# autre format de page (largeur x hauteur en mm), ex. carré 21 x 21
python3 polarsteps_album.py chemin/vers/trip/mon-voyage_123456 album.pdf --format 210x210
```

## 4. Ouvrir dans Canva

Sur l'accueil de Canva : **Importer** → choisir le PDF (ou le glisser-déposer).
Canva le convertit en design modifiable : chaque texte, photo et carte devient un élément séparé.
Limites de l'import PDF Canva : 300 Mo, 500 pages, environ 1 400 éléments.

## Personnalisation

En haut de `polarsteps_album.py` : couleurs (`ACCENT`, `INK`…), polices (`TITLE_FONT`, `BODY_FONT`) et noms de pays en français (`COUNTRIES_FR`).

## Limites connues

- Les photos de l'export Polarsteps sont réduites (~1 300 à 1 700 px) : très bien à l'écran ou en demi-page, un peu juste en pleine page à l'impression. Remplacer les photos importantes par les originales dans Canva.
- L'export n'indique pas l'ordre des photos dans une étape : elles sont classées par nom de fichier.
- Les vidéos sont ignorées.
- Les étapes sans texte ni photo restent visibles sur la carte et ont leur propre page.

## Confidentialité

Ne jamais versionner ses données : l'export contient les positions GPS précises du voyage. Le `.gitignore` exclut les dossiers d'export et les PDF générés.
