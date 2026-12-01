> Document historique de l’Alpha 1. Pour la livraison actuelle, ouvrir **MANAGER-2-ALPHA-2.md**.

# Manager 2 — guide et migration

Version 2.0.0-alpha.1 · 30 novembre 2026.

## Trois panneaux

À gauche : dossiers, recherche des dossiers, gestionnaires et corbeille. Au centre : table paginée de 100 fiches, recherche globale ou limitée au dossier, option Sous-dossiers, filtres, sélection et opérations groupées. À droite : fiche chargée à la demande, organisée en dix onglets.

Déplacer les séparateurs verticaux pour redimensionner. Les boutons Dossiers/Éditeur masquent les panneaux ; ◐ change le thème. Les largeurs, colonnes, thème, dossier et expansions sont conservés dans le profil du navigateur. Les préférences du navigateur et de la fenêtre native sont distinctes. Elles ne sont pas incluses dans les sauvegardes SQLite.

## Dossiers et localités

Les **dossiers** sont un classement libre sans profondeur fixe. Clic droit pour créer, renommer, déplacer, dupliquer, fusionner, copier/couper/coller, exporter ou supprimer. Glisser une fiche, une sélection ou un dossier vers un dossier cible. Glisser sur Tout le projet/Sans dossier place les fiches à la racine ou détache un dossier de son parent. Les cycles sont refusés. Les compteurs incluent les sous-dossiers ; les sous-édifices comptent comme des fiches.

Propriétés permet de définir les valeurs géographiques préremplies pour les nouvelles fiches créées directement dans ce dossier. Une duplication de dossier copie ses descendants et ses fiches actives en brouillon. Une fusion déplace le contenu vers la destination, sans fusion automatique des volcans ni des sous-dossiers homonymes.

Les **localités** sont des entités géographiques indépendantes avec un identifiant permanent : continent, pays, région, sous-région, territoire, île, archipel, massif ou autre zone. Le gestionnaire permet création, changement de nom, déplacement, fusion et suppression avec destination facultative. Renommer garde les associations. Supprimer retire les liens ou les réaffecte, jamais les volcans. La création est aussi accessible dans l’onglet Localisation.

Les quatre champs continent/pays/région/sous-région acceptent une relation chacun. Les autres localités peuvent être multiples. Les quatre noms sont projetés dans les anciens champs pour l’export public. Les localités supplémentaires et l’organisation en dossiers sont conservées dans le Manager et les sauvegardes ; elles ne créent pas de nouveaux champs sur le site V1.

## Sélection, tableau et lots

- Clic : ouvrir une fiche. Ctrl+clic : ajouter/retirer. Maj+clic : intervalle de la page courante. Cases à cocher : sélection indépendante de l’éditeur.
- Ctrl+A ou Tout sélectionner : tous les résultats du filtre, y compris les pages suivantes. La case d’en-tête ne sélectionne que la page courante.
- Colonnes : choisir les champs visibles. Cliquer un titre pour trier ; tirer son bord droit pour ajuster sa largeur. Liste propose une présentation nom/statut.
- Double-clic dans une cellule : modification directe ; Entrée enregistre, Échap annule. ID et date de modification sont en lecture seule.
- Ctrl+C : copie les objets pour un collage dans un dossier et les colonnes visibles au format tabulé pour un tableur. Ctrl+X coupe les objets ; Ctrl+V hors champ les colle dans le dossier courant.
- Pour coller un bloc de cellules provenant d’un tableur, ouvrir une cellule par double-clic puis coller. L’aperçu précède l’application transactionnelle. Le bloc doit tenir dans la page affichée et ne pas inclure de colonne en lecture seule.
- Modifier le lot : cocher uniquement les champs à changer. Les listes et localités supplémentaires offrent Ajouter/Retirer/Remplacer. Les listes textuelles sont séparées par `|`.
- Les opérations groupées et Rechercher/remplacer affichent le nombre de fiches concernées et les 100 premiers exemples. Si la base change entre aperçu et validation, un nouvel aperçu est nécessaire.

La recherche indexée couvre noms, alias, descriptions, tags, champs géographiques et identifiants. Une recherche `VOL-000403` cible un ID exact. Les autres termes sont des préfixes combinés ; les localités supplémentaires sont aussi recherchables par leur nom. Rechercher/remplacer respecte la casse, cible la sélection active ou tous les résultats filtrés et ne fusionne aucune fiche.

## Éditeur

Général, Localisation, Volcanologie, Chronologie, Description, Sous-édifices, Sources, Images, Administration, Historique. Les champs multiples utilisent `|`. Ctrl+S enregistre. Les modifications non enregistrées sont signalées ; fermer la page ou ouvrir une autre fiche demande confirmation.

Création rapide : Créer et continuer enchaîne les fiches, Créer et éditer ouvre la dernière. Une nouvelle fiche ou une copie reste en brouillon. Un ID permanent n’est jamais recalculé à partir du nom.

Coordonnées : `37.75371, 14.996917`, ou `37,75371 ; 14,996917`, ou `37°45′13″N 14°59′49″E`. Ordre latitude puis longitude. Les limites et les minutes/secondes sont vérifiées.

Le lien de parenté volcan/sous-édifice conserve la limite de deux niveaux du format public ; cette limite ne concerne pas l’arborescence des dossiers. La provenance Google Earth et les suggestions restent consultables dans Administration ; Reprendre permet de reporter une suggestion avant enregistrement.

Les gestionnaires morphologies, styles, contextes et tags créent, renomment, fusionnent et retirent les valeurs des fiches associées. Les sources récurrentes sont des **modèles copiés** à l’ajout dans une fiche : modifier le modèle ne réécrit pas les citations déjà saisies. Les pictogrammes personnalisés sont des **préréglages nommés des cinq symboles existants**, pour garder la compatibilité publique ; cette Alpha n’ajoute pas l’import de nouveaux dessins SVG/PNG de marqueurs. Les statuts et leur palette sont conservés.

Sources et images sont éditables à l’unité. Les images locales sont copiées dans `media/` sous un nom d’empreinte ; leur aperçu se charge uniquement sur demande. Les images distantes s’ouvrent dans le navigateur. Elles ne sont pas téléchargées automatiquement dans les sauvegardes.

## Vérification

Le centre de vérification ouvre les listes de fiches sans nom, description ou source, coordonnées manquantes/invalides/identiques, noms identiques à vérifier, absence de localités, activité inconnue, qualité incomplète, à vérifier, non classées, parents absents/supprimés et images locales manquantes. Les doublons sont des candidats **exacts**, sans détection floue ni fusion automatique. Les liens distants ne font pas l’objet d’un audit HTTP automatique.

## Sauvegardes, historique et corbeille

La base demeure dans `%USERPROFILE%\Biblio-Atlas\atlas.sqlite`. `BIBLIO_ATLAS_HOME` permet un autre emplacement. Ne pas ouvrir simultanément l’ancien Manager sur une base migrée.

- Avant migration : ZIP complet de la base V1 et des médias locaux.
- Avant la première modification de la journée : ZIP complet automatique. L’instantané SQLite quotidien historique est également conservé.
- Sauvegarder : ZIP complet manuel. Restaurer : choisir une archive et saisir RESTAURER ; une nouvelle sauvegarde précède le remplacement. Fermer les autres fenêtres du Manager avant une restauration.
- Annuler/Rétablir : historique transactionnel persistant, y compris dossiers, localités, relations, imports et provenance. Ctrl+Z / Ctrl+Maj+Z ou Ctrl+Y hors des champs. Dans un champ, Ctrl+Z garde le comportement d’édition du texte.
- Corbeille : supprimer un parent y place également ses sous-édifices. Supprimer un dossier y place son contenu. Restaurer peut rétablir les membres du même groupe de suppression pour maintenir les relations.
- Suppression définitive : confirmation SUPPRIMER ; vide la fiche et réserve son ID. Elle efface l’historique Annuler/Rétablir du projet. Supprimer les enfants avant leur parent. Les sauvegardes antérieures, fichiers médias et fichiers KML originaux sont conservés : ce n’est pas un effacement sécurisé de toutes les copies.

Les sauvegardes ne sont pas purgées automatiquement. Copier régulièrement leurs ZIP sur un autre support. La restauration rétablit les médias inclus sans effacer les autres fichiers déjà présents ; les médias inutilisés ne sont pas supprimés automatiquement.

## Imports et exports

KML, CSV UTF-8 et GeoJSON Point : aperçu sans modifier la base, destination, rapport. Les dossiers KML, y compris les vides et les dossiers homonymes, reçoivent des IDs distincts. Styles, icônes, couleurs, HTML et extensions restent dans la provenance et le fichier original exact. Un fichier déjà importé ou un ID Google Earth déjà connu est signalé ; les fiches existantes ne sont pas écrasées. Un CSV modifié peut créer des doublons à examiner.

Export sélection/dossier : CSV de travail ou JSON complet avec provenance et notes privées. La portée dossier est récursive. Pour le projet entier, choisir Tout le projet, retirer filtres et sélection, puis Export sélection ; pour une sauvegarde réellement restaurable comprenant toutes les données et les médias, utiliser Sauvegarder.

Exporter le site : même schéma `volcan-v1`, exclusion notes privées, provenance administrative, brouillons et corbeille. Un enfant dont le parent n’est pas public n’est pas exporté. Voir LIRE-MOI pour GitHub Desktop et Actions. Aucun `dist` à maintenir manuellement.

## Schéma et garde-fous

`PRAGMA user_version=2`. `workspace.sql` ajoute `folder`, `locality`, `location_link`, `vocabulary`, `history`, `changes`, `workspace_meta`, `element_fts`, `element.folder_id` et `element.deleted`. Les tables V1, les IDs VOL, les dates initiales, les charges JSON, les imports originaux et la provenance sont conservés. La base seed livrée demeure en V1 ; elle est migrée lors de sa copie initiale.

Les migrations et mutations utilisent une transaction. Les déclencheurs journalisent les états avant/après ; l’annulation et le rétablissement inversent ces états avec contrôle des clés étrangères. Les originaux binaires d’import sont encodés en hexadécimal dans le journal. Les médias sont identifiés par empreinte, non supprimés lors d’une annulation.

Le serveur reste lié à `127.0.0.1`, avec une clé de session pour les commandes et sérialisation des écritures. L’éditeur vérifie la date de version ; les aperçus de lots vérifient la révision globale. L’index FTS5 et les index SQL évitent de charger les descriptions avec les pages. Le tableau limite le DOM à 100 fiches ; le serveur plafonne une page à 200. Les exports et Ctrl+A peuvent traiter le résultat complet volontairement.

Le guide V1 et ses sources restent archivés. Pour revenir au logiciel V1, utiliser sa propre sauvegarde **avant migration**, restaurée dans un dossier séparé : ne pas simplement lancer l’ancien programme sur la base V2.
