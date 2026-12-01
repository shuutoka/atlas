> Document historique de l’Alpha 1. Pour la livraison actuelle, ouvrir **MANAGER-2-ALPHA-2.md**.

# Validation du Manager 2.0.0-alpha.1

Tests du 30 novembre 2026, exécutés dans des dossiers temporaires. Aucun accès à votre base personnelle sur votre PC.

## Conservation et transactions — réussi

`manager/check_release.py` vérifie les 699 noms et coordonnées contre le KML original, les octets du KML stocké, l’intégrité SQLite, les médias, les liens parent-enfant et l’export JSON initial identique octet pour octet au site livré. Les brouillons, notes privées et fiches supprimées sont exclus de l’export public.

`manager/check_manager2.py` vérifie la migration, 93 dossiers, 84 localités initiales, réouverture sans altération, dossiers imbriqués et cycles refusés, déplacements et fusions, localités créées/renommées/fusionnées/supprimées, changement en masse et aperçu, conflits de version, rollback intégral d’un lot/collage invalide, duplication parent/enfant, corbeille et restauration, vocabulaires, recherche, journal des imports, restauration des médias depuis une sauvegarde et confirmation de suppression définitive.

Les opérations réversibles sont comparées avant/après, puis annulées et rétablies : les tables métier doivent revenir exactement aux états attendus. L’annulation d’un import puis un nouvel import du même fichier est également contrôlée.

## Interface Chromium — réussi

Sur une copie temporaire de la collection : création de dossiers et sous-dossiers ; création rapide successive ; localité créée depuis une fiche et renommée ; glisser-déposer d’une fiche puis déplacement de son dossier ; lot avec aperçu ; modification d’une cellule au double-clic ; annuler/rétablir ; duplication ; suppression/restauration ; recherche globale de l’Etna ; export public ; centre de vérification ; préférence de thème après rechargement ; coordonnées DMS ; masquage des panneaux. Parcours sans erreur JavaScript. Inspection visuelle des thèmes clair et sombre en 1600 × 1000.

Le lancement de la fenêtre Tauri/Windows n’a pas été exécuté ici. L’exécutable et son lanceur sont ceux de la livraison précédente, avec les fichiers Python/UI mis à jour. Le presse-papiers système et les différences de rendu WebView2 restent à confirmer sous Windows. Les tests de performance ci-dessous mesurent SQLite, pas le temps de rendu sur votre matériel.

## Volumétrie — bases synthétiques séparées

Médiane de cinq exécutions par mesure ; 100 lignes par page. Les fiches synthétiques comportent une description d’environ 900 caractères. Le benchmark part de la seed sans modifier celle-ci. Les copies synthétiques sont détruites à la fin.

| Fiches | Première page | Dernière page | Recherche testée | Détail | Vérifications complètes |
|---:|---:|---:|---:|---:|---:|
| 699 | 1.06 ms | 1.03 ms | 1.79 ms | 0.06 ms | 16.73 ms |
| 1,000 | 1.06 ms | 1.14 ms | 1.8 ms | 0.04 ms | 20.66 ms |
| 10,000 | 2.01 ms | 1.86 ms | 4.63 ms | 0.04 ms | 263.76 ms |
| 50,000 | 1.96 ms | 3.68 ms | 16.15 ms | 0.05 ms | 1457.63 ms |

La réponse d’une page est d’environ 33 Ko pour les quatre tailles. À 50 000 fiches, la base synthétique avec index occupe environ 218 Mo. Le chargement des compteurs et métadonnées prend environ 30 ms. Ces mesures n’incluent pas un import KML de 50 000 points ni un export ou un lot portant sur toute la base ; de telles opérations peuvent prendre sensiblement plus de temps et faire croître l’historique.

Reproduire :

```text
python manager/check_release.py
python manager/check_manager2.py
python manager/benchmark_manager2.py
```

Sous Windows, remplacer `python` par `manager\python\python.exe`. Les scripts isolent leurs données dans un dossier temporaire.

## Site et livraison

`npm ci` puis `npm run build` : réussi. Les avertissements Vite concernant les scripts classiques `settings.js` et `supercluster.min.js` sont présents ; ces ressources sont copiées par la configuration existante. Aucune modification du code cartographique, des données seed, de `site/` ou du workflow Pages. Aucun nouveau déploiement GitHub effectué depuis cette session.

Cette Alpha conserve des limites explicites : pictogrammes personnalisés limités aux préréglages des symboles existants, sources récurrentes copiées dans les fiches, doublons détectés par égalité exacte, contrôle des images locales uniquement, pas de synchronisation multi-utilisateur réseau. Le guide MANAGER-2 détaille ces comportements.
