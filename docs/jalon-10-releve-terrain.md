# Jalon 10 — Le relevé se fait sur place

Objectif : ouvrir l'application sur le téléphone, au bord des mares et sans Wi-Fi, relever ce qu'on voit par la photo et la voix, puis demander à Claude Code d'en tirer des mises à jour ou d'améliorer l'application.

## Ce qui vient de l'assistant Dreame

|Repris|Changé|
|---|---|
|Service `launchd` sur le Mac, Mac éveillé sur secteur|Port 8742 en local et machine Tailscale à part, « jardin » : avec le même nom et un autre port, Android ouvrait l'appli de l'aspirateur|
|Tailscale Serve, jamais Funnel|Identité Tailscale vérifiée par l'API, donc pas de jeton à recopier|
|Appli installable, QR code|L'interface s'ouvre aussi sans réseau|
|Whisper large-v3-turbo sur le Mac|Le mémo est gardé et transcrit après coup : aucune attente sur place|
|Panneau « Améliorations » : analyse, feu vert, implémentation à part, vérification, déploiement|Utilisable à distance, sous l'identité Tailscale du propriétaire ; traite aussi les relevés du jardin|

Remote Control, la fonction officielle de Claude Code, a d'abord été essayée. Elle obligeait à quitter l'application en plein relevé : l'utilisateur, seul à s'en servir, a préféré une intégration directe.

## Parcours

1. L'icône ouvre le relevé du dernier jardin.
2. Photo, mémo, note, puis « Enregistrer le relevé ». Tout est d'abord écrit dans le téléphone.
3. Dès que le réseau répond, le relevé part ; il n'est effacé du téléphone qu'une fois reçu.
4. « Parler à Claude » : « traite mes relevés ». Claude propose, l'utilisateur touche « Appliquer au jardin ».

## Choix

- **Un relevé ne modifie pas le jardin.** Une photo et une phrase ne suffisent pas à placer une plante sans relecture.
- **Vie privée.** Photos sans métadonnées, transcription locale, GPS dans la base locale : Claude ne reçoit que des mètres sur le plan, si le jardin est calé. Les photos partent chez Anthropic seulement quand on demande à Claude de les regarder.
- **Claude propose, l'utilisateur appuie.** Pendant la discussion, Claude n'a aucun outil d'écriture ; ses propositions passent par les contrats de l'application.
- **Une boussole à vérifier.** Sur les premières photos du terrain, le cap du téléphone était faux de 75 à 105°. La direction lue dans la photo ou à la boussole est donc une proposition : l'écran dit d'où elle vient, et l'utilisateur la corrige au doigt.

## Limites

- Le Mac doit être allumé, sur secteur, capot ouvert et connecté.
- Android et iOS n'envoient rien quand la page est fermée : la rouvrir pour vider la file.
- Un mémo en cours est perdu si le téléphone ferme la page avant l'arrêt de l'enregistrement.
- Une seule direction et une seule distance par relevé. Sa position apparaît sur un mini-plan dans le relevé, pas sur le plan du jardin.
- Android peut retirer la direction des métadonnées de la photo ; elle se règle alors à la main.

## Suite possible

Afficher tous les relevés sur le plan du jardin, avec leur cercle de précision. Le calage GPS du jardin, gardé depuis la page « Contours et repères », le permet désormais. Ensuite viendra l'assistant qui guide les prises de vue.
