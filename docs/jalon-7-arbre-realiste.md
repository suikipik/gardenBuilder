# Jalon 7 : une essence devient réaliste

## Réalisé

| Espèce | Ce qui la fait reconnaître | Code |
|---|---|---|
| Bouleau verruqueux | Écorce blanche, rameaux retombants, feuilles triangulaires dentées | `trees.py` |
| Saule cendré | Buisson en dôme à tiges multiples, feuilles ovales gris-vert | `shrubs.py` |
| Genêt à balais | Tiges vertes dressées, fleurs jaunes | `shrubs.py` |
| Jonc diffus | Touffes de tiges rondes, inflorescences brunes sur le côté | `covers.py` |
| Fougère aigle | Frondes triangulaires divisées, sur de longs pétioles | `covers.py` |
| Ronce | Tiges arquées entremêlées, folioles dentées, quelques fleurs | `covers.py` |

La saison représentée est la fin du printemps, quand le genêt fleurit et que le bouleau est en feuilles. Les saisons et les fleurs sont venues ensuite (`docs/jalon-9-croissance-animee.md`). Un arbuste bien plus large que haut, comme la « bande de genêts » de 8 m, devient un fourré de plusieurs pieds. Les plantes « à identifier », l'aulne et le saule blanc gardent une forme simple.

### Extension aux espèces des relevés

Écrite le 28 décembre 2026. **Aspect, poids du fichier et fluidité restent à vérifier** : le code n'a pas pu être exécuté lors de son écriture.

| Plantes | Code |
|---|---|
| Chêne, châtaignier, noyer, cerisier, prunier, mirabellier, pêcher, poirier, figuier, ginkgo, arbre à caramel | Modèle du bouleau, réglé par espèce dans `species_models.py` |
| Noisetier, sureau, lilas, arbousier, cornouiller, amélanchier, viorne, azalée, saule des vanniers | Modèle d'arbuste, réglé par espèce dans `species_models.py` |
| Ajonc d'Europe | Modèle du genêt, plus trapu et épineux, réglé dans `species_models.py` |
| Épicéa de Sitka, cèdre du Japon | `conifers.py` |
| Bambou géant | `bamboo.py` |

Leurs feuillages sont dessinés au moment du rendu (`foliage.py`). Le détail total de la scène est partagé entre les plantes (`docs/contrats.md`).

### Pourquoi une génération par programme

Le bouleau est généré par le worker (`backend/app/trees.py`), avec une écorce CC0 et des feuilles dessinées. **C'est la solution de secours prévue plus bas**, retenue parce qu'aucune bibliothèque gratuite vérifiée ne fournit de bouleau utilisable ici :

- PlantCatalog n'en a pas et demande sans doute un PC Windows ;
- le modèle Maxtree est payant, et l'achat n'est pas décidé ;
- les feuilles d'EZ-Tree sont celles d'un tremble en automne, issues d'une photo d'origine non précisée.

| Mesure | Résultat |
|---|---|
| Dimensions aux quatre horizons | À moins de 5 % de la simulation |
| Triangles par plante | 100 000 au plus (vérifié par test) |
| Scène « Les marres » complète | 18 à 20 Mo, produite en 2,5 s environ |
| Navigation près du genêt ou du saule (Apple M4 Pro, 2500 × 1280) | 16,7 ms par image, soit 60 images/s |

Ce qui diffère de la proposition : pas de bibliothèque locale `data/assets/` ni de script Blender, inutiles tant qu'aucun modèle n'est acheté. Le GLB sait déjà porter normales, UV, textures et découpe, dont un modèle importé aura besoin.

Limites : une seule saison ; quand un fourré de genêts grandit, ses pieds se réorganisent ; pas de lumière à travers les feuilles ; au-delà d'environ 11 m, les feuilles s'agrandissent pour borner le fichier (environ 25 % à T+10, presque le double sur un bouleau adulte de 20 m). Bouleau validé par l'utilisateur le 27 décembre 2026.

## Analyse initiale

Écrite le 27 décembre 2026, avant la réalisation. Elle prolonge la spécification (§14 : « catalogue d'assets plus riche »). Le jalon 6 garde les formes simples ; le réalisme commence ici, puis s'étend aux autres plantes.

## Décisions proposées

1. **S'appuyer sur des bibliothèques de plantes 3D par espèce**, faites par des spécialistes, plutôt que modéliser nous-mêmes.
2. **Essence pilote : le bouleau verruqueux** (`betula-pendula`), seul arbre feuillu identifié du jardin « Les marres ».
3. **Une bibliothèque locale unique** : chaque modèle, quelle que soit sa source, est préparé une fois puis rangé au même format. Ajouter une espèce ne demande alors plus de code.
4. **Génération procédurale en secours**, pour les espèces absentes des bibliothèques.

## Résultat attendu

L'utilisateur demande un rendu contenant un bouleau, s'en approche et le reconnaît sans lire son nom. Sa hauteur et sa couronne sont celles de la simulation : de 8,00 m × 4,00 m aujourd'hui à 12,82 m × 5,61 m à T+10.

## Bibliothèques étudiées

| Source | Contenu utile | Coût et droits | Avis |
|---|---|---|---|
| [PlantCatalog](https://www.bentley.com/software/e-on-software-free-downloads/) (Bentley) | 194 espèces, plusieurs tailles par espèce. Export FBX, USD, Alembic par PlantFactory | Gratuit. Usage commercial et intégration permis, revente interdite | **Source principale**, si on dispose d'un poste compatible |
| [Maxtree vol. 125](https://maxtree.org/products/plant-models-vol-125/) | Bouleau, aulne, chêne pédonculé et 9 autres arbres, en FBX et Blender | À partir de 26 $ par modèle, 125 $ le volume. Ni revente ni transmission | **Retenue pour le bouleau** |
| Megascans (Fab) | 22 aulnes glutineux | Gratuit, mais signalé comme réservé à Unreal Engine | Écartée |
| [Poly Haven](https://polyhaven.com/models) | Sapins, pins, espèces africaines ; aucune de nos espèces feuillues | CC0 | Appoint pour le conifère |
| [The Grove](https://www.cgchannel.com/2026/02/f12-releases-the-grove-2-3-for-blender-and-houdini/) | Simule la croissance d'arbres dans Blender | 99 € et plus, rameaux à 9,69 € par espèce | Alternative si l'on veut beaucoup d'âges |
| [EZ-Tree](https://github.com/dgreenheck/ez-tree) | Générateur, écorce de bouleau, feuilles de tremble | MIT | Secours |

**Contrainte de PlantFactory** : compatible Windows, ou macOS 10.14 à 12 selon [CG Channel](https://www.cgchannel.com/2024/05/download-e-ons-plantfactory-plantcatalog-and-vue-for-free/). Ce poste est sous macOS 26 : il faut sans doute un PC Windows. Le logiciel n'est plus développé.

### Couverture de nos espèces

Pour PlantCatalog, d'après la [liste non officielle PF2B](https://pf2b.roberd.net/plants/). « Non trouvé » signifie absent des pages consultées, pas forcément du marché.

| Espèce | Dans le jardin | Source |
|---|---|---|
| Bouleau verruqueux | 1 | Maxtree ; absent de PlantCatalog |
| Chêne pédonculé | 0 | PlantCatalog, de 0,8 à 17 m ; Maxtree |
| Saule blanc | 0 | PlantCatalog, de 1,25 à 15 m |
| Aulne glutineux | 0 | Maxtree |
| Noisetier | 0 | Bibliothèque fournie avec PlantFactory |
| Jonc diffus | 2 | Proche seulement : cultivar en spirale, jonc rigide |
| Fougère aigle | 1 | Proche seulement : fougère mâle |
| Genêt, saule cendré, ronce | 4 | Non trouvé |
| Conifère | 1 | Épicéa ou pin sylvestre, après identification |

Les arbres sont donc bien couverts ; les arbustes et couverts de prairie humide, nettement moins.

### Données botaniques

[Tallo](https://doi.org/10.5281/zenodo.6637599) (CC BY 4.0) contient 498 838 arbres mesurés, dont 1 617 bouleaux verruqueux, 2 448 chênes pédonculés, 166 noisetiers et 71 aulnes, mais aucun saule blanc. Elle ne contient pas de modèle 3D, mais permettra de caler les proportions du catalogue.

Exemple : entre 7 et 9 m, la couronne médiane des bouleaux y est de 2,2 m (18 arbres), contre 4 m par défaut chez nous. L'écart n'est pas forcément une erreur, car un arbre isolé s'étale plus qu'en forêt. Ce calage modifie la simulation et `ENGINE_VERSION` : il fera l'objet d'un changement séparé.

## Conception

### Préparation, une fois par modèle

Script hors ligne avec Blender, à installer (absent du poste, inutile à l'exécution) :

1. importer le FBX et vérifier l'échelle en mètres ;
2. poser le pied à l'origine et mesurer hauteur et couronne ;
3. réduire les polygones et les textures ;
4. exporter en GLB, avec une fiche : espèce, dimensions, source, licence, SHA-256.

### Rangement

- Les modèles sous licence restent dans `data/assets/`, déjà ignoré par Git. **Le dépôt est public : les y mettre reviendrait à les redistribuer.**
- Le dépôt contient seulement le script, les fiches et un petit modèle de test libre.
- Sans modèle installé, l'espèce garde sa forme simple. L'application et la CI marchent donc sans achat.

### Rendu

- Le choix du modèle se fait à la création du RenderSpec, qui le fige dans `asset_key`. Le schéma ne change pas.
- Le worker prend le modèle préparé et l'ajuste aux dimensions simulées. Avec plusieurs tailles, il part de la plus proche pour limiter l'étirement des feuilles.
- Le manifest enregistre le SHA-256 des modèles utilisés, avec une évolution de son `schema_version`.
- Un modèle retiré ensuite donne l'erreur existante `UNKNOWN_ASSET`.
- Les anciens rendus restent valides. Relancer une ancienne demande garde l'ancien modèle ; il faut une nouvelle demande.

`scene.py` ne sait écrire que des positions et des couleurs. Il devra intégrer normales, UV, textures et découpe des feuilles.

### Viewer

Toujours en lecture seule : lumière d'ambiance, rendu des tons, feuilles visibles des deux faces, ombres découpées, libération des textures et texte d'aide corrigé. Il faut aussi une vue rapprochée par plante : sur 7 200 m², un arbre de 8 m est minuscule.

## Budgets

Cibles estimées, à mesurer dès la première étape. Les modèles PlantCatalog vont de quelques milliers à 4 millions de polygones : la réduction est indispensable.

| Mesure | Cible |
|---|---|
| Triangles par arbre | 100 000 au plus |
| Modèle préparé, textures comprises | 10 Mo au plus |
| Navigation, un bouleau et 13 formes simples (Apple M4 Pro) | 60 images/s |

## Découpage

1. **Tranche complète avec un modèle libre** : un arbre texturé Poly Haven, de la préparation au viewer. Aucun achat, le pipeline est prouvé.
2. **Bouleau** : achat, préparation, dimensions exactes.
3. **Lumière et vue rapprochée**.
4. **Validation visuelle** par l'utilisateur, puis documentation.

## Critères d'acceptation

- L'utilisateur reconnaît un bouleau à 3 m, 15 m et en vue d'ensemble.
- Hauteur et couronne correspondent à la simulation, à 5 % près, aux quatre horizons.
- Mêmes spécification, versions et modèles : même fichier, octet pour octet.
- Sans modèle installé, tout le parcours fonctionne avec les formes simples.
- Aucun fichier sous licence n'est dans Git.
- Les budgets sont mesurés et respectés.

## Tests

- **pytest** : dimensions, fichier identique, textures et UV valides, repli sans modèle, modèle retiré, SHA-256 dans le manifest, anciens modèles inchangés.
- **Playwright** : une scène texturée se charge avec le modèle de test, la vue rapprochée fonctionne.
- **Manuel** : captures aux trois distances. Un test automatique ne prouve pas le réalisme.

## Suite : les autres plantes

Lots A et B réalisés dans ce jalon, sauf le noisetier.

| Lot | Plantes | Présentes | Travail |
|---|---|---|---|
| A. Arbustes | Genêt, saule cendré, noisetier | 3 | Chercher les modèles, sinon génération procédurale |
| B. Couverts | Jonc, fougère, ronce | 4 | Répéter des touffes sur la surface, jusqu'à 10 m de diamètre |
| C. Autres feuillus | Chêne, saule blanc, aulne | 0 | Préparer les modèles existants |
| D. Conifère | À identifier | 1 | Identifier, puis préparer |

- Les **6 plantes « à identifier »** (conifère compris) gardent un modèle neutre : un aspect d'espèce ferait passer une inconnue pour une certitude.
- Un jardin entier demandera de partager les maillages entre plantes (*instancing*) et sans doute des niveaux de détail, à traiter au lot B.

## Hors périmètre

Saisons, vent, copie de l'arbre réel d'après photo, sol et herbe réalistes, rendu par IA. Le réalisme est celui de l'espèce, pas du sujet précis.

## Risques et points à lever

| Point | Garde-fou |
|---|---|
| Nombre de tailles du bouleau Maxtree inconnu | Le vérifier avant l'achat |
| Licence Maxtree muette sur le web : un GLB consultable contient le modèle | Usage local d'abord ; accord écrit avant toute mise en ligne |
| Modèle trop lourd ou dégradé par la réduction | Étape 1 sur un modèle gratuit |
| Même modèle répété visible | Rotation propre à chaque plante, puis variantes |
| Image prise pour une prédiction | Mention « aspect indicatif de l'espèce » dans le viewer |
