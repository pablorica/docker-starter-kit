# Deploying

Three ways to deploy:

1. [With the script](#deploying-with-deploypy): `deploy.py` (recommended).
2. [By hand](#manual-deployment-the-same-steps-without-the-script): the same steps the script runs, one by one.
3. [Server connected to the repository](#server-connected-to-the-repository-git-pull): `git pull` on the server.

Use one method per server. See [Don't mix methods](#dont-mix-methods).

---

## Deploying with deploy.py

`deploy.py` builds everything locally and uploads **only what the server runs**: the theme
without its sources, the compiled assets (`public/build`), production PHP dependencies
(`vendor`, `--no-dev`) and the Docker files. No `.md` files, no `resources/css|js|fonts`,
no `node_modules`, `package*.json`, `vite.config.js` or `composer.lock`.

Python 3, standard library only. Run it from the project folder:

```bash
python3 deploy.py                     # asks: staging or production, SSH host, server folder
python3 deploy.py --env staging --dry-run
python3 deploy.py --env staging
python3 deploy.py --help              # all options
```

### What it does

1. **Local checks:** tools, `.env`, theme, git (stops if something isn't committed;
   production only deploys from `main`).
2. **Remote checks:** SSH, sudo, Docker, the server's `.env` (same theme), how the stack was
   started (it reuses the same compose files, so nothing gets recreated by mistake), WP-CLI.
3. **Deploy copy** in `.deploy/build`, built from the **committed** files:
   - `npm run build` in the local node container;
   - `composer install --no-dev` in the local composer container.
4. **Upload** to `~/deploy-cache/<project>-<env>` on the server. The site isn't touched yet.
5. **Preview** of the changes to the live folder, and a confirmation.
6. **Backup** of the deployed code in `~/deploy-backups` (the last 5 are kept).
7. **Sync** into the live folder with `sudo rsync`, limited to:
   `docker-compose*.yml`, `docker/`, `wp-config.php`, `uploads.ini` and the theme
   (plus any plugin tracked in git).
   - WordPress core, plugins, uploads, `.env`, logs and `.htpasswd` are **never** changed or deleted.
   - Files removed locally are deleted, but only inside those paths (`--no-delete` keeps them).
8. **Server steps:**
   - removes `public/hot`;
   - sets the theme to `www-data:www-data`, folders 755 and files 644;
   - runs `docker compose up -d` if a compose file changed, or restarts `wordpress` if
     `wp-config.php` / `uploads.ini` changed (single-file bind mounts);
   - makes `wp-content/cache` belong to the owner of `wp-content` (Apache's `www-data`, 33:33);
   - WP-CLI, run as that same user: `wp acorn optimize:clear`, `wp acorn optimize`, `wp rewrite flush`, `wp cache flush`.
9. **Health check** of `health_paths` (with basic auth if `site_user` is set). It warns if a
   page loads assets from the Vite dev server or still mentions the local URL.

### Content (optional)

Content lives in the database and in `wp-content/uploads`, not in git.

- `--push-uploads`: copies local media to the server. Additive: nothing on the server is deleted.
- `--push-db`: **replaces** the server's database with the local one.
  - Backs up the server's database first (`~/deploy-backups/*-db.sql.gz`).
  - Search-replaces the local `WORDPRESS_HOME` with the server's (https, http, JSON-escaped and
    protocol-relative forms).
  - Asks you to type the environment name. To production it never runs with `--yes`.
  - Users are replaced too: log in with your local accounts afterwards.
- `--skip-code`: only the content, no code deploy.

```bash
python3 deploy.py --env staging --push-uploads --push-db
```

### Rollback

```bash
python3 deploy.py --env staging --list-backups
python3 deploy.py --env staging --rollback                 # latest code backup
python3 deploy.py --env staging --rollback <file.tar.gz>
```

A rollback restores the deployed code exactly as it was. The database and media are not
touched. To restore a database backup on the server:

```bash
gunzip -c ~/deploy-backups/<file>-db.sql.gz | docker compose run --rm --no-deps -T wpcli db import -
```

### Settings: deploy.ini

The first run asks for the SSH host and the server folder and offers to save them in
`deploy.ini`. See `deploy.ini.example` for every option.

`deploy.ini` is git-ignored. If you store a password in it, it is set to mode 600.

Passwords are better kept in environment variables:

- `DEPLOY_SUDO_PASSWORD`: sudo on the server, if it asks for one;
- `DEPLOY_SITE_PASSWORD`: the site's basic auth, for the health check.

### Server requirements

- The project already set up in its folder (`/data/webs/<project>`), with its `.env`
  (`WORDPRESS_HOME` without a port, `WORDPRESS_THEMENAME`, no `dev` in `COMPOSE_PROFILES`),
  and the stack started with `docker-compose.yml` + `docker-compose.remote.yml`.
- `rsync` installed, and an SSH user that is root or can `sudo`.
- ACF Pro (and any other plugin) installed on the server: plugins aren't deployed unless
  they're tracked in git.

---

## Manual deployment (the same steps without the script)

These are the commands `deploy.py` runs, in the same order. Each block says where it runs:
**Local** (your Mac, in `~/Dockers/skelly-couch`) or **Server**.

Set these once in each terminal (local and server), and change `ENV` for production:

```bash
SERVER=DigitalOceanTMServer               # ssh alias
DIR=/data/webs/skelly-couch               # project folder on the server
THEME=wordpress/wp-content/themes/codigo
ENV=staging
```

### 1. Check git (Local)

```bash
git status                 # nothing to commit
git log origin/main..HEAD  # nothing unpushed
git branch --show-current  # main for production
```

### 2. Build the assets (Local)

```bash
docker compose --profile dev run --rm -T node sh -lc "[ -x node_modules/.bin/vite ] || npm ci; npm run build"
ls $THEME/public/build/manifest.json
```

### 3. Make the deploy copy (Local)

Only committed files, only what the server runs (`git archive` exports `HEAD`):

```bash
rm -rf .deploy/manual && mkdir -p .deploy/manual
git archive HEAD docker-compose.yml docker-compose.remote.yml docker wp-config.php uploads.ini $THEME \
  | tar -x -C .deploy/manual

# Remove sources, docs and dev files
cd .deploy/manual/$THEME
rm -rf node_modules resources/css resources/js resources/fonts resources/images public/hot \
       package.json package-lock.json vite.config.js README.md LICENSE.md
cd ~/Dockers/skelly-couch
find .deploy/manual -name '*.md' -delete

# Add the compiled assets
cp -R $THEME/public/build .deploy/manual/$THEME/public/

# Add vendor, production only (the local composer container), then drop composer.lock
docker compose --profile tools run --rm -T -v "$PWD/.deploy/manual/$THEME:/build" -w /build composer \
  install --no-dev --optimize-autoloader --prefer-dist --no-interaction
rm .deploy/manual/$THEME/composer.lock
```

### 4. Upload to the server's upload copy (Local)

The live site isn't touched yet:

```bash
rsync -rltz --checksum --delete --stats .deploy/manual/ $SERVER:deploy-cache/skelly-couch-$ENV/
```

### 5. Back up the current code (Server)

```bash
ssh $SERVER
# set the variables again (see above)
cd $DIR
mkdir -p ~/deploy-backups
sudo tar -czf - docker-compose.yml docker-compose.remote.yml docker wp-config.php uploads.ini $THEME \
  > ~/deploy-backups/skelly-couch-$ENV-$(date +%Y%m%d-%H%M%S).tar.gz
```

### 6. Preview, then copy into the live folder (Server)

The filters limit `rsync` to the deployed paths. Everything else (WordPress core, plugins,
uploads, `.env`, logs, `.htpasswd-pma`) is excluded, so it's never written or deleted:

```bash
FILTERS=(
  --exclude .env --exclude '.env.*' --exclude .htaccess --exclude .user.ini --exclude .well-known/ --exclude .DS_Store
  --include /wordpress/ --include /wordpress/wp-content/ --include /wordpress/wp-content/themes/
  --include /docker-compose.yml --include /docker-compose.remote.yml --include /wp-config.php --include /uploads.ini
  --include '/docker/***' --include "/$THEME/***"
  --exclude '*'
)

# Preview: >f = updated, *deleting = deleted
sudo rsync -rlt --checksum --itemize-changes --delete --dry-run "${FILTERS[@]}" ~/deploy-cache/skelly-couch-$ENV/ $DIR/

# Copy
sudo rsync -rlt --checksum --itemize-changes --delete --stats "${FILTERS[@]}" ~/deploy-cache/skelly-couch-$ENV/ $DIR/
```

### 7. Permissions, containers and caches (Server)

```bash
cd $DIR
DC="docker compose -f docker-compose.yml -f docker-compose.remote.yml"   # as the stack runs
WP="$DC run --rm --no-deps -T --user 33:33 wpcli"                         # WP-CLI as Apache's www-data
```

Use `sudo docker` if your user isn't in the `docker` group.

```bash
# Theme: Vite dev marker out, owner www-data, folders 755, files 644
sudo rm -f $THEME/public/hot
sudo chown -R www-data:www-data $THEME
sudo find $THEME -type d -exec chmod 755 {} +
sudo find $THEME -type f ! -name '.env*' -exec chmod 644 {} +

# Only if a compose file changed:
$DC up -d
# Only if wp-config.php or uploads.ini changed (single-file mounts keep the old file until a restart):
$DC restart wordpress

# Acorn's cache must belong to the user PHP runs as
sudo mkdir -p wordpress/wp-content/cache
sudo chown -R 33:33 wordpress/wp-content/cache

$WP acorn optimize:clear
$WP acorn optimize
$WP rewrite flush
$WP cache flush
```

`acorn optimize:clear` reports `events … FAIL` (Acorn has no `event:clear`). That line is
harmless.

The wpcli image is Alpine, where `www-data` is user 82. Without `--user 33:33` it can't write
the files Apache (user 33) created: that was the fatal error on the first deploy.

### 8. Check the site (Local)

```bash
curl -su tm-studio -o /dev/null -w '%{http_code}\n' https://beta.skelly-couch.tm-studio.co.uk/   # asks for the password
curl -su tm-studio https://beta.skelly-couch.tm-studio.co.uk/work/rhodes-house/ | grep -c '@vite/client'
```

The first command should print 200. The second should print 0: anything else means a page
is loading assets from the Vite dev server.

### Content by hand (optional)

**Media** (additive, nothing on the server is deleted):

```bash
# Local
rsync -rltz --stats --exclude .DS_Store wordpress/wp-content/uploads/ $SERVER:deploy-cache/skelly-couch-$ENV-uploads/

# Server
sudo rsync -rlt --itemize-changes --exclude .DS_Store ~/deploy-cache/skelly-couch-$ENV-uploads/ $DIR/wordpress/wp-content/uploads/
sudo chown -R www-data:www-data $DIR/wordpress/wp-content/uploads
```

**Database** (replaces the server's database, users included).

Local: export the database and upload the dump.

```bash
docker compose run --rm -T wpcli db export - --add-drop-table | gzip > .deploy/db-local.sql.gz
rsync -tz .deploy/db-local.sql.gz $SERVER:deploy-cache/skelly-couch-$ENV-db.sql.gz
```

Server: back up its database first, then import the dump and fix the URLs.

```bash
cd $DIR
$WP db export - --add-drop-table | gzip > ~/deploy-backups/skelly-couch-$ENV-$(date +%Y%m%d-%H%M%S)-db.sql.gz
gunzip -c ~/deploy-cache/skelly-couch-$ENV-db.sql.gz | $WP db import -

OLD=https://skelly-couch.localhost:8465
NEW=https://beta.skelly-couch.tm-studio.co.uk
$WP search-replace "$OLD" "$NEW" --all-tables-with-prefix --skip-columns=guid --report-changed-only
$WP search-replace "http://skelly-couch.localhost:8465" "$NEW" --all-tables-with-prefix --skip-columns=guid --report-changed-only
$WP search-replace "${OLD//\//\\/}" "${NEW//\//\\/}" --all-tables-with-prefix --skip-columns=guid --report-changed-only
$WP search-replace "//skelly-couch.localhost:8465" "//beta.skelly-couch.tm-studio.co.uk" --all-tables-with-prefix --skip-columns=guid --report-changed-only
$WP cache flush && $WP rewrite flush
```

### Rollback by hand (Server)

```bash
ls -1t ~/deploy-backups/*.tar.gz        # pick one
rm -rf ~/deploy-cache/rollback && mkdir -p ~/deploy-cache/rollback
tar -xzf ~/deploy-backups/<file>.tar.gz -C ~/deploy-cache/rollback
sudo rsync -rlt --checksum --delete "${FILTERS[@]}" ~/deploy-cache/rollback/ $DIR/
```

Then run step 7 again.

---

## Server connected to the repository (git pull)

The project folder on the server is a git clone, and updates arrive with `git pull`.

Two things to keep in mind:

- **A pull doesn't bring the build.** `public/build` and `vendor` are git-ignored. After every
  pull you still build the assets locally and upload them, install `vendor` on the server,
  and clear the caches.
- **Everything committed reaches the server:** sources, `.md` files, docs. Only `wordpress/` is
  served by the web server, so the project root (README, docs) isn't reachable from the web.
  The theme's sources (`resources/css`, `resources/js`) are reachable.

About the token in the commands below:

- Use a fine-grained GitHub token that can only **read** this repository.
- A command typed with a leading space isn't saved in bash's history (with the default
  `HISTCONTROL=ignorespace`/`ignoreboth`).

### Clone the repository (first time)

```bash
➜  ~ ssh DigitalOceanTMServer
sudo -i
[sudo] password for pablo: ******

cd /data/webs/
git clone 'https://<user>:<token>@github.com/TsevdosMcNeil/skelly-couch.git'

sudo git config --global --add safe.directory /data/webs/skelly-couch
```

- `git clone` with the token in the URL **stores the token** in `.git/config`. Remove it
  straight after cloning:
  ```bash
  cd /data/webs/skelly-couch
  git remote set-url origin https://github.com/TsevdosMcNeil/skelly-couch.git
  ```
- `safe.directory` is needed because the folder ends up owned by `www-data`, while git runs
  as root. After `sudo -i` you're already root, so the `sudo` in front of the commands is
  optional.
- Then the first-time setup (docs/DOCKER.md):
  1. Create `.env` from `.env.example` with the server's values: `WORDPRESS_HOME` without a
     port, no `dev` in `COMPOSE_PROFILES`.
  2. Start the stack: `docker compose -f docker-compose.yml -f docker-compose.remote.yml up -d`.
  3. Set up the Nginx/Apache site from `nginx.conf.staging` / `apache.conf.staging`.

### Update changes

```bash
➜  ~ ssh DigitalOceanTMServer
sudo -i
[sudo] password for pablo: ******

cd /data/webs/skelly-couch
sudo git pull 'https://<user>:<token>@github.com/TsevdosMcNeil/skelly-couch.git' main

sudo chown -R www-data:www-data /data/webs/skelly-couch
sudo find /data/webs/skelly-couch -type d -exec chmod 2775 {} \;
sudo find /data/webs/skelly-couch -type f ! -name '.env*' -exec chmod 664 {} \;
```

- `git pull <url> main` doesn't store the token anywhere.
- 2775 keeps new files in the `www-data` group; 664 makes files group-writable.
- `! -name '.env*'` leaves the `.env` files alone: 664 would make the database passwords
  readable by every user on the server. Keep them at `chmod 640`.

Then add what git doesn't carry:

```bash
# Local: build the assets and upload them
docker compose --profile dev run --rm -T node sh -lc "npm run build"
rsync -rltz --delete wordpress/wp-content/themes/codigo/public/build/ DigitalOceanTMServer:deploy-cache/skelly-couch-build/
```

```bash
# Server (as root, in /data/webs/skelly-couch)
THEME=wordpress/wp-content/themes/codigo
DC="docker compose -f docker-compose.yml -f docker-compose.remote.yml"
WP="$DC run --rm --no-deps -T --user 33:33 wpcli"

rsync -rlt --delete /home/pablo/deploy-cache/skelly-couch-build/ $THEME/public/build/
rm -f $THEME/public/hot

# vendor, production only, with the project's composer service
$DC --profile tools run --rm -T composer install --no-dev --optimize-autoloader --prefer-dist --no-interaction

chown -R www-data:www-data $THEME
mkdir -p wordpress/wp-content/cache && chown -R 33:33 wordpress/wp-content/cache
$WP acorn optimize:clear
$WP acorn optimize
$WP rewrite flush
$WP cache flush
```

If a compose file changed, run `$DC up -d`. If `wp-config.php` or `uploads.ini` changed, run
`$DC restart wordpress`. Then check the site as in step 8 above.

The first `composer` run builds its image from `docker/composer/Dockerfile` on the server.
That takes a minute.

---

## Don't mix methods

- `deploy.py` (and the manual steps) don't touch `.git` on the server.
- On a server that is a git clone, that leaves the working tree out of step with git, so
  `git status` shows changes and a later `git pull` can stop with conflicts.
- If a server has been deployed both ways, decide which one it uses from now on:
  - **back to git:** run `git status`, then `git checkout -- .` to drop the uploaded changes,
    then `git pull`;
  - **script only:** simply stop pulling.
