# Textures des modèles 3D

| Fichier | Source | Licence |
|---|---|---|
| `birch_bark_*.jpg` | [TextureCan, Wood 0027](https://www.texturecan.com/details/221/), version 1K reprise d'[EZ-Tree](https://github.com/dgreenheck/ez-tree) ; couleur éclaircie | CC0 1.0 |
| `willow_bark_*.jpg` | [Poly Haven, Bark Willow 02](https://polyhaven.com/a/bark_willow_02), version 1K reprise d'EZ-Tree | CC0 1.0 |
| `*.png` | Dessinés par `backend/tools/draw_foliage.py` | MIT, comme le projet |

Les autres feuillages, les fleurs, les chatons, les fruits et les tapis au sol n'ont pas de fichier : `backend/app/foliage.py` les dessine au moment du rendu. `broom_stems.png` et `bramble_leaves.png`, où des fleurs étaient peintes, ne servent plus et peuvent être supprimés. Les écorces ci-dessus servent à plusieurs espèces, chacune avec sa teinte.

Modifier une image impose d'incrémenter `ASSET_CATALOG_VERSION`.
