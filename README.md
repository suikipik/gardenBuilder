# Garden Builder

Simulateur évolutif de jardin : une photo devient un plan, le plan un jardin inventorié, le jardin évolue dans une simulation simplifiée, une variante est comparée, puis un état est rendu en 3D.

> **État : jalon 6 sur 6, le parcours du POC est complet.** On peut créer un jardin, importer une photo, tracer la parcelle et ses zones, fixer l'échelle et le nord, mesurer une distance, inventorier les plantes, puis estimer leur croissance, leurs ombres et leurs recouvrements à 1, 5 et 10 ans, et comparer ce futur à celui d'une variante avec une plante de plus, puis explorer un de ces états en 3D. Tout est retrouvé à la réouverture : une page de synthèse relie chaque résultat à sa source, signale ceux qui sont à refaire et permet de tout recalculer.

La [spécification du POC](docs/specification.md) fait référence ; les [contrats de données](docs/contrats.md) décrivent les échanges entre couches. La stratégie est *Vertical Slice First* : relier d'abord toutes les étapes simplement, puis les enrichir.

## Pile technique

- **Frontend** : React, TypeScript, Vite, Three.js
- **Backend** : Python, FastAPI, Pydantic
- **Stockage** : SQLite et fichiers locaux, dans `data/` (ou `GARDEN_DATA_DIR`)
- **3D** : scènes glTF/GLB générées par le backend

## Démarrage

Prérequis : [uv](https://docs.astral.sh/uv/), Node.js 22.12+ et `make`.

```sh
make install
make dev
```

- Application : <http://127.0.0.1:5173>
- Santé de l'API : <http://127.0.0.1:8000/api/health>
- Documentation de l'API : <http://127.0.0.1:8000/docs>

## Sur le téléphone

L'application s'installe sur le téléphone et fonctionne partout en 4G ou 5G, par un réseau privé [Tailscale](https://tailscale.com). Rien n'est publié sur Internet.

```sh
make telephone          # installe ou met à jour l'application ; affiche un QR code à scanner
```

- Prérequis : macOS, Tailscale de Homebrew (`brew install tailscale`) et l'appli Tailscale du téléphone, sur le même compte. Au premier lancement, un lien ajoute la machine « jardin » à votre réseau privé. Le Mac reste allumé, sur secteur, capot ouvert.
- **Relevé sur place** : photos, mémo vocal transcrit sur le Mac, note et position. « Galerie » joint des photos déjà prises ; le relevé part alors sans position, sauf si vous cochez « Joindre ma position actuelle ». Sans réseau, les relevés restent dans le téléphone et partent quand la page est ouverte et que le réseau revient. Chaque relevé reçu dit si sa plante est sur le plan et à jour ; « Position et direction » règle la boussole et la distance, et montre la place estimée de la plante.
- **Contours et repères** : faites le tour d'une mare, d'un massif, d'un bosquet ou d'une zone de végétation (ronces, joncs, fougères, genêts, ajoncs) en prenant des points GPS, longez une rive d'un ruisseau en indiquant le sens de l'eau, la rive et la largeur, ou repérez un arbre, puis ajoutez-le au plan. Il faut d'abord caler le jardin une fois, avec au moins deux repères éloignés. La précision est celle du téléphone, souvent quelques mètres. À distance, « Placer sur la carte » ouvre la photo sur tout l'écran, de préférence en paysage : les points se placent au doigt, sans GPS ni calage, et un ruisseau se trace en son milieu, de l'amont vers l'aval.
- **Identifier une plante** : sous une photo reçue, « Identifier » l'envoie à [Pl@ntNet](https://my.plantnet.org), sans position ni note, et affiche les 3 meilleures espèces. Il faut une clé Pl@ntNet, à coller dans la page Relevé ; vérifiez le tarif et le quota sur votre compte. Un score sous 20 % est signalé comme peu fiable. « Corriger l'espèce » enregistre votre choix, sans utiliser le quota ni changer l'inventaire.
- **Claude dans l'application** : demandez-lui, au clavier ou à la voix, de traiter vos relevés ou d'améliorer l'application. Il propose ; un bouton applique au jardin, ou implémente, vérifie (`make check`) puis déploie. Il utilise Claude Code et l'abonnement connecté sur le Mac.
- Le premier mémo peut télécharger le modèle Whisper, environ 1,6 Go.
- Pour tout retirer : `scripts/telephone.sh --off`.

## Vérification

```sh
make check   # lint, types et build frontend
```

## Avancement

- [x] Socle : frontend, backend
- [x] Jalon 1 : une photo devient un jardin
- [x] Jalon 2 : un plan contient des plantes
- [x] Jalon 3 : le jardin évolue
- [x] Jalon 4 : un scénario compare deux futurs
- [x] Jalon 5 : un état devient une scène 3D
- [x] Jalon 6 : le parcours est reproductible
- [x] Jalon 7 : les espèces identifiées deviennent réalistes ([analyse](docs/jalon-7-arbre-realiste.md))
- [x] Jalon 8 : le terrain prend du relief ([analyse](docs/jalon-8-relief.md))
- [x] Jalon 9 : le jardin pousse sous nos yeux, sur 10 ans ([analyse](docs/jalon-9-croissance-animee.md))
- [x] Jalon 10 : le relevé se fait sur place, avec le téléphone ([analyse](docs/jalon-10-releve-terrain.md))

## Licence

[MIT](LICENSE)
