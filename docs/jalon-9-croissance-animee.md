# Jalon 9 : voir le jardin pousser

## Réalisé

Étapes 1 et 2 : toutes les plantes sont animées, sur sol plat ou en pente. Dans l'étape 3D, choisir l'horizon « Croissance animée, sur 10 ans ». L'enregistrement en vidéo (étape 3) n'est pas fait.

| Mesure, sur une copie de « Les marres » avec relief et un jeune bouleau | Résultat |
|---|---|
| Poids ajouté au GLB | 4,4 Mo (30,5 Mo au total) |
| Génération de la scène animée | 3,5 s, contre 3,0 s pour la scène fixe |
| Lecture, ombres comprises (Apple M4 Pro, 2900 × 1280) | 16,7 ms par image, soit 60 images/s |

Ce qui diffère de la proposition :

- la forme de base est celle d'aujourd'hui, et la cible celle de T+10 ;
- une partie des feuilles naît peu à peu depuis leur branche : avec toutes ses feuilles dès le départ, un bouleau de 1 m formait une boule opaque.

### Pousse par les extrémités (générateur 0.6.0)

Les arbres feuillus et les conifères détaillés ne s'étirent plus :

- le tronc s'allonge par la cime, une branche sort quand la cime dépasse son départ, puis s'allonge par le bout sans monter ;
- des branches basses provisoires garnissent le jeune arbre, puis dépérissent en commençant par les plus basses. À la fin, le tronc est nu jusqu'à la base de couronne de l'espèce ;
- le GLB porte cinq formes (0, 2, 4, 7 et 10 ans), ou trois (0, 4 et 10 ans) si la hauteur augmente de moins de moitié. Entre deux formes, les sommets vont en ligne droite.

Les rameaux feuillés, renouvelés chaque année, glissent avec le bout de leur branche. Les arbustes et les plantes basses gardent l'étirement décrit plus bas.

**Pas encore essayé** : aspect, écart de taille entre deux formes (5 % au plus), poids du fichier, durée de génération et fluidité. Le tableau ci-dessus date d'avant ce changement.

### Saisons (générateur 0.7.0)

Les feuillages caducs changent de couleur, tombent et repoussent : curseur « Mois » dans une scène fixe, chaque année dans la croissance animée. Contrat dans `docs/contrats.md`. Hors périmètre : neige et course du soleil. **Pas encore essayé** : aspect, poids du fichier et fluidité.

### Floraison et rythme de la pousse (générateur 0.8.0)

- **Pousse** : chaque espèce démarre quand ses feuilles sortent, pousse surtout en mai et juin, ralentit en été et s'arrête fin août. Les plantes toujours vertes, dont les conifères, poussent de mai à mi-août. La taille de fin d'année reste celle de la simulation.
- **Fleurs** : 14 espèces ont des bouquets séparés des feuilles, donc visibles aussi sur le bois nu. Les fleurs du genêt et de la ronce ne sont plus peintes sur leur feuillage. Une plante sous la taille minimale de son espèce ne fleurit pas (`backend/app/flowers.py`).
- **Phase** : à côté du mois, repos (décembre à mars), pousse (avril à août) ou automne (septembre à novembre), à titre général ; « floraison » s'ajoute quand une plante de la scène est en fleurs.

| Espèce | Floraison indicative |
|---|---|
| Viorne odorante (*Viburnum farreri*) | Novembre à mars, blanc rosé |
| Ajonc (ajouté ensuite) | Mi-février à mi-juin, jaune |
| Pêcher | Mars, rose |
| Prunier, mirabellier | Fin mars à mi-avril, blanc |
| Poirier, cerisier, amélanchier | Avril, blanc |
| Lilas | Fin avril et mai, mauve |
| Azalée | Avril et mai, rose |
| Genêt | Mai et juin, jaune |
| Sureau, cornouiller sanguin | Fin mai et juin, blanc crème |
| Ronce | Juin et juillet, blanc rosé |
| Arbousier | Octobre à décembre, blanc |

**Pas encore essayé** : le code n'a pas pu être exécuté lors de son écriture. Restent à vérifier la création d'une scène, l'aspect des fleurs et des nouveaux feuillages du genêt et de la ronce, le poids du fichier et la fluidité sur téléphone.

### Chatons, fruits et tapis au sol (générateur 0.9.0)

- **Chatons et fruits** : des bouquets de plus, sur le même principe que les fleurs et avec la même taille minimale par espèce (`backend/app/flowers.py`). Un fruit apparaît petit, grossit, prend sa couleur, puis disparaît.
- **Pétales au sol** : sous les fruitiers et l'amélanchier, à la couleur des fleurs. Chacun s'efface deux semaines après sa chute.
- **Feuilles au sol** : sous les plantes détaillées qui perdent leurs feuilles, à leur couleur d'automne. Le tapis s'épaissit pendant la chute, brunit en hiver et disparaît en mars et avril.
- Ce qui est hors saison n'est pas dessiné.

| Espèce | Chatons (dates indicatives) | Fruits (dates indicatives) |
|---|---|---|
| Noisetier | Janvier à début mars, jaunes | Août et septembre |
| Saules cendré et des vanniers | Mars et avril, argentés puis jaunes | |
| Bouleau | Avril | |
| Châtaignier | Juin et juillet, blanc crème | Septembre et octobre |
| Cerisier, amélanchier | | Juin et juillet |
| Pêcher | | Juillet à septembre |
| Prunier, mirabellier, ronce, sureau | | Août et septembre |
| Poirier, figuier | | Août à octobre |
| Noyer, chêne, cornouiller sanguin | | Septembre et octobre |
| Arbousier | | Octobre à décembre |

Le saule blanc et l'aulne, qui ont une forme simple, n'ont ni chatons ni feuilles au sol. **Pas encore essayé** : là non plus, le code n'a pas pu être exécuté. Restent à vérifier la création d'une scène fixe et animée, l'aspect, le poids du fichier et la fluidité sur téléphone.

### Chutes propres à chaque espèce (générateur 0.10.0)

- **Dans l'air** : feuilles et pétales partent du feuillage ou des fleurs de la plante, descendent en tournant et se posent sur le tapis. Il en tombe peu au début, beaucoup au milieu de la période, puis presque plus. Le tapis et le feuillage suivent la même courbe.
- **Styles** (`backend/app/litter.py`) : le bouleau tourbillonne, le châtaignier et le figuier planent en se balançant, les feuilles de saule vrillent, les folioles du noyer tombent séparées, le ginkgo se vide en une dizaine de jours, le chêne tombe lentement jusqu'à fin décembre et garde un quart de ses feuilles sèches. Les autres espèces ont un style selon la taille de leur feuille.
- **Au sol** : chaque espèce a sa vraie forme de feuille. Châtaignes, noix, glands, noisettes et quelques prunes et mirabelles tombent en chute libre, restent deux semaines, puis s'effacent en un mois.
- **Temps réel** : les chutes ne suivent pas la vitesse de lecture. Pour en profiter, choisir ×1 ou moins, se promener, ou rester sur un mois de chute avec le curseur.
- **Téléphone** : 220 éléments en l'air au plus, surtout autour des plantes proches, 30 images par seconde, et rien hors saison. Un bouton coupe les chutes ; elles sont coupées d'office si l'appareil demande moins d'animations. De loin, les éléments sont agrandis pour rester visibles.

Hors périmètre : vent dans les branches, feuilles emportées au loin. Un fruit au sol est une image à plat. **Pas encore essayé** : aucune scène n'a pu être créée lors de l'écriture. Restent à vérifier la création d'une scène fixe et animée, l'aspect des chutes et des tapis, le poids du fichier (une image de plus par espèce) et la fluidité sur téléphone.

### Vitesse de lecture

Liste « Vitesse » à côté de « Lecture » : ×0,2 (environ 1 h 23 pour 10 ans), ×0,5 (33 min), ×1 (17 min), ×2, ×5, ×10, ×20 (par défaut, 5 s par année), ×40 et ×100 (1 s par année). Elle se change pendant la lecture et le choix est gardé dans le navigateur. Le GLB ne change pas : les scènes déjà animées en profitent.

### Promenade à la première personne

Bouton « Se promener » sous toute scène 3D, fixe ou animée. Marche : `frontend/src/walk.ts` ; commandes : `frontend/src/WalkOverlay.tsx`. Le GLB ne change pas.

- Yeux à 1,60 m du sol affiché, relief compris. Départ près du centre de la parcelle, hors des mares et si possible des plantes. On reste sur le terrain affiché, mais on traverse les plantes et les mares.
- Manette tactile à gauche, flèches ou ZQSD ; glisser, au doigt ou à la souris, tourne le regard. L'allure (1,5 m/s) ne dépend pas de la vitesse de la pousse.
- Plein écran si le navigateur l'accepte, sinon la vue remplit la page. L'écran reste allumé si le téléphone le permet.
- Les commandes s'effacent après 4 s et reviennent d'un toucher. Quitter ramène à la vue d'ensemble, à la même année.
- Les ombres sont recalculées une fois par seconde au plus, et l'image seulement si elle change.

**Pas encore essayé** dans un navigateur ni sur un téléphone : marche, manette, plein écran, veille de l'écran, aspect de près et fluidité.

### Limite

À l'année 0, une plante détaillée n'est pas identique à sa scène fixe d'aujourd'hui, car elle a les rameaux de T+10. Ses dimensions, elles, sont les mêmes.

---

# Analyse

Proposition du 27 décembre 2026. Elle prolonge la spécification (§14 : « animations et comparaison temporelle »), à faire après le jalon 8.

## Résultat attendu

L'utilisateur appuie sur « Lecture » et voit son jardin pousser d'aujourd'hui à T+10 en 50 secondes. Il peut tourner autour, mettre en pause et aller à l'année de son choix.

## Décisions proposées

1. **Une seule scène animée**, et non une succession de scènes. Le fichier GLB contient chaque plante à T+10, avec sa forme d'aujourd'hui. Le viewer passe de l'une à l'autre.
2. **La croissance vient du moteur**, année par année. Le viewer lit une animation glTF standard et ne connaît aucune formule.
3. **Les feuilles gardent leur taille.** Ce sont les branches qui s'allongent : agrandir toute la plante ferait aussi grossir les feuilles.
4. **Une seule saison**, comme au jalon 7. Pas d'hiver ni de chute des feuilles.

### Pourquoi ne pas enchaîner des scènes annuelles

Les rameaux sont répartis selon la longueur de leur branche : quand elle s'allonge, leur nombre et leur place changent. Le bouleau passe ainsi de 68 592 triangles aujourd'hui à 94 992 à T+5, puis 90 832 à T+10. Des rameaux sauteraient d'une année à l'autre, et onze scènes pèseraient bien plus lourd.

## Ce que disent les mesures sur « Les marres »

| Constat | Valeur |
|---|---|
| Scène fixe à T+10 | 19,4 Mo, dont 5,4 Mo d'images |
| Sommets | 293 000 |
| Ajout estimé pour la forme d'aujourd'hui | 3,5 Mo pour les positions |
| Bouleau, d'aujourd'hui à T+10 | de 8,0 à 12,8 m de haut |
| Saule cendré | de 3,0 à 4,4 m |
| Conifère | de 15,0 à 18,4 m |
| Ronce | de 1,2 à 1,8 m, largeur inchangée (10 m) |
| Fougère aigle | de 1,2 à 1,4 m, largeur inchangée (8 m) |

- **L'effet sera modéré sur ce jardin** : ses plantes sont déjà grandes. Il sera plus fort sur une plante jeune, par exemple la candidate d'un scénario.
- Les couverts et les genêts ne s'étendent pas : leur largeur mesurée atteint ou dépasse déjà la taille adulte du catalogue. C'est une limite du moteur, pas de l'animation.
- **Une seule valeur d'avancement par plante suffit.** Hauteur et couronne suivent le même taux : passer en ligne droite de la forme d'aujourd'hui à celle de T+10 redonne les tailles du moteur chaque année, à 0,1 mm près (vérifié sur tout le catalogue).

## Conception

### Contrats

- `SimulationResult.growth`, facultatif : pour chaque plante, hauteur et couronne de l'année 0 à l'année 10. Les quatre états, leurs surfaces et leurs alertes ne changent pas.
- `ENGINE_VERSION` augmente. Une ancienne simulation reste lisible, mais il faut la relancer pour l'animer : l'écran le dit.
- Demande de rendu : `animated`, faux par défaut. Un rendu animé va toujours de 0 à 10 ans. Le RenderSpec copie `growth` et reste autonome.
- `POST …/replay` distingue rendu fixe et rendu animé du même futur.

### Scène 3D

- **Plante détaillée** : le maillage de T+10 porte une cible de déformation (« morph target ») vers la forme d'aujourd'hui. Les branches sont ramenées à la taille actuelle, puis les feuilles y sont reposées à leur taille réelle, dans le même ordre.
- **Forme simple** : seule l'échelle du nœud est animée.
- **Animation** : une clé par an, cinq secondes par an. Le ralentissement de la croissance avec l'âge reste visible.
- **Relief (jalon 8)** : les deux formes suivent la pente, donc les étapes intermédiaires aussi. Étirer un couvert entier l'en décollerait.

À l'année 0, l'animation a autant de rameaux qu'à T+10 : la plante y paraît plus touffue que dans la scène fixe d'aujourd'hui. Pour une plante de moins de 2 m, réduite d'un bloc par le jalon 7, les feuilles restent réduites elles aussi.

### Viewer

- Boutons « Lecture » et « Pause », curseur de 0 à 10 ans, année affichée.
- Cadrage calculé sur T+10 : rien ne sort de l'image pendant la lecture.
- Il ne redessine en continu que pendant la lecture. Les ombres, aujourd'hui calculées une seule fois, le sont alors à chaque image.
- Pas de lecture automatique.

## Découpage

1. **Tranche complète** : contrat, bouleau et formes simples animés, lecture et curseur. Mesure des budgets.
2. **Autres plantes détaillées** : genêt, saule cendré, jonc, fougère et ronce.
3. **Vidéo, si elle est utile** : enregistrement depuis le navigateur, sans dépendance ajoutée.

L'étape 1 suffit pour juger si la pousse est crédible.

## Budgets

Cibles à mesurer dès l'étape 1, sur « Les marres ».

| Mesure | Cible |
|---|---|
| Poids ajouté au GLB | 5 Mo au plus |
| Génération de la scène animée | 5 s au plus |
| Lecture, ombres comprises (Apple M4 Pro) | 30 images/s au moins |

Si les ombres coûtent trop cher, elles sont recalculées moins souvent ou en plus basse définition pendant la lecture.

## Critères d'acceptation

- À chaque année, hauteur et couronne sont à moins de 5 % de la simulation.
- Aucun rameau n'apparaît ni ne disparaît brusquement.
- Le pied des plantes ne bouge pas.
- Un scénario s'anime comme le jardin actuel.
- Les rendus fixes donnent le même contenu qu'avant.
- Même spécification et mêmes versions : même fichier, octet pour octet.

## Tests

- **pytest** : croissance annuelle égale aux états à 0, 1, 5 et 10 ans, dimensions aux deux formes et à mi-parcours, même nombre de sommets dans les deux, clés d'animation, ancienne simulation relue puis refusée pour l'animation.
- **Playwright** : lecture, pause et curseur changent réellement l'image, aucune erreur WebGL.
- **Manuel** : fluidité et crédibilité de la pousse.

## Hors périmètre

Saisons, vent, naissance ou mort d'une plante, extension des zones dessinées, concurrence entre plantes, course du soleil.

## Risques

| Risque | Garde-fou |
|---|---|
| Pousse prise pour une prédiction | Mention « indicatif » à côté du curseur |
| Effet trop discret sur des plantes déjà grandes | Essai avec une jeune plante candidate dès l'étape 1 |
| Forme jeune peu crédible, car trop touffue | Comparaison avec la scène fixe d'aujourd'hui |
| Conflit avec le jalon 8, qui modifie `scene.py` | Commencer après son merge |

## Questions ouvertes

1. L'animation dans l'application suffit-elle, ou faut-il aussi un fichier vidéo à partager ?
2. Faut-il partir du jardin actuel seulement, ou aussi pouvoir ajouter plusieurs jeunes plantes ? Aujourd'hui, un scénario n'en accepte qu'une.
