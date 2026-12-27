---
name: releve
description: Traite les relevés faits sur le terrain avec le téléphone (photos, mémos vocaux, notes) et propose les mises à jour du jardin. À utiliser quand l'utilisateur parle de ses relevés, de ses photos prises sur place, ou demande une amélioration depuis le téléphone.
---

# Relevés du terrain

Pour une session Claude Code classique. L'assistant intégré à l'application a ses propres consignes (`backend/app/assistant.py`).

L'utilisateur est souvent dehors, sur son téléphone, et dicte. Répondre court, en français. Une transcription peut déformer un nom de plante : interpréter, et faire confirmer en cas de doute.

## Traiter les relevés

1. `cd backend && uv run python -m tools.observations` liste les relevés à traiter, avec le chemin des photos.
2. Regarder les photos avec Read : l'image part chez Anthropic. La demande « traite mes relevés » vaut accord pour ces photos-là, pas pour les autres photos du terrain ni pour `data/relief`.
3. Proposer une liste de changements numérotée : plante, espèce du catalogue (`GET /api/species`), taille, confiance. Séparer ce qui est vu, ce qui est dit dans le mémo et ce qui est supposé.
4. **Attendre l'accord** avant d'écrire dans le jardin. Puis relire le projet et envoyer l'inventaire complet : `PUT http://127.0.0.1:8742/api/projects/{id}/inventory`. Ne jamais écrire directement dans la base.
5. Marquer les relevés traités : `uv run python -m tools.observations --done ID…`.

Pour un relevé trop imprécis, demander une photo précise : quel sujet, de quelle distance, sous quel angle.

## Position

Le GPS du téléphone est celui du photographe, à quelques mètres près. L'application ne le convertit pas encore en position sur le plan : demander un repère visible (« à 3 m au nord du bouleau »). Ne jamais afficher, commiter ni envoyer latitude et longitude ; l'API les renvoie, l'outil ci-dessus les masque.

## Améliorer l'application depuis le téléphone

1. Travailler dans un worktree et une branche et lancer `make check`.
2. Résumer le résultat. Commiter, fusionner et pousser seulement avec l'accord de l'utilisateur ; le dépôt est public.
3. Une fois le changement dans `main` : `scripts/telephone.sh` sauvegarde la base, recompile et redémarre l'application. L'appli du téléphone se met à jour à la réouverture.
