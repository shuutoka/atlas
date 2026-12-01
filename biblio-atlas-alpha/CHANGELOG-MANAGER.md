# Historique du Manager

## 2.0.0-alpha.2 — 30 novembre 2026

- Arbre de lieux typés et volcans, héritage des champs géographiques, exceptions et transfert du contenu lors de la suppression.
- Paramètres personnels persistants, thème système, sélection du clone Windows et chemins personnalisables.
- Enregistrement de la fiche puis synchronisation vérifiée des données publiques dans le clone, détection de conflits et relance indépendante.
- Barre d’état du projet et de Git, liste simple par défaut, outils avancés regroupés.
- Migration SQLite 2 → 3 avec sauvegarde préalable. Voir MANAGER-2-ALPHA-2.md pour les vérifications et limites.

## 2.0.0-alpha.1 — 30 novembre 2026

- Interface PC à trois panneaux redimensionnables, thèmes, préférences et onglets d’édition.
- Dossiers à identifiants permanents, reprise des 93 dossiers KML, classement libre, glisser-déposer, copie/déplacement/fusion, corbeille.
- Localités normalisées à identifiants permanents, relations multiples, renommage et fusion sans suppression des fiches.
- Tableau paginé, tri indexé, colonnes ajustables, sélection étendue, édition directe, collage tabulé avec aperçu.
- Édition en masse explicite, ajout/retrait/remplacement des listes et localités complémentaires ; recherche/remplacement.
- Gestionnaires de vocabulaires, sources récurrentes et préréglages de pictogrammes compatibles V1.
- Recherche SQLite FTS5, chargement des descriptions à l’ouverture de la fiche, centre de vérification.
- Annulation/rétablissement persistants, journal transactionnel des imports et de leur provenance, sauvegardes ZIP avec médias, restauration.
- Import avec aperçu et destination, exports de travail CSV/JSON et export public filtrant la corbeille.
- Migration automatique V1→V2 précédée d’une sauvegarde complète, IDs VOL et originaux Google Earth conservés.
- Site 1.1.0-alpha.3, moteurs cartographiques, seed V1 et workflow GitHub Pages inchangés.

## Versions précédentes

Les sources et guides du Manager 1.0 sont conservés dans `archives/Manager-1.0-sources.zip`. Une archive complète du dépôt avant refonte est également livrée séparément. Le programme Windows et Python embarqué sont réutilisés ; ils chargent le nouveau serveur et les nouveaux fichiers d’interface.
