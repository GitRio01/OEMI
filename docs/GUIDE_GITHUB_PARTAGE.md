# Guide débutant — partager le projet et la base prête

## Résultat attendu

À la fin de ce guide :

1. le **code et la documentation** seront dans un dépôt GitHub privé;
2. un **fichier de sauvegarde PostgreSQL** sera partagé séparément;
3. chaque membre pourra restaurer cette sauvegarde dans sa propre base et consulter les données
   dans pgAdmin **sans exécuter les scripts Python/ETL**.

GitHub stocke les fichiers; il n'héberge pas automatiquement la base PostgreSQL. Chaque membre
doit donc installer PostgreSQL avec PostGIS pour ouvrir la copie locale de la base.

> **Important avant de commencer :** le dossier du projet actuellement utilisé est
> `D:\IDSI-M2\Orange-Challenge\OEMI_Membre1_Pipeline_PostgreSQL_v3_1\OEMI_Membre1_Pipeline`.
> Le dossier contient maintenant un dépôt Git local sans commit ni dépôt distant. La branche de
> travail à utiliser est `membre1`; les commandes ci-dessous partent de ce chemin.
> Si le projet a été déplacé, remplacez le chemin par son emplacement réel.

## Étape 1 — Vérifier les droits de partage

La sauvegarde contient les tables et les données de la base, notamment les géométries OSM
(licence ODbL 1.0, attribution © contributeurs OpenStreetMap), des observations extraites des PDF
et un catalogue de sources. Le fait qu'un dépôt GitHub soit privé ne remplace pas l'autorisation
des producteurs de données.

1. Vérifiez que le partage du contenu avec les membres de l'équipe est permis par les conditions
   des sources.
2. Si vous n'êtes pas sûr des droits sur un PDF ou un jeu de données, **ne partagez pas encore
   le dump**. Demandez l'avis de l'enseignant ou du responsable des données.
3. N'envoyez jamais `.env`, un mot de passe PostgreSQL, un jeton GitHub, ni les données Orange
   non autorisées.

## Étape 2 — Installer Git pour Windows

Git est le programme qui enregistre les versions du code et les envoie à GitHub. Il ne contient
pas la base PostgreSQL.

1. Téléchargez **Git for Windows** depuis le site officiel : <https://git-scm.com/download/win>.
2. Lancez l'installation. Les choix proposés par défaut conviennent.
3. Fermez puis rouvrez PowerShell.
4. Copiez cette commande et appuyez sur Entrée :

   ```powershell
   git --version
   ```

5. Si une version s'affiche (par exemple `git version 2.x`), continuez. Si PowerShell dit que
   `git` est introuvable, redémarrez l'ordinateur après l'installation, puis réessayez.

## Étape 3 — Créer le dépôt privé sur GitHub

1. Ouvrez <https://github.com> et connectez-vous à votre compte.
2. Cliquez sur **+** en haut à droite, puis **New repository**.
3. Dans **Repository name**, entrez par exemple `OEMI_Membre1_Pipeline`.
4. Choisissez **Private**. Ainsi, seules les personnes autorisées pourront voir le dépôt.
5. Laissez décochées les options **Add a README file**, **Add .gitignore** et **Choose a license** :
   le projet contient déjà ces fichiers, et nous allons relier ce dépôt vide à votre dossier local.
6. Cliquez sur **Create repository**.
7. Gardez cette page ouverte. GitHub affiche l'adresse du dépôt, de la forme :
   `https://github.com/VOTRE-COMPTE/OEMI_Membre1_Pipeline.git`.
   Vous en aurez besoin à l'étape 6.

N'ajoutez pas encore le fichier `.dump` à GitHub; la sauvegarde sera téléversée séparément à
l'étape 9.

## Étape 4 — Ouvrir PowerShell dans le dossier du projet

1. Ouvrez **Windows PowerShell** depuis le menu Démarrer.
2. Copiez la commande suivante, puis appuyez sur Entrée :

   ```powershell
   Set-Location "D:\IDSI-M2\Orange-Challenge\OEMI_Membre1_Pipeline_PostgreSQL_v3_1\OEMI_Membre1_Pipeline"
   ```

3. Vérifiez que vous êtes au bon endroit :

   ```powershell
   Get-Location
   ```

   Le résultat doit finir par `OEMI_Membre1_Pipeline`.
4. Vérifiez que le fichier de protection Git est là :

   ```powershell
   Get-Item .gitignore
   ```

   Il sert notamment à empêcher `.env`, les environnements Python et les fichiers de sauvegarde
   PostgreSQL d'être ajoutés accidentellement.

## Étape 5 — Créer et vérifier votre branche `membre1`

Le dossier de ce projet possède déjà un dépôt Git local initialisé sur une branche vide `main`.
Ne réinitialisez pas ce dépôt et ne supprimez pas le dossier caché `.git`.

Créez la branche de travail `membre1` :

```powershell
git switch -c membre1
```

Cette commande crée et sélectionne la branche `membre1`. Elle ne modifie pas les fichiers du
projet ni la base de données.

Vérifiez que le nom de branche affiché est bien `membre1` :

```powershell
git branch --show-current
```

Le résultat doit être `membre1`. Si Git indique que la branche existe déjà, sélectionnez-la sans
la recréer :

```powershell
git switch membre1
```

N'utilisez pas `git init` une deuxième fois.

```powershell
git status --short --ignored
```

Cette commande montre les fichiers suivis, non suivis et ignorés. Il est normal d'y voir de
nombreux fichiers non suivis à la première utilisation.

Vérifiez les fichiers confidentiels :

```powershell
git check-ignore -v .env
git check-ignore -v .\exemple.dump
```

Chaque commande doit afficher une règle de `.gitignore`. `exemple.dump` est ici un nom fictif
utilisé uniquement pour vérifier la règle; ne créez pas ce fichier.

Avant de continuer, vérifiez que le dépôt ne contient pas `.env` dans sa liste de fichiers à
ajouter. En cas de doute, arrêtez-vous et demandez de l'aide. **Ne faites pas `git add .`** :
cela pourrait sélectionner des fichiers non prévus.

## Étape 6 — Enregistrer votre travail et pousser la branche `membre1`

Nous ajoutons explicitement les dossiers de code, SQL et documentation. Nous ajoutons aussi les
rapports Markdown, mais pas les données brutes ni les exports CSV.

```powershell
git add .gitignore README.md DATA_CATALOG.md requirements.txt config docs sql src tests talend
git add data/processed/*.md
```

Regardez maintenant la liste exacte qui sera envoyée :

```powershell
git status --short
```

Vérifiez qu'elle contient le code et les documents voulus, et **qu'elle ne contient pas**
`.env`, `.dump`, `.backup`, des fichiers privés ou des données sources dont la licence n'a pas
été vérifiée. Si un fichier inattendu apparaît, ne faites pas le commit : indiquez son nom à la
personne qui vous aide.

Enregistrez ensuite cette première version :

```powershell
git commit -m "Ajoute le pipeline PostgreSQL/PostGIS du membre 1"
```

Si Git vous dit de renseigner votre nom et votre adresse e-mail, utilisez le nom et l'adresse
que vous souhaitez associer à vos contributions GitHub :

```powershell
git config --global user.name "Votre nom"
git config --global user.email "votre-adresse@example.com"
```

Puis relancez la commande `git commit` ci-dessus.

Reliez le dossier local au dépôt GitHub. Remplacez `VOTRE-COMPTE` et `OEMI_Membre1_Pipeline` par
l'adresse exacte affichée à l'étape 3 :

```powershell
git remote add origin https://github.com/VOTRE-COMPTE/OEMI_Membre1_Pipeline.git
```

Vérifiez l'adresse enregistrée :

```powershell
git remote -v
```

Elle doit afficher l'adresse de votre dépôt GitHub. Si Git affiche `remote origin already exists`,
ne répétez pas la commande `git remote add`; vérifiez l'adresse avec `git remote -v`. Si elle est
incorrecte, demandez de l'aide avant de la modifier.

Envoyez votre commit sur la branche distante `membre1` :

```powershell
git push -u origin membre1
```

Une fenêtre de navigateur peut s'ouvrir pour vous connecter à GitHub. Connectez-vous et autorisez
Git Credential Manager. **Ne collez jamais de jeton ou de mot de passe dans la commande.**

Pour vérifier que l'envoi est terminé :

```powershell
git status
```

Le résultat devrait indiquer que la branche `membre1` est à jour avec `origin/membre1` et qu'il
n'y a pas de modifications à valider. Sur GitHub, rechargez la page du dépôt, sélectionnez la
branche `membre1` dans la liste des branches : vous devez y voir `README.md`, `docs`, `sql`,
`src` et les autres fichiers ajoutés.

### Et après le premier push ?

Votre travail est maintenant sur `membre1`, séparé de `main`. Dans le dépôt GitHub, la personne
responsable du dépôt peut ouvrir **Pull requests → New pull request**, choisir `main` comme base
et `membre1` comme comparaison, puis demander une revue avant fusion.

Si GitHub indique qu'il n'existe pas encore de branche `main`, c'est normal pour un dépôt créé
vide dont le premier push est `membre1`. Demandez au responsable du dépôt de définir/créer la
branche commune `main` avant que les autres membres commencent leur travail. Ne créez pas une
branche `main` vous-même si l'équipe n'a pas convenu de son contenu initial.

Pour continuer à travailler ultérieurement sur votre branche :

```powershell
git switch membre1
git status
```

Après avoir modifié des fichiers et vérifié la sélection :

```powershell
git add chemin\du\fichier
git status --short
git commit -m "Décrit brièvement votre modification"
git push
```

Sur votre propre branche `membre1`, `git push` envoie les nouveaux commits vers `origin/membre1`.
N'effectuez pas de commit directement sur `main` sans accord de l'équipe.

## Étape 7 — Créer le dump de la base déjà remplie

Cette étape crée une copie transportable de la base actuelle. Elle n'exécute pas le pipeline et
ne change pas les données de `oemi`.

1. Vérifiez que PostgreSQL est démarré et que la base `oemi` s'ouvre dans pgAdmin.
2. Dans **PowerShell**, créez un dossier de livraison **en dehors** du dossier Git :

   ```powershell
   New-Item -ItemType Directory -Force -Path "D:\IDSI-M2\Orange-Challenge\livraison_membre2"
   ```

3. Lancez `pg_dump`. L'installation utilisée pour cette base est PostgreSQL 17. Si votre serveur
   est d'une autre version, remplacez `17` par son numéro de version :

   ```powershell
   $pgBin = "C:\Program Files\PostgreSQL\17\bin"
   & "$pgBin\pg_dump.exe" -h 127.0.0.1 -p 5432 -U postgres -W `
     -Fc -d oemi `
     -f "D:\IDSI-M2\Orange-Challenge\livraison_membre2\oemi-membre1-2026-11-07.dump"
   ```

4. PostgreSQL affiche `Password:`. Tapez le mot de passe de l'utilisateur PostgreSQL `postgres`,
   puis appuyez sur Entrée. Les caractères tapés ne s'affichent pas; c'est normal.
5. Vérifiez le résultat de la commande :

   ```powershell
   $LASTEXITCODE
   ```

   Le résultat doit être `0`. Vérifiez aussi que le fichier existe et n'a pas une taille nulle :

   ```powershell
   Get-Item "D:\IDSI-M2\Orange-Challenge\livraison_membre2\oemi-membre1-2026-11-07.dump"
   ```

   Si PowerShell dit que `pg_dump.exe` est introuvable, vérifiez le dossier de PostgreSQL dans
   l'Explorateur et ajustez la variable `$pgBin`.
6. Calculez l'empreinte qui permettra aux membres de vérifier leur téléchargement :

   ```powershell
   Get-FileHash "D:\IDSI-M2\Orange-Challenge\livraison_membre2\oemi-membre1-2026-11-07.dump" -Algorithm SHA256
   ```

   Copiez la longue valeur de la colonne `Hash` dans un document privé ou dans la description de
   la release GitHub. Cette empreinte n'est pas un mot de passe.

## Étape 8 — Vérifier que le dump peut être lu

Cette vérification liste le contenu de la sauvegarde sans la restaurer :

```powershell
& "$pgBin\pg_restore.exe" --list `
  "D:\IDSI-M2\Orange-Challenge\livraison_membre2\oemi-membre1-2026-11-07.dump" |
  Select-Object -First 20
```

Vous devriez voir des entrées `TABLE`, `TABLE DATA`, `VIEW` ou des objets PostGIS. Si vous voyez
une erreur, ne publiez pas le fichier; recommencez la sauvegarde et vérifiez le chemin.

**Vérifiez encore les licences et autorisations avant de transmettre le dump.** Il contient toute
la base, et pas seulement les rapports. Si le partage des données PDF ou d'une autre source n'est
pas autorisé, ne mettez pas le dump dans la release.

## Étape 9 — Ajouter le dump à une release GitHub

Une release est une page de livraison attachée à une version du dépôt. Le dump est une pièce
jointe de la release; il n'est pas ajouté à l'historique Git.

1. Sur GitHub, ouvrez votre dépôt, puis cliquez sur **Releases**. Si le lien n'apparaît pas,
   ouvrez l'onglet **Code**, puis **Releases** dans la barre latérale.
2. Cliquez sur **Create a new release**.
3. Dans **Choose a tag**, tapez `membre1-base-2026-11-07`, puis choisissez **Create new tag**.
4. Comme titre, saisissez `Base OEMI prête — 7 novembre 2026`.
5. Dans la description, indiquez la version PostgreSQL/PostGIS, le SHA-256 copié à l'étape 7,
   les comptes de lignes attendus (étape 10), et précisez que la mobilité est synthétique.
6. Dans la zone des fichiers joints (souvent libellée **Attach binaries by dropping them here**),
   glissez le fichier `.dump` depuis l'Explorateur, ou cliquez dans cette zone et sélectionnez-le.
7. Laissez la release en brouillon pendant que le fichier téléverse. Vérifiez que son nom apparaît
   complètement dans la page.
8. Cliquez sur **Publish release**.

Si GitHub refuse le fichier parce qu'il est trop volumineux, ne l'ajoutez pas avec `git add` et ne
le découpez pas. Demandez à l'établissement quel espace de stockage privé utiliser; partagez alors
un lien avec accès contrôlé et le SHA-256.

Pour donner accès au dépôt privé : dans GitHub, ouvrez **Settings → Collaborators** (ou **Collaborators
and teams**), invitez le nom de compte GitHub des équipiers et attendez qu'ils acceptent.
N'envoyez pas votre mot de passe GitHub.

## Étape 10 — Envoyer le mode d'emploi aux membres

Envoyez aux membres :

1. le lien du dépôt GitHub;
2. le lien de la release et le fichier `.dump`;
3. le SHA-256;
4. la version PostgreSQL/PostGIS à utiliser;
5. l'avertissement suivant : **les 2 016 lignes de mobilité portent le statut `SYNTHETIC` et ne
   représentent pas des flux réels Orange**.

Les rapports et le guide de description des tables sont disponibles dans le dépôt, notamment
[`DOCUMENTATION_TABLES.md`](./DOCUMENTATION_TABLES.md) et les rapports `data/processed/*_report.md`.

## Étape 11 — Instructions pour restaurer la base chez un membre

Ces instructions sont destinées à chaque membre. Il n'a pas besoin de Python ni des scripts ETL
pour lire cette base.

1. Installer PostgreSQL et le paquet PostGIS correspondant à la version indiquée dans la release.
2. Accepter l'invitation au dépôt privé GitHub, ouvrir la release et télécharger le fichier `.dump`.
3. Dans l'Explorateur, repérer le dossier où le navigateur a téléchargé le fichier. Dans les
   commandes ci-dessous, remplacer `C:\Users\NOM\Downloads` par ce dossier réel.
4. Ouvrir PowerShell. Remplacer `NOM` par le nom du dossier utilisateur Windows du membre, et
   `16` par sa version PostgreSQL si différente :

   ```powershell
   $pgBin = "C:\Program Files\PostgreSQL\16\bin"
   $dump = "C:\Users\NOM\Downloads\oemi-membre1-2026-11-07.dump"
   ```

5. Vérifier le fichier téléchargé et comparer son empreinte avec celle de la release :

   ```powershell
   Get-FileHash $dump -Algorithm SHA256
   ```

   Si les deux empreintes diffèrent, **ne restaurez pas** : téléchargez de nouveau le fichier ou
   demandez une nouvelle copie.
6. Créer une base neuve réservée à cette copie :

   ```powershell
   & "$pgBin\createdb.exe" -h 127.0.0.1 -p 5432 -U postgres -W oemi_equipe
   ```

   Saisir le mot de passe PostgreSQL de **son propre ordinateur** lorsque demandé. Ne choisissez
   pas une base existante contenant du travail à garder.
7. Restaurer le dump dans cette base vide :

   ```powershell
   & "$pgBin\pg_restore.exe" -h 127.0.0.1 -p 5432 -U postgres -W `
     --no-owner --no-acl -d oemi_equipe $dump
   ```

   Attendre la fin de la commande. Si elle affiche une erreur, garder le texte de l'erreur et
   demander de l'aide; ne pas relancer avec `--clean`.
8. Ouvrir pgAdmin. Dans l'arborescence à gauche, actualiser **Databases**, ouvrir `oemi_equipe`,
   puis clic droit sur **Schemas → public → Tables** et choisir **Refresh**.
9. Pour interroger la base, clic droit sur `oemi_equipe` → **Query Tool**. Exécuter ce contrôle :

   ```sql
   SELECT
     (SELECT count(*) FROM zones_geographiques) AS zones,
     (SELECT count(*) FROM population_territoriale) AS population_rows,
     (SELECT count(*) FROM lieux_osm) AS osm_rows,
     (SELECT count(*) FROM mobilite_agregee) AS mobility_rows,
     (SELECT count(*) FROM observations_complementaires) AS supplemental_observations,
     (SELECT count(*) FROM osm_geofabrik_features) AS geofabrik_features;
   ```

   Résultats attendus pour la livraison du 7 novembre 2026 : **14, 14, 7 074, 2 016, 1 860,
   76 813**. Vérifier aussi que la mobilité est synthétique :

   ```sql
   SELECT data_status, count(*)
   FROM mobilite_agregee
   GROUP BY data_status;
   ```

   Le résultat attendu est `SYNTHETIC | 2016`. Les vues à consulter sont :

   ```sql
   SELECT * FROM v_zone_overview ORDER BY zone_code;
   SELECT * FROM v_mobilite_journaliere ORDER BY jour, zone_code;
   SELECT * FROM v_osm_par_zone ORDER BY zone_code, category;
   ```

**C'est terminé :** le membre peut travailler dans pgAdmin sur la copie restaurée. Il ne doit pas
exécuter `python src\run_pipeline.py` ni les chargeurs de fusion pour utiliser les données déjà
présentes dans cette copie.

## Étape 12 — Problèmes fréquents

| Message ou situation | Que faire |
|---|---|
| `git` n'est pas reconnu | Installer Git for Windows, fermer et rouvrir PowerShell. |
| `remote origin already exists` | Le dossier est déjà relié à un dépôt; ne pas refaire `git remote add`. Demander de l'aide ou vérifier `git remote -v`. |
| GitHub demande de se connecter | Utiliser la fenêtre du navigateur/Git Credential Manager; ne pas coller un jeton dans la commande. |
| `.env` apparaît dans `git status` | Ne pas faire `git add` ni `git commit`; demander de l'aide pour le retirer de la sélection. |
| `pg_dump.exe` ou `pg_restore.exe` introuvable | Vérifier le numéro de version et le dossier `C:\Program Files\PostgreSQL\<version>\bin`. |
| `database "oemi_equipe" already exists` | Choisir un autre nom, par exemple `oemi_equipe2`; ne pas écraser une base. |
| `extension "postgis" is not available` | Installer PostGIS pour la version PostgreSQL du membre, puis créer une nouvelle base vide et restaurer à nouveau. |
| Le dump ne s'ouvre pas ou l'empreinte est différente | Ne pas restaurer; télécharger de nouveau le fichier et comparer les empreintes. |
| Le dump est refusé pour sa taille ou sa licence | Ne pas le pousser dans Git; demander un stockage institutionnel autorisé ou une version dont le partage a été validé. |
