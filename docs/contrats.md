# Contrats de données

Les modèles de référence sont dans `backend/app/models.py`. Schéma complet de l'API : `/docs` une fois le serveur lancé.

## Repère de la parcelle

- Coordonnées en mètres, `x` vers la droite de la photo, `y` vers le haut.
- L'origine est le coin inférieur gauche du rectangle englobant le contour lors du **premier** enregistrement. Elle reste ensuite fixe : retoucher le contour ne décale pas les autres objets, et des coordonnées peuvent donc devenir négatives.
- `north_angle_deg` est l'angle horaire entre l'axe `y` et le nord, dans `[0, 360[`. 0 : nord vers le haut de la photo ; 90 : vers la droite.

## Projet (`schema_version` 1.0)

- `revision` augmente à chaque modification. Les simulations s'y référeront.
- `photo` : dimensions en pixels, orientation EXIF appliquée. Elle est verrouillée dès qu'un plan existe.
- `plan.parcel` : contour et zones (`terrace`, `bed`, `lawn`) en mètres. Un polygone croisé ou de surface nulle est refusé, comme une zone entièrement hors de la parcelle.
- `plan.calibration` : deux pixels, leur distance réelle et le pixel d'origine. C'est le seul lien entre la photo et les mètres ; les tracés ne sont pas stockés en pixels.

## Limites connues

- L'échelle est uniforme : la perspective n'est pas corrigée, donc une photo oblique donne des mesures fausses.
- Changer l'échelle après coup recalcule le contour et les zones. Le jalon 2 devra définir l'effet sur les plantes déjà placées.
