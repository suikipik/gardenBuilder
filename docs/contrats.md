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
  - `species_id` et `height_m`, facultatifs, sur une zone `scrub` : espèce dominante (`rubus-fruticosus`, `juncus-effusus`, `pteridium-aquilinum`, `cytisus-scoparius` ou `ulex-europaeus`) et hauteur, de 0,2 à 5 m. Une hauteur demande une espèce. Sans hauteur, la 3D prend celle du catalogue ; sans espèce, elle ne montre qu'un sol de couleur.
  - `watercourses` : une ligne (`path`), de l'amont vers l'aval, et une largeur (`width_m`).
  - `water_drop_m`, facultatif, sur une mare ou un ruisseau : hauteur entre le sol voisin et la surface de l'eau. Sans valeur, la 3D prend 0,5 m pour une mare et 0,3 m pour un ruisseau. Sans effet si le jardin n'a pas de relief.
- `plan.calibration` : deux pixels, leur distance réelle et le pixel d'origine. C'est le seul lien entre la photo et les mètres ; les tracés ne sont pas stockés en pixels.

### Relief

`plan.parcel.terrain` est facultatif : sans lui, le jardin est plat et rien ne change. `PUT …/terrain` l'importe ou le remplace, `DELETE …/terrain` l'efface ; les deux augmentent `revision`. Enregistrer le plan le conserve.

- `heights_m` : lignes de hauteurs, de bas en haut du plan, relatives au point le plus bas. `origin_m` est le premier nœud, `spacing_m` le pas (2 m, plus pour un très grand terrain). La grille dépasse le contour de 20 m.
- `source`, `imported_on` et `fit_error_m`, l'écart quadratique moyen du calage.
- **Entrées** (formulaire) : `files`, des dalles ASC en Lambert-93, et `control_points`, au moins deux lieux donnés par leur latitude, leur longitude et leur position sur le plan. Le calage est une rotation et une translation ; l'échelle du plan est conservée.
- Ni ces points GPS, ni les altitudes réelles, ni les noms de fichiers ne sont enregistrés, et rien n'est envoyé à un service externe.
- Les altitudes sont lissées sur 5 m environ. Un relief qui ne couvre pas la parcelle et ses abords est refusé.
- Quand la calibration change, l'API déplace le relief avec la photo, comme les plantes. Ses hauteurs ne changent pas.
- Le relief est copié avec la parcelle dans chaque simulation et chaque RenderSpec.

### Calage GPS (`schema_version` 1.0)

`PUT /api/projects/{id}/georeference` enregistre ou remplace le calage, `GET` en donne le résumé (`calibrated_at`, `point_count`, `fit_error_m`) ou `null`.

- `control_points` : des lieux donnés par leur latitude, leur longitude et leur position sur le plan. Au moins deux, éloignés de 10 m ou plus. Même calcul que pour le relief : une rotation et une translation.
- Il est gardé dans une table à part de la base locale : ni le projet, ni les simulations, ni les rendus ne le contiennent, aucune réponse ne rend ses coordonnées et `revision` ne change pas.
- Quand la calibration change, l'API garde chaque repère sur le même pixel de la photo.
- `POST …/georeference/locate` convertit des `points` (latitude, longitude) en mètres sur le plan, sans rien enregistrer.
- La page « Contours et repères » garde ses points GPS dans le navigateur du téléphone. « Ajouter au plan » passe par les enregistrements habituels du plan ou de l'inventaire, en mètres. Pour un ruisseau, les points suivent une rive ; le tracé enregistré est le milieu de l'eau, décalé d'une demi-largeur et orienté de l'amont vers l'aval.
- « Placer sur la carte », dans la même page, ne demande ni GPS ni calage. Le tracé en cours est gardé dans le navigateur, en pixels de la photo, à part des points GPS ; il est converti en mètres à l'ajout. Un ruisseau y est tracé directement en son milieu, de l'amont vers l'aval.

## Inventaire (`schema_version` 1.0)

- `plants` : espèce du catalogue, nom, position, hauteur, diamètre de couronne, confiance dans l'espèce (0 à 1) et source (`manual`).
- Le catalogue (`GET /api/species`) distingue `tree`, `shrub` et `groundcover`. Une zone végétalisée est représentée par un disque. Les dimensions proposées sont des valeurs de départ indicatives. `latin_name` s'arrête au genre quand le nom courant désigne plusieurs espèces (azalée, amélanchier). La viorne odorante est *Viburnum farreri*, autrefois *Viburnum fragrans*.
- L'inventaire exige un plan enregistré et se sauvegarde séparément.
- Quand la calibration change, l'API recalcule la position des plantes pour qu'elles restent sur le même pixel de la photo. Les hauteurs et couronnes, saisies en mètres, ne changent pas. C'est, avec celle du relief et du calage GPS, la seule conversion de pixels faite hors de l'interface.

## Simulation (`schema_version` 1.0)

`POST /api/projects/{id}/simulations` calcule et enregistre, `GET …/simulations/latest` relit la dernière.

- Un résultat est immuable. Il porte `engine_version`, `input_revision` (la `revision` du projet) et une copie de la parcelle et de l'inventaire utilisés : il reste lisible quand le jardin change ensuite.
- `parameters` : `sun_azimuth_deg` (direction du soleil, sens horaire depuis le nord) et `sun_elevation_deg` (10 à 90).
- `states` : un état pour 0 (aujourd'hui), 1, 5 et 10 ans, avec les plantes, `metrics` et `alerts`.
- `growth` : hauteur et couronne de chaque plante, une valeur par an de 0 à 10 ans, pour l'animation. Absent des calculs antérieurs au moteur 0.2.0, qui restent lisibles.
- **Croissance** : `adulte - (adulte - actuel) × (1 - taux)^années`, pour la hauteur et la couronne. Une plante déjà plus grande que la taille adulte du catalogue ne change pas.
- **Ombre** : la couronne au sol étirée le long de `shadow_offset_m`, de longueur `hauteur / tan(élévation)`.
- **Surfaces** : union des couronnes ou des ombres, limitée à la parcelle.
- **Alertes** (`distance_m` dépend du code) :
  - `CROWN_OVERLAP` : profondeur du recouvrement. `warning`, ou `info` si l'une des deux plantes est un couvert (`groundcover`). `conflict_count` compte toutes ces paires.
  - `CROWNS_TOO_CLOSE` : moins de 0,5 m entre deux couronnes, hors couverts.
  - `OUT_OF_PARCEL` : dépassement de la couronne d'une plante située dans la parcelle.
- Changer une formule, un seuil ou une croissance du catalogue impose d'incrémenter `ENGINE_VERSION` (`backend/app/simulation.py`).

## Scénario (`schema_version` 1.0)

`GET` et `POST /api/projects/{id}/scenarios` ; `PUT …/scenarios/{scenario_id}` modifie ou relance.

- Définition : `name`, `parameters` (le soleil) et `candidate`, une plante ajoutée au jardin. C'est la seule modification possible dans le POC.
- `reference` et `variant` sont deux simulations complètes, chacune avec son `simulation_id`. Elles partagent la révision du projet, le soleil et le moteur : seule la candidate les distingue.
- Ni l'inventaire, ni la révision, ni la dernière simulation du projet ne changent. Les simulations d'un scénario ne sont pas renvoyées par `simulations/latest`.
- Relancer garde `scenario_id` et remplace les deux simulations, calculées sur l'état actuel du jardin. Le résultat précédent est conservé (table `past_scenarios`) : un rendu garde ainsi sa source.
- Quand la calibration change, la candidate reste sur le même pixel, comme les plantes de l'inventaire. Les résultats déjà calculés ne changent pas.

## Rendu 3D (`schema_version` 1.0)

`POST /api/projects/{id}/renders` avec `source_simulation_id` et `horizon_years` enregistre une demande et répond aussitôt (202). Suivi par `GET …/renders/{render_id}`, fichier par `GET …/scene`.

- `animated` (faux par défaut) : croissance animée d'aujourd'hui au dernier horizon, le seul accepté. Le RenderSpec porte alors `growth`.
- `status` : `queued`, `running`, `completed` ou `failed`, avec la date de chaque étape.
- **RenderSpec** (`spec`) : immuable et autonome. Il copie la parcelle, le soleil et les dimensions des plantes à l'horizon demandé ; le worker ne relit jamais le projet. `scenario_id` est renseigné si la source est une variante. L'identifiant du rendu est porté par la demande, pas par le RenderSpec, pour qu'une relance réutilise la même spécification.
- **Manifest** : ce qui a réellement été produit (chemin, taille, SHA-256), l'erreur éventuelle, `generator_version` et `asset_catalog_version`. Il est en base et dans `data/renders/{render_id}/manifest.json`, à côté de `scene.glb`.
- **Erreurs** : `UNKNOWN_ASSET`, `STORAGE_FAILED` ou `GENERATION_FAILED`. `POST …/retry` relance sous un nouvel identifiant ; l'échec reste consultable.
- **Worker** : un fil dans le processus de l'API, qui lit la table `renders`. Un rendu interrompu par un arrêt est repris au démarrage. Un seul processus d'API à la fois.
- **Repère du GLB** : en mètres, `x` de la parcelle → `x`, `y` → `-z`, hauteur → `y`. Chaque plante est un nœud qui porte son `plant_id`.
- **Modèles** : `asset_key` désigne une forme simple, d'un volume unité mis à l'échelle par le nœud, ou une plante détaillée (`betula-pendula-01`, `backend/app/plants.py`), construite à sa taille réelle, sans échelle. La forme d'une plante détaillée dépend de `plant_id` : la même plante garde sa charpente d'un horizon à l'autre. Une demande relancée garde son `asset_key`, donc son ancien modèle.
- **Niveau de détail** : les plantes détaillées d'une scène se partagent environ 600 000 triangles, selon leur taille, avec 6 000 visés au moins et 100 000 au plus chacune (`budgets`, `backend/app/plants.py`). La même plante est donc plus simple dans un jardin chargé.
- **Relief** (`backend/app/ground.py`) : toutes les surfaces sont découpées sur les mêmes triangles de 0,5 m, donc sans fente. Un nœud `surroundings` montre les abords ; une zone est coupée au bord du relief. La surface d'une mare est horizontale, sous le point le plus bas de sa rive ; l'eau d'un ruisseau ne remonte jamais vers l'aval. Un arbre garde son tronc vertical, les autres plantes épousent la pente.
- **Animation** : une animation glTF standard, 5 secondes par an. Chaque année va de janvier à décembre ; la taille ne change que pendant la période de pousse de l'espèce (`growing_months`, `backend/app/seasons.py`), de la sortie des feuilles à la fin août, ou de mai à mi-août pour les plantes toujours vertes et les formes simples. Le départ est lent, le plus fort vient en mai et juin (`GROWTH_CURVE`), et la taille de la fin de l'année est celle du moteur. Une plante détaillée porte la forme d'aujourd'hui et une cible de déformation vers celle de T+10. Un arbre détaillé, qui pousse par ses extrémités, a aussi une ou trois cibles intermédiaires (`form_years`, `backend/app/sprouting.py`). Une forme simple change d'échelle, ou se déforme si elle épouse une pente. Hauteur et couronne partagent le même avancement, car le moteur leur applique le même taux. Le viewer ne connaît aucune formule.
- **Saisons** (`backend/app/seasons.py`) : la matière d'un feuillage caduc porte `extras.seasons`, avec les périodes de sortie, de couleur et de chute (`out_months`, `turn_months`, `fall_months`, en mois écoulés depuis le 1er janvier), la part gardée l'hiver (`kept_share`), la couleur d'automne (`color_linear`) et la clarté moyenne de l'image (`luminance`). L'attribut `_RANK`, de 0 à 1, donne le rang de chaque feuille : la première sortie est la première tombée. Le viewer (`frontend/src/seasons.ts`) applique ce calendrier au mois choisi, sans modifier la scène. Dates et couleurs sont indicatives.
- **Floraison** (`backend/app/flowers.py`, dates dans `seasons.py`) : les fleurs sont un maillage à part, présent si la plante atteint la taille minimale de son espèce. Elles ajoutent au plus 15 % au nombre de triangles visé. Leur matière porte `extras.blooming`, avec `open_months` et `fade_months` ; au-delà de 12, les mois sont ceux de l'année suivante. `_RANK` donne l'ordre d'ouverture et de chute des bouquets. Dans une scène animée, le nœud d'une plante d'abord trop jeune porte `flowers_from_year`, la première année où elle peut fleurir.
- **Chatons et fruits** : même mécanisme et mêmes champs que les fleurs. `kind` vaut `flowers` (fleurs et chatons), `fruits` ou `litter`. Les fruits sont un maillage à part, au plus 8 % du nombre de triangles visé. `ripening`, facultatif, donne la couleur de départ (`color_linear`), la période où elle devient celle de l'image (`turn_months`), celle du grossissement (`swell_months`, ou `null`) et la clarté moyenne de l'image (`luminance`).
- **Chutes** (`backend/app/litter.py`, jouées par `frontend/src/falling.ts`) : la matière d'un tapis porte aussi `extras.falling`. `source` dit ce qui se détache de la plante (`leaves`, `flowers`, `fruits`), `size_m` le côté de l'image d'un élément, `per_m2_s` le nombre de chutes au plus fort, par seconde et par mètre carré de tapis. `speed_m_s`, `sway_m`, `sway_hz`, `spin_hz`, `roll_hz` et `tilt_rad` décrivent la descente ; `speed_m_s` à `null` est une chute libre. La période de chute est `open_months`. Dans l'image d'un tapis, trois cases portent des éléments éparpillés et la dernière, en bas à droite, un élément seul. Les chutes suivent le temps réel et le hasard du viewer ; elles ne modifient pas la scène.
- **Tapis au sol** (`backend/app/litter.py`) : pétales, feuilles et fruits tombés sont des nœuds `fallen-petals`, `fallen-leaves` et `fallen-fruits`, qui portent `litter_of` (l'identifiant de la plante). Ils suivent le relief et évitent les mares et les ruisseaux ; dans un jardin plat, ils ne dépassent pas de la parcelle et de ses zones. Chacun compte 800 carrés au plus. Dans une scène animée, ils ne se déforment pas : `_YEAR` donne, en années, le moment où la couronne atteint chaque carré.
- **Bosquets** (`backend/app/grove.py`) : chaque zone `woodland` reçoit un mélange de peupliers, frênes, saules blancs, bouleaux, noisetiers et sureaux, 90 environ au plus pour toutes les zones ; au-delà, ils sont plus espacés. C'est un décor : leurs nœuds portent `decor`, sans `plant_id`, et ils ne poussent pas, même dans une scène animée. Ils suivent les saisons, sans tapis de feuilles ni chutes. À zones, relief, eau et plantes inchangés, ils gardent leur place. Treize modèles sont répétés par l'extension glTF `EXT_mesh_gpu_instancing`, que le lecteur doit connaître.
- **Broussailles** (`plant_thickets`, `backend/app/grove.py`) : une zone `scrub` avec une espèce est remplie de touffes de cette espèce, à la hauteur de la zone. Même principe que les bosquets : un décor répété, sans `plant_id`, qui ne pousse pas et suit les saisons. Deux modèles par espèce et par taille de touffe, 160 touffes environ au plus pour toutes les zones ; au-delà, elles sont plus larges et plus espacées. Elles évitent l'eau, les zones dessinées ensuite, le tronc des arbres et la couronne des autres plantes. Chaque touffe est posée à la hauteur du sol en son centre, sans épouser la pente.
- **Gui** : un peuplier de 12 m ou plus porte des boules de gui, vertes toute l'année.
- **Herbe** (`frontend/src/grass.ts`) : le viewer la dessine d'après le `kind` des nœuds du sol : `ground`, `surroundings`, `lawn`, `meadow` et `woodland`. Leur couleur donne la teinte moyenne, que le mois nuance. Les touffes en relief, 3 600 au plus, suivent le promeneur et n'existent que pendant la promenade. L'herbe ne figure pas dans le GLB.
- À spécification et versions égales, le fichier est identique octet pour octet. Changer la génération impose d'incrémenter `GENERATOR_VERSION`, changer un modèle `ASSET_CATALOG_VERSION`.

## Synthèse (`schema_version` 1.0)

`GET /api/projects/{id}/overview` : lecture seule, calculée à chaque demande, jamais enregistrée.

- `changes` : ce qui a changé depuis un résultat (`GARDEN`, `ENGINE`, `GENERATOR`, `ASSETS`). Vide : le résultat correspond au jardin et aux versions installées.
- `source` d'un rendu : `current`, `superseded` (la simulation existe, mais une plus récente l'a remplacée) ou `missing`. Une simulation de scénario remplacée avant l'API 0.7.0 n'a pas été conservée : ses rendus sont `missing`, mais restent consultables.
- `scene` : le fichier comparé au SHA-256 du manifest (`ok`, `missing`, `altered`).

`POST …/replay` refait la dernière simulation, tous les scénarios et chaque couple (futur, horizon) déjà rendu, fixe ou animé, sur le jardin actuel et avec les mêmes réglages. Si un calcul est refusé, rien n'est enregistré. Les anciens résultats sont conservés. À jardin et versions égaux, les résultats et les fichiers GLB sont identiques.

## Relevé du terrain (`schema_version` 1.0)

`GET /api/projects/{id}/observations` ; `PUT` et `DELETE …/observations/{observation_id}`.

- Un relevé est un constat : il ne change ni le plan, ni l'inventaire, ni `revision`.
- `observation_id` est un UUID choisi par le téléphone. Renvoyer le même relevé après une coupure rend celui déjà enregistré.
- **Envoi** (formulaire) : `observation` (`captured_at` avec fuseau, `note`, `position`), jusqu'à 12 `photos` et un `audio`. Il faut au moins une photo, un mémo ou une note.
- `position` : latitude, longitude, précision annoncée et heure de la mesure. C'est celle du téléphone, pas du sujet. Elle est `null` si une photo vient de la galerie, sauf accord de l'utilisateur. Elle reste dans la base locale, comme le calage GPS. Si le jardin est calé, le Mac la convertit en mètres sur le plan pour Claude, sans enregistrer le résultat.
- Les photos sont redressées, réduites à 2560 px et réenregistrées sans métadonnées, dans `data/observations/`.
- `transcript` : `pending`, `completed` ou `failed`. Whisper tourne sur le Mac. Sans le groupe `voice`, le mémo reste en attente ; un échec est retenté au démarrage suivant.
- `identifications` : par identifiant de photo, les 3 meilleures espèces de Pl@ntNet (`name` français ou `null`, `latin_name`, `score` de 0 à 1), l'heure et `remaining_requests`, le quota restant s'il est donné. Liste vide : aucune espèce reconnue. Ce sont des propositions : elles ne changent pas l'inventaire.
- `corrections` : par identifiant de photo, l'espèce donnée par l'utilisateur (`name`, `latin_name` ou `null`, `corrected_at`). Elle passe avant `identifications`, qui reste intact, et ne change pas l'inventaire.
- `direction` (facultatif) : `azimuth_deg`, dans le sens horaire depuis le nord, du téléphone vers la plante, et `source` : `photo` (lue dans l'EXIF par le téléphone avant la réduction ; seul cet angle est envoyé), `compass` (boussole du téléphone) ou `manual`. Nord magnétique et nord géographique ne sont pas distingués.
- `distance_m` (facultatif) : distance saisie entre le téléphone et la plante. Avec la position, la direction et `north_angle_deg`, elle donne la place estimée de la plante, calculée à l'affichage et pour Claude, jamais enregistrée.
- `processed_at` : le jardin a été mis à jour d'après ce relevé.
- `plant_ids` et `linked_at` : plantes de l'inventaire tirées du relevé, et moment où elles lui correspondaient. `edited_at` : dernier changement d'espèce, de direction ou de distance après l'envoi. Le relevé est « à vérifier » si une plante reliée n'est plus dans l'inventaire ou si `edited_at` dépasse `linked_at` ; dans ce second cas, il est de nouveau transmis à Claude.

`POST …/observations/{observation_id}/photos/{photo_id}/identify` envoie cette image seule à Pl@ntNet, un service extérieur, sans position, note, mémo ni nom. Un appel fait au plus une demande, sans nouvel essai ; une photo déjà identifiée n'est pas renvoyée. Un échec n'est pas enregistré.

`PUT …/photos/{photo_id}/species` enregistre ou remplace la correction, `DELETE` l'efface. Rien n'est envoyé à Pl@ntNet.

`PUT …/observations/{observation_id}/aim` remplace `direction` et `distance_m`. `PUT …/observations/{observation_id}/plants` remplace `plant_ids` et dit si le relevé est traité (`processed`) ; renvoyer les mêmes plantes confirme qu'elles sont à jour. Aucun des deux ne change l'inventaire ni `revision`.

`PUT /api/plantnet` range la clé dans `data/plantnet.key`, lisible par le seul compte du Mac. `GET` dit seulement si elle existe (`configured`). Elle ne figure dans aucune réponse ni aucun journal.

## Assistant (`/api/assistant`)

Une seule conversation avec Claude Code, dans `data/assistant/state.json`. Active seulement si `GARDEN_ASSISTANT=on`, donc dans le service du téléphone. Chaque appel renvoie l'état complet.

- `status` : `idle`, `thinking`, `implementing`, `checking` ou `deploying`. Le travail continue si le téléphone se déconnecte.
- `POST …/messages` : Claude reçoit le plan, l'inventaire et les relevés à traiter. Leur position est en mètres sur le plan, avec la précision du téléphone et l'écart du calage, jamais en latitude et longitude ; sans calage, elle est dite inconnue. Il n'a que des outils de lecture ; la base et le relief lui sont interdits.
- `garden` : plantes et ruisseaux proposés, validés comme une saisie à la main et liés à une `revision`. `watercourses` contient tous les ruisseaux du plan corrigé, ou `null` si aucun ne change ; contour, zones, échelle et relief ne sont jamais modifiés. `POST …/garden` applique le tout en une seule révision, sauf si le jardin a changé, marque les relevés comme traités et les relie aux plantes qui les citent (`links`).
- `POST …/code` : implémente le plan validé dans le dossier voisin `…-assistant`, sur une branche `assistant/…`. Le serveur commite et relance lui-même `make check` : lint, types, build et données privées dans le diff.
- `POST …/code/deploy` : seulement si la vérification passe et que `main` n'a pas bougé. Si la nouvelle version ne démarre pas, la précédente revient et rien n'est poussé. Sinon, `main` est poussée sur GitHub ; un envoi raté est signalé sans annuler le déploiement.
- `POST …/dictation` : transcrit une demande sans conserver le son.

## Accès à l'API

- Le serveur n'écoute que sur 127.0.0.1. Une demande relayée par Tailscale doit porter l'identité `GARDEN_TAILSCALE_USER` ; sans cette variable, tout accès distant est refusé.
- En local, seuls les noms `127.0.0.1` et `localhost` sont acceptés.
- Une modification demandée par une page d'un autre site est refusée.

## Limites connues

- Les tailles adultes et les taux de croissance sont des ordres de grandeur, non calés sur des mesures. Sol, eau, climat, taille et concurrence sont ignorés.
- Une zone dessinée (boisement, massif, broussailles) ne pousse pas, ne s'étend pas et ne compte pas dans l'ombre calculée : seules les plantes de l'inventaire comptent. Les plantes de décor d'un boisement ou de broussailles font de l'ombre dans la vue 3D, mais pas dans la simulation.
- Les ombres et leur surface sont calculées sur un sol plat, même s'il y a un relief. En 3D, elles suivent la pente.
- Le relief vient d'un modèle au mètre lissé : il montre un vallon, pas un muret ni un talus étroit.
- En 3D, deux ruisseaux qui se rejoignent gardent chacun leur niveau d'eau : une petite marche est possible à la jonction.
- L'échelle est uniforme : la perspective n'est pas corrigée, donc une photo oblique donne des mesures fausses.
- Les espèces de l'inventaire sont saisies ou validées à la main, même avec l'aide de Pl@ntNet ; `confidence` ne vaut que ce que vaut l'observation.
