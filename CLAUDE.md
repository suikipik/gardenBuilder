# Garden Builder

Référence produit : `docs/specification.md`. Lire la section du jalon concerné avant de coder.

## Commandes

- `make install`, `make dev`
- `make check` : ruff, types, build frontend et données privées (`make -j2 check` en parallèle)
- `make telephone` : installe ou met à jour le service du téléphone (port 8742, machine Tailscale « jardin »), sur les vraies données

## Conventions

- Vertical Slice First : chaque changement fait progresser le parcours photo → plan 2D → inventaire → simulation → scénario → 3D. Choisir le plus petit changement utile et respecter le hors-périmètre (§11).
- Les contrats entre couches (§5) portent un `schema_version` et sont validés par Pydantic.
- Coordonnées en mètres, dans le repère local de la parcelle (`docs/contrats.md`). Suffixer les champs par leur unité (`height_m`). La conversion pixels/mètres se fait à la frontière de l'interface (seule exception : le recalibrage, voir `docs/contrats.md`).
- Les données métier ne dépendent ni de l'interface ni de Three.js ; le viewer est en lecture seule.
- La simulation est déterministe et enregistre la version du moteur et la révision des entrées.
- Un scénario ne modifie jamais sa référence ; un RenderSpec soumis est immuable.
- Un relevé du terrain ne modifie jamais le jardin de lui-même. Sa latitude et sa longitude ne sortent pas de la base locale ; Claude ne reçoit que des mètres sur le plan (skill `releve`).
- L'assistant intégré (`backend/app/assistant.py`) lit et propose ; seul un appui de l'utilisateur modifie le jardin ou le code. Ne pas élargir ses droits sans accord.
- Le dépôt GitHub est public : ni position, ni adresse, ni e-mail, ni photo du terrain, ni clé dans le code, les exemples ou les messages de commit. Un hook contrôle le diff avant chaque envoi ; ne jamais le contourner (`--no-verify`) sans accord.
- L'accès distant passe par `tailscale serve`, jamais `tailscale funnel`.
- POC : la vitesse passe avant la qualité pour l'instant. Pas de tests automatisés ni de CI, même si la spécification en demande ; `make check` et un essai rapide suffisent. Ne jamais déclarer vérifié ce qui n'a pas été essayé.
- Interface et documentation en français, code en anglais.
