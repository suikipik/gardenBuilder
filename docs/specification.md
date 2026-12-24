## Spécification POC v1.0 — Vertical Slice First

**Version :** 1.0  
**Date :** 21 décembre 2026  
**Stratégie de développement :** Walking Skeleton / Vertical Slice First

---

# 1. Décision produit et philosophie de développement

La première étape du projet consiste à réaliser un workflow complet, de bout en bout.

Le but n'est pas de produire immédiatement une cartographie précise, une simulation botanique avancée ou une 3D photoréaliste. Le but est de prouver que toutes les briques techniques communiquent et qu'un utilisateur peut parcourir le processus sans intervention manuelle dans les données.

La stratégie retenue est **Vertical Slice First**, également appelée **Walking Skeleton**.

On construit d'abord une tranche verticale très simple de chaque couche, reliée aux autres, puis on enrichit progressivement les différentes couches.

### Ce que cela change concrètement

- **Avant :** développer séparément la cartographie, l'inventaire botanique, le moteur de croissance, les scénarios et le rendu 3D, puis tenter de les intégrer.
- **Maintenant :** réaliser un petit cas réel qui traverse toutes ces étapes, même si chacune est initialement simplifiée.
- Les interfaces et formats d'échange sont définis tôt.
- Les algorithmes internes restent remplaçables.
- Une fonctionnalité n'est considérée comme intégrée que lorsqu'elle fonctionne dans le workflow complet.

### Objectif de réussite du POC

En quelques minutes, l'utilisateur doit pouvoir :

1. Importer une photo d'un petit jardin.
2. Construire un plan 2D simple.
3. Placer quelques végétaux.
4. Lancer une simulation à plusieurs horizons.
5. Tester l'ajout d'une plante.
6. Comparer deux configurations.
7. Obtenir une scène 3D consultable correspondant à un état simulé.

Le POC doit être démontrable sur un cas concret et reproductible.

Il ne doit pas dépendre d'une suite de manipulations cachées par un développeur.

---

# 2. Périmètre du premier workflow

Le premier parcours traverse les six couches principales du projet.

|Étape|Entrée|Résultat attendu|
|---|---|---|
|1. Photo|Une image du jardin|Image enregistrée et associée au projet|
|2. Plan 2D|Photo, contour, échelle et nord|Parcelle, zones et repère spatial|
|3. Inventaire|Plan et placements manuels|Trois objets végétaux minimum|
|4. Simulation|Inventaire et paramètres|États T+1, T+5 et T+10|
|5. Scénario|État de référence et plante candidate|Variante comparée à la référence|
|6. 3D|État choisi et RenderSpec|Scène GLB consultable|
|7. Persistance|Projet, simulation, scénario et rendu|Possibilité de retrouver le travail|

### Simplifications assumées pour le POC

- Une seule parcelle de petite taille.
- Une seule photo principale.
- Contour de parcelle dessiné manuellement.
- Échelle définie par une distance connue entre deux points.
- Orientation nord saisie manuellement.
- Trois objets végétaux : un arbre, un arbuste et une zone végétalisée.
- Espèces choisies dans un mini-catalogue.
- Croissance déterministe simplifiée.
- Modèles 3D proxy ou low-poly.
- Pas de reconnaissance botanique automatique obligatoire.
- Pas de rendu photoréaliste.

Ces simplifications ne sont pas des défauts : elles permettent de valider le workflow avant d'investir dans la précision.

---

# 3. Parcours utilisateur cible

## Écran A — Créer un jardin

Fonctionnalités :

- Créer un projet et lui donner un nom.
- Importer une photo depuis l'ordinateur.
- Afficher la photo.
- Enregistrer le projet.

Résultat : un projet contenant une photo source.

## Écran B — Construire le plan 2D

Fonctionnalités :

- Dessiner le contour de la parcelle sur la photo.
- Définir une distance réelle entre deux points pour établir l'échelle.
- Indiquer le nord.
- Créer une ou deux zones simples : terrasse, massif, pelouse.
- Afficher le plan 2D avec une grille ou des repères métriques.

Résultat : une parcelle définie dans un repère local métrique.

## Écran C — Inventorier les végétaux

Fonctionnalités :

- Placer au moins trois éléments végétaux sur le plan.
- Pour chaque élément : nom, type, position, hauteur, diamètre de couronne et confiance de l'identification.
- Permettre de modifier les valeurs manuellement.
- Afficher une représentation de la couronne au sol.

Résultat : un inventaire structuré et sauvegardé.

## Écran D — Simuler l'évolution

Fonctionnalités :

- Choisir les horizons T+1, T+5 et T+10.
- Lancer le calcul.
- Afficher un état par horizon.
- Visualiser les couronnes et les zones d'ombre simplifiées.
- Afficher quelques métriques :
    - surface couverte ;
    - hauteur estimée ;
    - proximité et conflits entre couronnes.

Résultat : plusieurs états temporels calculés et comparables.

## Écran E — Tester un scénario

Fonctionnalités :

- Choisir une plante candidate dans le mini-catalogue.
- La placer à un emplacement choisi.
- Calculer une variante sans modifier le scénario de référence.
- Comparer les métriques et afficher les alertes.

Résultat : un scénario alternatif indépendant.

## Écran F — Consulter la 3D

Fonctionnalités :

- Générer une demande de rendu à partir d'un état choisi.
- Lancer un worker de rendu asynchrone.
- Afficher le statut du travail :
    - en attente ;
    - en cours ;
    - terminé ;
    - en erreur.
- Charger le fichier GLB dans un viewer 3D navigable.
- Permettre de retrouver le rendu depuis le projet.

Résultat : une première scène 3D consultable et persistée.

**Règle UX :** à chaque étape, l'application doit afficher un résultat tangible et une action claire pour continuer.

---

# 4. Architecture minimale cible

L'architecture doit être assez simple pour permettre un développement rapide, mais suffisamment structurée pour éviter une réécriture complète après le POC.

|Composant|Responsabilité|
|---|---|
|Frontend web|Parcours, plan 2D, formulaires, visualisations et viewer|
|API backend|Projets, validation, simulation, scénarios et tâches|
|Base de données|Projets, parcelles, inventaire, scénarios, simulations et jobs|
|Stockage fichiers|Photos, GLB, manifestes et artefacts|
|Worker asynchrone|Génération de scènes 3D|
|Viewer 3D|Lecture et navigation dans une scène GLB|

### Pile technique indicative

- **Frontend :** React + TypeScript + Vite.
- **Backend :** Python + FastAPI + Pydantic.
- **Base de données :** SQLite au départ, PostgreSQL ensuite.
- **2D :** SVG ou canvas avec coordonnées métriques normalisées.
- **3D :** Three.js et glTF/GLB.
- **Tests backend :** pytest.
- **Tests navigateur :** Playwright.

Cette pile est une proposition pragmatique, pas une contrainte irréversible.

Le critère principal est la simplicité d'intégration et la capacité à tester chaque contrat.

---

# 5. Contrats de données entre les couches

Les contrats doivent être définis tôt, versionnés et testés.

Les modules ne doivent pas échanger des objets internes propres à leur implémentation. Ils échangent des structures explicites.

## 5.1 Projet et parcelle

Le projet regroupe les ressources et les versions de travail.

La parcelle définit le système de coordonnées de référence.

Les coordonnées du jardin sont exprimées dans un repère local métrique, indépendant de l'écran et du viewer 3D.

Exemple conceptuel :

```json
{
  "schema_version": "1.0",
  "parcel_id": "parcel-001",
  "units": "m",
  "north_angle_deg": 0,
  "boundary": [
    [0, 0],
    [8, 0],
    [8, 6],
    [0, 6]
  ],
  "zones": [
    {
      "id": "zone-1",
      "type": "lawn",
      "polygon": [
        [0, 0],
        [4, 0],
        [4, 3],
        [0, 3]
      ]
    }
  ]
}
```

## 5.2 Inventaire végétal

Chaque plante est une entité indépendante avec une position dans le repère de la parcelle et des paramètres simplifiés.

Le niveau de confiance permet de distinguer une mesure fiable d'une estimation.

```json
{
  "id": "plant-001",
  "species_id": "species-example",
  "position_m": [2.4, 1.8],
  "height_m": 2.2,
  "crown_diameter_m": 1.6,
  "confidence": 0.75,
  "source": "manual"
}
```

## 5.3 Résultat de simulation

Le moteur reçoit une version de la parcelle, un inventaire et des paramètres.

Il retourne des états par horizon, avec des métriques et des alertes explicables.

```json
{
  "simulation_id": "sim-001",
  "engine_version": "0.1.0",
  "input_revision": "project-rev-12",
  "horizons": [1, 5, 10],
  "metrics": {
    "covered_area_m2": 18.4,
    "conflict_count": 1
  },
  "alerts": [
    {
      "code": "CROWN_OVERLAP",
      "severity": "warning",
      "plant_ids": ["plant-001", "plant-002"]
    }
  ]
}
```

## 5.4 Scénario

Un scénario référence une base et décrit les modifications testées.

La simulation de la variante ne doit jamais écraser la référence.

Un scénario doit conserver :

- l'identifiant du projet de référence ;
- la révision de référence ;
- les modifications appliquées ;
- les résultats de simulation ;
- la date de calcul ;
- la version du moteur.

## 5.5 RenderSpec et manifest

Le RenderSpec est une demande de rendu immuable.

Il décrit l'état à représenter, les objets, les horizons et les paramètres de génération.

Le worker ne doit pas relire un état de projet qui aurait changé entre-temps.

Exemple :

```json
{
  "schema_version": "1.0",
  "render_id": "render-001",
  "source_simulation_id": "sim-001",
  "horizon": 5,
  "coordinate_system": "parcel-local-meters",
  "plants": [
    {
      "plant_id": "plant-001",
      "asset_key": "tree-proxy-01",
      "position": [2.4, 1.8],
      "scale": [1, 1, 1]
    }
  ],
  "output_format": "glb"
}
```

Le manifest décrit les artefacts produits.

```json
{
  "render_id": "render-001",
  "status": "completed",
  "artifacts": [
    {
      "type": "scene",
      "path": "scene.glb"
    }
  ],
  "generator_version": "0.1.0"
}
```

### Règles communes des contrats

- Chaque contrat possède un numéro de version de schéma.
- Les unités sont explicites.
- Les coordonnées spatiales utilisent le repère métrique local.
- Les identifiants sont stables.
- Les références entre objets sont vérifiées.
- Les résultats de simulation enregistrent la version du moteur et la révision des entrées.
- Un rendu est reproductible à partir de son RenderSpec et des versions de son générateur et de son catalogue.
- Les données métier du jardin ne dépendent pas de Three.js ni d'un format de scène particulier.

---

# 6. Les six micro-jalons du Walking Skeleton

Chaque jalon doit produire un résultat utilisable, accompagné de tests.

## Jalon 1 — Une photo devient un jardin

### À construire

- Création de projet.
- Import photo.
- Contour manuel de parcelle.
- Calibration par distance connue.
- Orientation nord saisie.
- Sauvegarde.
- Affichage d'un plan 2D élémentaire.

### Critères d'acceptation

- La photo est retrouvable après rechargement.
- Le contour est sauvegardé.
- Une distance connue produit une échelle cohérente.
- Le plan 2D est affiché dans le repère métrique.

### Tests

- Import et lecture du fichier.
- Validation de polygone.
- Conversion pixels/mètres.
- Persistance et rechargement.

## Jalon 2 — Un plan contient des plantes

### À construire

- Placement manuel de trois éléments végétaux.
- Fiche simplifiée.
- Catalogue minimal.
- Représentation 2D des couronnes.

### Critères d'acceptation

Chaque élément possède :

- un identifiant ;
- une position métrique ;
- une hauteur ;
- un diamètre de couronne ;
- un niveau de confiance.

Les éléments sont retrouvés après rechargement.

### Tests

- Création, modification et suppression.
- Validation des dimensions.
- Conversion entre coordonnées écran et coordonnées parcelle.

## Jalon 3 — Le jardin évolue

### À construire

- Moteur déterministe simple.
- Calcul T+1, T+5 et T+10.
- Évolution des dimensions.
- Premières ombres simplifiées.
- Détection de recouvrements.

### Critères d'acceptation

- Mêmes entrées et même version moteur donnent le même résultat.
- Les trois horizons sont disponibles.
- Les métriques et alertes sont affichées.

### Tests

- Tests unitaires des formules.
- Cas de chevauchement connu.
- Stabilité des résultats.
- Validation des unités.

## Jalon 4 — Un scénario compare deux futurs

### À construire

- Ajout d'une plante candidate dans une copie logique du jardin.
- Simulation de la variante.
- Comparaison à la référence.

### Critères d'acceptation

- La référence n'est pas modifiée.
- La variante possède son propre identifiant.
- Les différences de métriques et alertes sont visibles.

### Tests

- Isolation de la variante.
- Comparaison de métriques.
- Vérification que le scénario peut être relancé.

## Jalon 5 — Un état devient une scène 3D

### À construire

- Création du RenderSpec.
- Worker asynchrone.
- Catalogue de modèles proxy.
- Génération GLB.
- Manifest.
- Viewer read-only.

### Critères d'acceptation

- Le job passe par des états observables.
- Le GLB est produit et chargé.
- Le rendu correspond à l'horizon et à la variante demandés.
- Une erreur est visible et diagnostiquable.

### Tests

- Validation du RenderSpec.
- Test du worker sur un cas fixe.
- Existence et validité du manifest.
- Chargement du GLB dans le viewer.

## Jalon 6 — Le parcours est reproductible

### À construire

- Persistance complète du projet.
- Persistance de l'inventaire, des simulations, scénarios, RenderSpecs et rendus.
- Reprise après fermeture.
- Page de synthèse du projet.

### Critères d'acceptation

- Un utilisateur peut rouvrir le projet et retrouver les résultats.
- Un rendu est relié à sa source.
- Les versions et statuts sont visibles.
- Le workflow peut être rejoué.

### Tests

- Test de parcours de bout en bout automatisé.
- Fermeture et réouverture.
- Contrôle des liens entre objets et artefacts.

---

# 7. Simulation : ambition réaliste du POC

Le moteur doit être utile pour valider la chaîne et produire des résultats visuels cohérents.

Il ne doit pas prétendre prédire exactement la biologie d'un jardin réel.

### Modèle de croissance minimal

- Chaque espèce du mini-catalogue possède des paramètres simples : hauteur cible, diamètre de couronne cible, vitesse de croissance indicative et éventuelles limites.
- Chaque instance possède un âge ou un état initial ainsi que ses dimensions mesurées ou estimées.
- Le moteur calcule les dimensions à T+N à partir de règles déterministes simples et bornées.
- Les couronnes peuvent être représentées par des disques ou des ellipses en 2D.
- Les ombres du POC peuvent utiliser une direction et une longueur simplifiées.
- Les conflits sont des alertes géométriques : recouvrement de couronnes, proximité excessive ou dépassement des limites.

### Métriques minimales

|Métrique|Définition POC|
|---|---|
|Surface couverte|Union ou approximation des surfaces de couronnes projetées au sol|
|Hauteur estimée|Hauteur calculée par plante et synthèse du jardin|
|Recouvrements|Nombre de paires de couronnes en intersection|
|Ombre indicative|Surface ou zone ombragée estimée à partir d'une direction simplifiée|
|Alertes|Événements avec code, sévérité et plantes concernées|

Les scénarios écologiques inspirés du Game of Life ne sont pas requis pour le premier fil complet.

Ils pourront devenir une couche supplémentaire une fois la chaîne photo → plan → inventaire → simulation → scénario → 3D validée.

---

# 8. Pipeline 3D asynchrone

La 3D doit être un consommateur des données du jardin, pas le lieu où résident les données métier.

Le worker transforme une spécification immuable en artefacts consultables.

### Cycle d'un rendu

1. Le backend construit un RenderSpec à partir d'une simulation et d'un horizon sélectionnés.
2. Le RenderSpec est validé, versionné et enregistré.
3. Un job est placé dans une file ou une table de tâches.
4. Le worker charge les données figées et sélectionne les modèles du catalogue.
5. Le worker génère la scène et exporte un fichier GLB.
6. Le worker écrit un manifest avec le statut, les versions et les chemins des artefacts.
7. Le frontend interroge le statut puis charge le GLB dans le viewer.

### Statuts de job recommandés

|Statut|Signification|
|---|---|
|queued|Demande enregistrée, en attente|
|running|Traitement en cours|
|completed|Artefacts produits et manifest disponible|
|failed|Échec avec code et message diagnostique|

### Règles techniques

- Le worker ne modifie jamais les données sources du jardin.
- Un RenderSpec déjà soumis est immuable.
- Une nouvelle demande crée un nouvel identifiant.
- Le manifest est la référence pour connaître les artefacts réellement produits.
- Le viewer est en lecture seule dans le POC.
- Les modèles proxy sont suffisants.
- Le catalogue pourra évoluer vers plusieurs niveaux de détail (LOD).
- Les erreurs de génération doivent être visibles et permettre une relance.

---

# 9. Plan de travail avec les LLM

Les LLM doivent accélérer la réalisation sans devenir une source d'incohérence architecturale.

Ils travaillent sur des tâches bornées, avec des entrées, des sorties et des critères de validation explicites.

## Organisation des rôles

|Rôle|Mission|Livrable attendu|
|---|---|---|
|Agent coordinateur / architecte|Vision, contrats, décisions et ordre des tâches|Décisions d'architecture et arbitrages|
|Agent frontend|Écrans et interactions du parcours|Composants et parcours navigateur testables|
|Agent backend|API, modèles de données, validation, persistance|Endpoints, schémas, migrations et tests|
|Agent simulation|Formules déterministes et métriques|Moteur versionné, tests numériques|
|Agent 3D|RenderSpec, worker, GLB, manifest, viewer|Pipeline de rendu reproductible|
|Agent QA|Tests unitaires, intégration et bout en bout|Scénarios de test et rapports|
|Agent documentation|README, décisions et guide de lancement|Documentation exploitable|

### Règle de coordination

Un agent principal conserve la responsabilité des contrats.

Les agents spécialisés peuvent développer en parallèle seulement lorsque les interfaces dont ils dépendent sont stabilisées.

## Workflow de travail recommandé

1. Demander au coordinateur de découper le jalon en petites tâches indépendantes.
2. Faire écrire ou confirmer le contrat d'interface avant l'implémentation.
3. Confier une tâche précise à un agent spécialisé avec le contexte strictement nécessaire.
4. Exiger des tests et une démonstration de la fonctionnalité, pas seulement du code.
5. Intégrer immédiatement dans le workflow existant.
6. Faire exécuter les tests de non-régression avant de passer au jalon suivant.
7. Mettre à jour la documentation et les décisions d'architecture.

## Prompt socle — à réutiliser pour chaque tâche

```text
Tu travailles sur le projet « Simulateur évolutif de jardin ».

La stratégie obligatoire est Vertical Slice First :
chaque développement doit contribuer au workflow complet
photo → plan 2D → inventaire → simulation → scénario → rendu 3D.

Avant de coder :
1. Reformule le résultat utilisateur attendu.
2. Identifie les contrats et modules concernés.
3. Propose le plus petit changement qui fait progresser le workflow.
4. Liste les tests d'acceptation.

Pendant le développement :
- Respecte les contrats versionnés.
- Garde les données métier indépendantes de l'interface et de la 3D.
- N'ajoute pas de complexité non nécessaire au POC.

À la fin :
- Fournis les fichiers modifiés.
- Indique les tests exécutés et leurs résultats.
- Liste les limites connues.
- Propose la prochaine étape logique.

Ne prétends jamais qu'un test a réussi s'il n'a pas été exécuté.
```

## Prompt de revue d'intégration

```text
Agis comme responsable QA et intégration.

Examine le changement par rapport au workflow complet.

Vérifie :
- les contrats ;
- les unités ;
- les identifiants ;
- la persistance ;
- les erreurs ;
- la compatibilité avec les modules voisins.

Propose des tests qui démontrent que la fonctionnalité
marche réellement dans le parcours utilisateur.

Signale toute donnée dupliquée, dépendance circulaire
ou logique métier placée dans le viewer.

Ne valide pas sur la seule base de la compilation.
```

---

# 10. Critères de validation globaux

Le POC doit satisfaire tous les critères suivants :

- [ ] Un utilisateur peut créer un projet et importer une photo.
- [ ] Il peut définir une parcelle métrique et voir un plan 2D.
- [ ] Il peut placer au moins trois objets végétaux et les retrouver après rechargement.
- [ ] Il peut lancer une simulation déterministe aux horizons T+1, T+5 et T+10.
- [ ] Il peut créer un scénario candidat sans modifier la référence.
- [ ] Il peut comparer les résultats.
- [ ] Il peut déclencher un rendu asynchrone.
- [ ] Il peut suivre le statut du rendu et consulter un GLB.
- [ ] Le rendu est relié à son RenderSpec, sa simulation source et sa version de générateur.
- [ ] Le projet peut être fermé puis rouvert sans perdre les éléments du parcours.
- [ ] Un test automatisé couvre le workflow complet sur un jeu de données de démonstration.

### Définition de « terminé » pour le POC

Le POC est terminé lorsque le parcours complet est démontrable de façon répétable, que les données sont persistées, que les interfaces entre couches sont documentées et que les tests essentiels passent.

Une maquette cliquable, une vidéo ou une scène 3D isolée ne suffisent pas.

---

# 11. Ce qui est explicitement hors périmètre du POC

- Reconnaissance botanique automatique fiable de toutes les plantes à partir d'une photo.
- Reconstruction 3D exacte du jardin réel à partir d'une seule photo.
- Simulation biologique scientifiquement exacte ou prédiction garantie de croissance.
- Simulation météorologique, hydrologique ou pédologique avancée.
- Scénarios écologiques complexes ou système Game of Life complet.
- Rendu photoréaliste généré en temps réel par un LLM.
- Édition avancée de la scène directement dans le viewer 3D.
- Collaboration multi-utilisateur.
- Gestion avancée des droits.
- Application mobile native.

Ces sujets ne sont pas abandonnés. Ils sont différés jusqu'à ce que le workflow minimal soit validé et que leur valeur puisse être évaluée sur un produit fonctionnel.

---

# 12. Risques et garde-fous

|Risque|Garde-fou|
|---|---|
|Sur-conception de l'architecture|Limiter les abstractions aux contrats nécessaires au premier workflow|
|Modules développés en silos|Intégration continue et démonstration bout en bout à chaque jalon|
|Données spatiales incohérentes|Repère local métrique unique et tests de conversion|
|Résultats de simulation trompeurs|Nommer les hypothèses, exposer les paramètres et qualifier les résultats d'indicatifs|
|Rendu 3D trop ambitieux|Commencer avec des proxies et un GLB simple|
|LLM qui invente des tests ou des résultats|Exiger commandes exécutées, sorties observables et preuve de validation|
|Dérive du périmètre|Toute nouvelle fonctionnalité doit être évaluée selon son apport au workflow POC|

---

# 13. Plan des premières sessions de développement

Le nombre de sessions est indicatif. Il sert à garder une cadence courte et à rendre les progrès visibles.

|Session|Objectif concret|Résultat vérifiable|
|---|---|---|
|1|Initialiser dépôt, frontend, backend, tests et conventions|Application lancée localement et endpoint de santé|
|2|Créer projet et importer une photo|Photo persistée et réaffichée|
|3|Tracer parcelle, calibrer l'échelle et afficher le plan|Plan 2D sauvegardé en mètres|
|4|Ajouter trois plantes et leurs paramètres|Inventaire affiché et persisté|
|5|Implémenter simulation T+1/T+5/T+10|Résultats déterministes et tests|
|6|Créer scénario avec plante candidate|Comparaison référence/variante|
|7|Construire RenderSpec et job asynchrone|Job créé, statut consultable|
|8|Générer GLB proxy et manifest|Artefact 3D valide|
|9|Intégrer viewer et lien au projet|Scène navigable dans l'application|
|10|Automatiser le parcours complet et corriger les ruptures|Démonstration reproductible|

Si un jalon révèle une difficulté structurante, on la traite avant d'empiler de nouvelles fonctionnalités.

---

# 14. Après le POC : faire grossir les couches

Une fois le workflow complet validé, le développement peut s'approfondir sans perdre la cohérence générale.

|Couche|Évolutions possibles|
|---|---|
|Cartographie|Plusieurs photos, panoramiques, détection assistée des contours, masques, relief, orientation et incertitude|
|Inventaire|Aide à l'identification botanique, catalogue enrichi, dimensions estimées, courbes et confiance|
|Simulation|Croissance par espèce, compétition, ombres plus réalistes, saisons, contraintes et métriques avancées|
|Scénarios|Variantes multiples, objectifs écologiques, règles de voisinage et scénarios inspirés du Game of Life|
|3D|Catalogue d'assets plus riche, LOD, végétation procédurale, saisons, animations et comparaison temporelle|
|Produit|Historique, export, partage, collaboration et accompagnement utilisateur|

### Références techniques à explorer

- **glTF / GLB :** format d'échange de scènes 3D.
- **Three.js :** visualisation 3D dans le navigateur.
- **PlantGL :** représentation et modélisation de structures végétales.
- **Helios :** simulation fonctionnelle de plantes et de leur environnement.
- **PlantSimEngine.jl :** moteur de modèles de simulation végétale.
- **L-systems / ngPlant :** génération procédurale de formes végétales.

Ces références sont des pistes d'étude, pas des dépendances obligatoires du POC.

Il faut d'abord mesurer le besoin réel avant d'intégrer un moteur scientifique ou procédural complexe.

---

# 15. Décisions à considérer comme acquises

1. Le premier livrable est un workflow complet, pas une collection de modules isolés.
2. La stratégie officielle est **Vertical Slice First / Walking Skeleton**.
3. Le POC traverse photo, plan 2D, inventaire, simulation, scénario et 3D.
4. Les premières implémentations sont volontairement simples et remplaçables.
5. Les contrats versionnés et la traçabilité sont prioritaires dès le départ.
6. La 3D est générée de façon asynchrone à partir d'un RenderSpec immuable.
7. Le POC doit être reproductible, testable et démontrable sur un petit jardin réel.

---

# Conclusion

Le projet ne commence pas par la construction d'un moteur botanique complet ni par un outil de modélisation 3D ambitieux.

Il commence par une petite expérience qui fonctionne réellement :

**Une photo devient un plan.  
Le plan devient un jardin inventorié.  
Le jardin évolue dans une simulation simplifiée.  
Une variante est comparée.  
Un état est rendu en 3D.**

Ce premier fil complet réduit le risque d'intégration, donne rapidement une preuve de concept tangible et fournit une base saine pour enrichir chaque couche.

**C'est le fil rouge du développement et le critère qui doit guider les arbitrages.**