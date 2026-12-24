# Garden Builder

Simulateur évolutif de jardin : une photo devient un plan, le plan un jardin inventorié, le jardin évolue dans une simulation simplifiée, une variante est comparée, puis un état est rendu en 3D.

> **État : socle technique uniquement.** L'application démarre et le frontend communique avec l'API. Aucune étape du parcours utilisateur n'est encore implémentée.

La [spécification du POC](docs/specification.md) fait référence. La stratégie est *Vertical Slice First* : relier d'abord toutes les étapes simplement, puis les enrichir.

## Pile technique

- **Frontend** : React, TypeScript, Vite
- **Backend** : Python, FastAPI, Pydantic
- **Tests** : pytest, Playwright
- **Prévu** : SQLite, Three.js, glTF/GLB

## Démarrage

Prérequis : [uv](https://docs.astral.sh/uv/), Node.js 22.12+ et `make`.

```sh
make install
make dev
```

- Application : <http://127.0.0.1:5173>
- Santé de l'API : <http://127.0.0.1:8000/api/health>
- Documentation de l'API : <http://127.0.0.1:8000/docs>

## Tests

```sh
make check                                          # lint, tests backend, types et build frontend
cd frontend && npx playwright install chromium      # une seule fois
make e2e                                            # tests navigateur
```

## Avancement

- [x] Socle : frontend, backend, tests, CI
- [ ] Jalon 1 : une photo devient un jardin
- [ ] Jalon 2 : un plan contient des plantes
- [ ] Jalon 3 : le jardin évolue
- [ ] Jalon 4 : un scénario compare deux futurs
- [ ] Jalon 5 : un état devient une scène 3D
- [ ] Jalon 6 : le parcours est reproductible

## Licence

[MIT](LICENSE)
