# Biblio-Atlas Manager 2.0.0-alpha.2

## Première ouverture

Fermez l'ancien Manager. Extrayez la livraison dans un nouveau dossier de programme, puis ouvrez `biblio-atlas-alpha/Biblio-Atlas-Manager.exe`. Gardez votre clone GitHub local à son emplacement habituel. Le Manager retrouve votre collection personnelle et crée une archive de la base et des images avant la migration. Sur Windows, `Ouvrir-Manager.cmd` ouvre aussi l’interface dans le navigateur.

## Connecter votre clone une seule fois

1. Ouvrez **Paramètres**. À la ligne **Dépôt GitHub local**, cliquez sur **Parcourir…** et sélectionnez la racine du clone `atlas`. Vous pouvez aussi coller son chemin et cliquer sur **Détecter les chemins**.
2. Contrôlez **Projet web** et **Données publiques**. Pour la structure livrée, ces champs désignent `biblio-atlas-alpha` et `biblio-atlas-alpha/site/data` sous la racine choisie. La détection cherche le catalogue des projets, l'index volcanique, le projet de compilation et la référence au catalogue dans le JavaScript chargé par la page de carte. Une détection ambiguë laisse les champs modifiables.
3. Cliquez sur **Vérifier la configuration**. Activez **Mettre le site à jour avec Enregistrer**, choisissez votre thème puis **Enregistrer les paramètres**.
4. Modifiez une fiche publiée et cliquez sur **Enregistrer** ou appuyez sur **Ctrl+S**. Le Manager enregistre d'abord la fiche en base. Il prépare et valide ensuite l'export public, les liens parent-enfant et les images, puis actualise les données du clone.
5. Ouvrez **GitHub Desktop → Changes** pour relire les fichiers modifiés, puis faites le commit et le push sur `main`. GitHub Actions assure la compilation et le déploiement.

Le bouton Enregistrer fonctionne aussi après un déplacement, une modification en lot, une suppression ou une restauration déjà enregistrés en base. Le statut indique alors que le site est à synchroniser. Quand la synchronisation à l’enregistrement est désactivée, le bouton d’état en bas à droite permet de la lancer à la demande.

Une fiche en brouillon reste privée jusqu’à sa publication. Un enfant dont le parent est privé reste également hors du site. Les médias locaux référencés par les fiches publiques sont copiés avec les données. Le fichier public supplémentaire `volcans/geography.json` associe les IDs publics aux niveaux géographiques typés. Les champs habituels pays/région restent disponibles pour les filtres existants. La prise en compte de nouveaux types de regroupement visuel appartient à une future évolution de la carte.

## Organiser les lieux

Dans **Lieux**, cliquez sur **＋** pour créer un lieu à la racine ou dans le dossier sélectionné. Choisissez son type dans la liste. Un dossier libre convient aux regroupements personnels. Tous les niveaux sont facultatifs. Développez une branche pour y voir ses dossiers et ses volcans. La liste centrale et la recherche donnent accès aux grandes collections. **Tableau** affiche les colonnes personnalisables et les commandes de lot.

Pour reproduire l'exemple de la Chaîne des Puys, créez **Europe** (continent), puis **Europe occidentale** (grande région), **France** (pays), **Massif central** (massif) et **Chaîne des Puys** (complexe volcanique ou dossier libre selon votre classement). Clic droit sur le dernier lieu → **Nouveau volcan**. Dans la création rapide, **Créer et continuer** conserve la destination.

Le clic droit sur un lieu donne accès à ses propriétés et aux déplacements, duplications, fusions et suppressions. Avec le focus sur un lieu, **F2** ouvre ses propriétés, **Inser** crée un sous-dossier, **Suppr** ouvre les options de suppression. **Ctrl+C / X / V** copient, coupent ou collent une branche. Le glisser-déposer accepte aussi un volcan ou une sélection du tableau.

**Supprimer…** propose le transfert du contenu vers le parent, le transfert vers un autre lieu ou la mise en corbeille du groupe. **Annuler** ferme la boîte de dialogue. Le transfert déplace les enfants directs en conservant leurs descendants. La mise en corbeille d’un volcan parent entraîne ses sous-édifices. **Corbeille** donne accès à la restauration. Utilisez **Annuler** immédiatement après un transfert ou une fusion pour rétablir ensemble l’ancienne branche, les associations et son contenu.

Les valeurs continent, pays, région et sous-région suivent les lieux typés des ancêtres. Les autres types portent leur propre identité dans le chemin géographique. Pour conserver une exception, ouvrez **Général → Coordonnées et géographie → Exceptions géographiques et autres localités**, décochez l'héritage du champ et choisissez la valeur explicite. Une divergence avec le dossier est signalée dans la fiche. Les classifications, sources, outils de contrôle, imports et exports de travail sont accessibles depuis **Outils**.

## Chemins, préférences et sauvegardes

Le profil personnel se trouve par défaut dans `%USERPROFILE%\Biblio-Atlas`. Il conserve les préférences, les chemins et les empreintes des fichiers publics synchronisés. Le thème système suit Windows. Les panneaux, les dossiers développés, le dernier lieu et le mode de liste sont repris au lancement suivant. Le lanceur Windows mémorise la dernière taille de fenêtre normale. Dans un navigateur classique, la taille de sa fenêtre dépend du navigateur.

Sous **Paramètres → Base et dossiers de travail**, choisissez une base SQLite Biblio-Atlas existante ou changez la destination des exports manuels et des sauvegardes. Une autre base prend effet au prochain lancement. Conservez son dossier `media` à côté d'elle. Les chemins vides d'export et de sauvegarde désignent `exports` et `sauvegardes` dans le dossier de la base.

La sauvegarde automatique s’effectue avant la première écriture qui suit l’intervalle choisi. La rétention s’applique séparément aux archives automatiques et aux archives avant opération importante. Les archives manuelles, de migration et de restauration restent conservées. Sous **Sauvegardes automatiques**, le bouton Restaurer ouvre la liste des archives.

## Conflit ou erreur de synchronisation

Si le Manager affiche une erreur après l’enregistrement local, ouvrez le bouton d’état en bas à droite. Il donne le chemin ou le motif du blocage et permet de **Relancer la synchronisation**. Par exemple, rétablissez une image locale manquante ou corrigez la référence de la fiche. Pour un conflit, inspectez d'abord la modification externe dans GitHub Desktop. Si elle doit être conservée, reportez-la dans le Manager ou conservez-en une copie avant de réconcilier le fichier. Le Manager reconnaît la version publique livrée puis les versions qu’il a lui-même générées. Un fichier inconnu dans l'ensemble des fiches gérées bloque l'opération.

La génération utilise un dossier temporaire. Après validation, seuls les changements de contenu sont apportés à la copie préparée des données publiques. Le Manager bascule ensuite sur ce dossier avec retour à la version précédente en cas d'échec du remplacement. Les fichiers identiques conservent leurs dates. Le chemin compilé `dist` est refusé. Git est facultatif. Lorsqu’il est disponible, la barre d’état donne la branche et un point pour les changements non commités. Le Manager effectue les opérations Git de consultation uniquement.

## Migration et retour à une ancienne version

La version SQLite passe de 2 à 3. La migration ajoute les associations entre dossiers et localités (`folder_geo`), la liste des champs hérités par fiche (`inheritance`) et une limite d'annulation entre versions. Les identifiants VOL et les lignes historiques sont conservés. Une localité personnelle de l’Alpha 1 sans dossier correspondant reçoit une entrée dans l'arbre. Les classements importés ambigus peuvent être précisés dans les propriétés. La migration conserve les valeurs géographiques existantes. Elle marque comme héritables les concordances établies avec le KML d'origine sur une fiche intacte ainsi que les champs libres sans valeur contradictoire.

Les anciennes opérations restent consultables. Annuler et Rétablir portent sur les opérations effectuées avec le nouveau schéma. Pour reprendre l’ancienne version, fermez le Manager, conservez la base courante et restaurez la copie antérieure à la migration dans un profil séparé.

## Contrôles de cette livraison

Les contrôles ont utilisé la collection réelle livrée de 699 fiches, une base Alpha 1 éditée et un dépôt Git local temporaire dont le projet web avait été renommé. Les tests comparent les données d'origine, effectuent des déplacements avec et sans exception, testent les trois modes de suppression, les conflits externes, la publication d’images, l'échec puis la relance de l'export, et vérifient que le commit Git courant conserve la même empreinte. Vite a compilé le site avec la fiche modifiée.

Dans Chromium sous Linux, le parcours a utilisé les boutons, Ctrl+S, F2 et le glisser-déposer, puis un second lancement du serveur sur un autre port. Le thème sombre, le dernier dossier et le chemin du clone ont été retrouvés. Le dialogue de sélection Windows, le redimensionnement de la fenêtre native et l’affichage dans GitHub Desktop demandent un essai sur PC Windows. L’état des fichiers du clone a été contrôlé avec Git.

Pour reproduire les contrôles du modèle et du clone, lancer `python manager/check_release.py`, `python manager/check_manager2.py` et `python manager/check_alpha2.py` dans le dossier du projet. Le dernier test utilise Git et inclut le build lorsque les dépendances npm sont installées. Chaque test travaille dans un dossier temporaire.

Le catalogue public reste organisé par projet et par schéma. Le modèle des lieux est indépendant des coordonnées d’un volcan. Une future collection pourra définir sa propre géométrie et son propre exporteur sans modifier les commandes d’organisation actuelles.
