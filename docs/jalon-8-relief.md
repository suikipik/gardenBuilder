# Jalon 8 : le terrain prend du relief (analyse)

Proposition du 27 décembre 2026. Étapes 1 à 3 implémentées ; l'étape 4 (mise à jour du vrai jardin) reste à valider. Elle prolonge la spécification (§14 : « relief »), à faire après le jalon 7.

## Résultat attendu

L'utilisateur retrouve son vallon : une forte pente au nord, un fond presque plat, deux mares et un ruisseau en contrebas. Il le voit en courbes de niveau sur le plan, puis en 3D avec les plantes posées sur la pente.

## Décisions proposées

1. **Source : le modèle de terrain RGE ALTI de l'IGN**, au pas de 1 m, lu depuis un fichier local. L'application n'envoie aucune position à un service externe.
2. **Relief stocké dans le repère de la parcelle**, en hauteurs relatives. Ni la simulation, ni la 3D, ni le dépôt ne contiennent de coordonnées géographiques.
3. **Eau creusée à la main** : une mare ou un ruisseau reçoit une profondeur, car le modèle IGN ne les montre pas.
4. **Relief facultatif** : sans lui, un jardin reste plat et donne les mêmes résultats qu'aujourd'hui.

## Ce que disent les données du premier terrain

| Constat | Valeur |
|---|---|
| Dénivelé dans la parcelle | 7 à 8 m |
| Pente nord | 13° en général, 22° au maximum |
| Fond de vallée | environ la moitié de la surface, à 1 m près de dénivelé |
| Origine des altitudes | photos aériennes, grille d'origine de 2 à 5 m |

- Le vallon est crédible, pas les détails de moins d'un mètre.
- Les deux mares et le nouveau lit du ruisseau n'y apparaissent pas.
- **Point à éclaircir** : le tracé du ruisseau remonte d'environ 1 m à son extrémité ouest, alors que la vallée descend vers l'ouest. Soit le lit y est creusé, soit le modèle ou le tracé est décalé. Une eau qui remonterait serait visible en 3D.
- Le LiDAR HD, plus précis, n'est pas encore diffusé pour ce secteur. Il remplacera ce relief par un simple nouvel import.

## Conception

### Contrats

- `Parcel.terrain`, facultatif : `origin_m`, `spacing_m`, `heights_m` (lignes de hauteurs relatives au point le plus bas) et `source` (nom du produit et date). Une marge de 20 m dépasse du contour.
- `Zone` de type `pond` et `Watercourse` : `water_drop_m`, la hauteur entre le sol voisin et la surface de l'eau. Valeurs proposées : 0,5 m pour une mare, 0,3 m pour un ruisseau. Elles sont arbitraires et modifiables.
- Le relief fait partie de la parcelle : il est donc copié dans chaque simulation et chaque RenderSpec, qui restent autonomes. Les champs sont facultatifs : les anciens enregistrements restent lisibles, avec le même `schema_version`.
- `PUT …/terrain` importe ou remplace le relief et augmente la révision. Enregistrer le plan ne l'efface pas.
- Corriger l'échelle déplace le relief avec la photo, comme les plantes.

### Import et calage

- Lecture du format texte ASC, sans dépendance ajoutée. Conversion GPS vers Lambert-93 par formule, déjà essayée sur le premier terrain.
- L'utilisateur colle ses points GPS et clique sur le même point du plan pour deux d'entre eux au moins. L'écart restant est affiché.
- Option non faite : utiliser les points GPS comme contour de la parcelle.

### Scène 3D

- Le sol est découpé en triangles de 0,5 m. Chaque zone est découpée sur ces mêmes triangles : les bords coïncident, sans fente ni scintillement.
- **Mare** : surface horizontale, sous le point le plus bas de sa rive. **Ruisseau** : niveau qui ne remonte jamais vers l'aval. Les berges descendent en pente douce.
- **Plantes** : le pied est à la hauteur du sol, le tronc reste vertical. Un couvert de 10 m de diamètre sur une pente de 13° flotterait de plus d'un mètre d'un côté : il doit suivre le sol, touffe par touffe.
- **Viewer** : le sol porte aussi des ombres, et le cadrage tient compte du dénivelé. Il reste sans règle métier.

### Plan 2D

Courbes de niveau tous les 0,5 ou 1 m sous les zones, avec une case pour les masquer.

### Simulation

La croissance, les couronnes et les alertes ne changent pas. **La surface d'ombre reste calculée sur un sol plat**, et l'écran le dit. Sur une pente de 13°, l'écart peut être important avec un soleil bas : c'est le premier prolongement à prévoir, avec une nouvelle version du moteur.

## Mise à jour du jardin « Les marres »

Après une sauvegarde de la base, et avec l'accord de l'utilisateur :

- contour remplacé par les dix points GPS (environ 5 900 m² au lieu de 7 000) ;
- deux mares déplacées selon les corrections validées, ruisseau conservé ;
- bouleau placé à son point GPS ;
- ronciers ajoutés en zones « Broussailles » quand leurs contours seront relevés.

Les autres plantes gardent leur position estimée. L'échelle de la photo n'est pas changée : l'écart avec les points GPS peut venir du tracé fait à main levée. La photo et le contour pourront donc différer de 2 à 8 m.

## Découpage

1. **Tranche complète** : contrat, import du fichier, sol en pente et plantes posées dessus en 3D. Mesure des budgets.
2. **Eau** : mares et ruisseau creusés, berges.
3. **Plan** : courbes de niveau, calage et profondeurs dans l'interface.
4. **Le vrai jardin** : mise à jour de « Les marres », puis comparaison avec les photos au sol.

L'étape 1 suffit pour juger si le vallon est ressemblant. S'il ne l'est pas, on corrige la source avant de creuser l'eau.

## Budgets

Mesures sur le premier terrain, abords compris.

| Mesure | Cible | Mesuré |
|---|---|---|
| Triangles du sol | 100 000, porté à 250 000 au plus | 173 000 |
| Poids ajouté au GLB | 4 Mo au plus | 3,2 Mo |
| Génération du sol | 3 s au plus | 0,5 s |
| Relief copié dans une simulation | 100 ko au plus | 32 ko |

La cible de 100 000 triangles ne tenait pas compte des 20 m d'abords. Au-delà de 250 000, les triangles s'élargissent.

## Critères d'acceptation

- L'utilisateur reconnaît son vallon en 3D et sur le plan.
- Aucune plante ne flotte ni ne s'enterre de plus de 10 cm au pied.
- La surface d'une mare est horizontale, et l'eau du ruisseau ne remonte pas vers l'aval.
- Un jardin sans relief donne la même scène et les mêmes métriques qu'avant.
- Même spécification et mêmes versions : même fichier, octet pour octet.
- Aucune requête externe pendant l'import, aucune coordonnée géographique dans le dépôt.

## Tests

- **pytest** : lecture d'un fichier ASC fictif, conversion Lambert-93 sur des valeurs de référence, hauteur interpolée sur un plan incliné, bords communs sans fente, eau horizontale ou descendante, plantes au sol, fichier invalide ou hors zone refusé, anciens enregistrements relus.
- **Playwright** : import d'un relief fictif, courbes visibles, scène 3D chargée.
- **Manuel** : comparaison avec les photos au sol.

## Hors périmètre

Rochers, murets et talus dessinés à la main, écoulement et crue, érosion, humidité du sol, effet de la pente sur la croissance, téléchargement automatique depuis l'IGN.

## Risques

| Risque | Garde-fou |
|---|---|
| Détails faux pris pour une mesure | Source et précision affichées à côté du relief |
| Photo, points GPS et relief décalés | Écart de calage affiché, repères choisis par l'utilisateur |
| Génération lente en Python | Calcul par numpy et shapely, nombre de triangles plafonné |
| Conflit avec le jalon 7, qui modifie `scene.py` | Commencer après son merge |

## Questions ouvertes

1. Dans quel sens coule le ruisseau, et le terrain remonte-t-il vraiment à l'ouest ?
2. De combien l'eau est-elle plus basse que le sol, pour chaque mare et pour le ruisseau ?
3. Où sont les ronciers, et quelle est leur hauteur moyenne ?
