# Biblio-Atlas — Manager 2.0.0-alpha.1

Cette livraison refond le **Manager**. Le site reste en **1.1.0-alpha.3**, avec Cesium recommandé et les moteurs alternatifs expérimentaux. Les données initiales et le workflow GitHub Pages sont conservés.

## Installer la mise à jour

1. Fermer les instances du Manager. Conserver l’ancien dossier du programme.
2. Extraire **tout le ZIP** dans un nouveau dossier. Ouvrir `biblio-atlas-alpha/Biblio-Atlas-Manager.exe`. Garder la DLL et le dossier `manager` à côté du programme.
3. Le Manager retrouve la base personnelle dans `%USERPROFILE%\Biblio-Atlas`. Il crée une sauvegarde ZIP complète **avant** la migration, puis ajoute dossiers, localités et historique. Ne pas remplacer votre base personnelle par la base `manager/seed` : celle-ci sert uniquement à une première installation.
4. Si la fenêtre native ne s’ouvre pas, utiliser **Ouvrir-Manager.cmd** : même interface et même base dans le navigateur. Sous Linux/macOS, Python 3.12+ avec SQLite FTS5 : `python3 manager/server.py`.

La fenêtre Windows existante est conservée : elle charge les nouveaux fichiers Python et l’interface placés à côté d’elle. Cette livraison a été testée sous Chromium/Linux ; le lancement natif Windows reste à vérifier sur votre PC.

Lire **MANAGER-2.md** pour les opérations quotidiennes, les sauvegardes, la migration et les limites de cette Alpha. **VALIDATION-MANAGER-2.md** contient les contrôles et les mesures. L’ancienne documentation et les anciennes sources du Manager sont conservées dans `archives/Manager-1.0-sources.zip`.

## Publier les données sur GitHub Pages

1. Dans le Manager, cliquer sur **Exporter le site**. Chaque export crée un nouveau dossier daté.
2. Remplacer **entièrement** `biblio-atlas-alpha/site/data/` par le dossier `data` indiqué. Ne pas simplement superposer les fichiers : une ancienne fiche supprimée pourrait rester accessible.
3. Vérifier avec **Apercu-site.cmd**, ou `npm run build` puis `npm run preview` depuis `biblio-atlas-alpha`.
4. GitHub Desktop : commit puis push sur **main** du dépôt `shuutoka/atlas`. Le workflow `.github/workflows/deploy-pages.yml` compile et publie `biblio-atlas-alpha/dist` automatiquement. Ne pas envoyer `dist` manuellement.
5. Pour une première activation seulement : dépôt GitHub → **Settings → Pages → Source : GitHub Actions**. Suivre ensuite l’exécution dans **Actions**. URL cible : `https://shuutoka.github.io/atlas/`.

La base personnelle, les sauvegardes et les exports de travail contenant des notes privées restent hors du dépôt public. Seul l’export public filtré doit alimenter `site/data`.

## Carte et contributions

**ALPHA-RENDUS.md** décrit les moteurs, la navigation, les sources et les profils de qualité. **ESSAIS-TERRAIN.md** conserve les mesures précédentes. Pour une vue oblique : rechercher Etna et choisir **Vue relief**.

Le formulaire de contribution nécessite votre endpoint dans `site/settings.js` et un compte de réception configuré. Sans endpoint, les envois restent désactivés. Cette mise à jour ne change ni les prestataires, ni la carte, ni ses contrôles.
