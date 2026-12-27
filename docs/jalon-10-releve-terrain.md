# Jalon 10 — Le relevé se fait sur place

Objectif : ouvrir l'application sur le téléphone, au bord des mares et sans Wi-Fi, relever ce qu'on voit par la photo et la voix, puis demander à Claude Code d'en tirer des mises à jour ou d'améliorer l'application.

## Ce qui vient de l'assistant Dreame

|Repris|Changé|
|---|---|
|Service `launchd` sur le Mac, Mac éveillé sur secteur|Port 8742 en local et machine Tailscale à part, « jardin » : avec le même nom et un autre port, Android ouvrait l'appli de l'aspirateur|
|Tailscale Serve, jamais Funnel|Identité Tailscale vérifiée par l'API, donc pas de jeton à recopier|
|Appli installable, QR code|L'interface s'ouvre aussi sans réseau|
|Whisper large-v3-turbo sur le Mac|Le mémo est gardé et transcrit après coup : aucune attente sur place|
|Panneau « Améliorations » bloqué à distance|Remplacé par Remote Control, fonction officielle de Claude Code|

Recoder un panneau qui exécute du code à distance aurait doublé le travail et ajouté un risque. Remote Control apporte déjà la conversation, la dictée, les photos et les demandes d'autorisation dans l'appli Claude.

## Parcours

1. L'icône ouvre le relevé du dernier jardin.
2. Photo, mémo, note, puis « Enregistrer le relevé ». Tout est d'abord écrit dans le téléphone.
3. Dès que le réseau répond, le relevé part ; il n'est effacé du téléphone qu'une fois reçu.
4. Dans la session Claude « Garden Builder » : « traite mes relevés ». Claude propose, l'utilisateur valide, le jardin est mis à jour (skill `releve`).

## Choix

- **Un relevé ne modifie pas le jardin.** Une photo et une phrase ne suffisent pas à placer une plante sans relecture.
- **Vie privée.** Photos sans métadonnées, transcription locale, GPS dans la base locale. Les photos partent chez Anthropic seulement quand on demande à Claude de les regarder.
- **Pas de boussole.** Sur les premières photos du terrain, le cap du téléphone était faux de 75 à 105°.

## Limites

- Le Mac doit être allumé, sur secteur, capot ouvert et connecté.
- Android et iOS n'envoient rien quand la page est fermée : la rouvrir pour vider la file.
- Un mémo en cours est perdu si le téléphone ferme la page avant l'arrêt de l'enregistrement.
- La position du relevé n'apparaît pas sur le plan.

## Suite possible

Afficher les relevés sur le plan, avec leur cercle de précision. Il faut pour cela garder le calage GPS du jardin, que l'import du relief calcule puis oublie. Ensuite viendra l'assistant qui guide les prises de vue.
