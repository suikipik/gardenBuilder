# Contrats de données

Les modèles de référence sont dans `backend/app/models.py`. Schéma complet de l'API : `/docs` une fois le serveur lancé.

## Repère de la parcelle

- Coordonnées en mètres, `x` vers la droite de la photo, `y` vers le haut.
- L'origine est le coin inférieur gauche du rectangle englobant le contour lors du **premier** enregistrement. Elle reste ensuite fixe : retoucher le contour ne décale pas les autres objets, et des coordonnées peuvent donc devenir négatives.
- `north_angle_deg` est l'angle horaire entre l'axe `y` et le nord, dans `[0, 360[`. 0 : nord vers le haut de la photo ; 90 : vers la droite.

## Projet (`schema_version` 1.0)

- `revision` augmente à chaque modification. Les simulations s'y référeront.
- `photo` : dimensions en pixels, orientation EXIF appliquée. Elle est verrouillée dès qu'un plan existe.
- `plan.parcel` : contour, zones et ruisseaux en mètres. Un polygone croisé ou de surface nulle est refusé.
  - `zones` : `terrace`, `bed`, `lawn`, `pond`, `meadow`, `scrub`, `path`, `woodland`. Une zone peut dépasser de la parcelle ou se trouver à côté : les abords comptent, par exemple pour l'ombre.
  - `watercourses` : une ligne (`path`) et une largeur (`width_m`).
- `plan.calibration` : deux pixels, leur distance réelle et le pixel d'origine. C'est le seul lien entre la photo et les mètres ; les tracés ne sont pas stockés en pixels.

## Inventaire (`schema_version` 1.0)

- `plants` : espèce du catalogue, nom, position, hauteur, diamètre de couronne, confiance dans l'espèce (0 à 1) et source (`manual`).
- Le catalogue (`GET /api/species`) distingue `tree`, `shrub` et `groundcover`. Une zone végétalisée est représentée par un disque. Les dimensions proposées sont des valeurs de départ indicatives.
- L'inventaire exige un plan enregistré et se sauvegarde séparément.
- Quand la calibration change, l'API recalcule la position des plantes pour qu'elles restent sur le même pixel de la photo. Les hauteurs et couronnes, saisies en mètres, ne changent pas. C'est la seule conversion de pixels faite hors de l'interface.

## Limites connues

- L'échelle est uniforme : la perspective n'est pas corrigée, donc une photo oblique donne des mesures fausses.
- Les identifications sont saisies à la main ; `confidence` ne vaut que ce que vaut l'observation.
