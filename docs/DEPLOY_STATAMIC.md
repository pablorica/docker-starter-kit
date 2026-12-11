# Deploying a Statamic project (deploy.py)

`deploy.py` uploads a project from `~/Dockers/<project>` to a staging or production server that runs the same Docker setup (see "Staging server" in `AUTOMATED-STATAMIC-DOCKER-SETUP.md`).

## Install

Copy `deploy.py` (and optionally `deploy.ini.example`) to the project folder, next to `docker-compose.yml`, and commit it.

## Usage

```bash
cd ~/Dockers/tm-studio
python3 deploy.py                        # asks: staging or production, SSH host, server folder
python3 deploy.py --env staging          # skips the first question
python3 deploy.py --dry-run              # checks + list of changes, the live site isn't touched
python3 deploy.py --env production -y    # no questions (uses deploy.ini)
python3 deploy.py --list-backups
python3 deploy.py --rollback             # restores the latest backup
python3 deploy.py --help
```

Useful options: `--glide` (clear the Glide cache), `--warm` (warm the static cache), `--keep-static` (don't clear it), `--search` (rebuild search indexes), `--delete` (remove server files that no longer exist locally), `--restart` (always restart the container), `--skip-build`.

Your answers (host and folder) are saved per environment in `deploy.ini`. It is never uploaded, and the git check ignores it.

## The sudo password

When sudo on the server asks for a password, `deploy.py` takes it from the first of these that's set:

1. The `DEPLOY_SUDO_PASSWORD` environment variable.
2. `sudo_password` in the environment's section of `deploy.ini`.
3. A prompt. The password isn't shown as you type. After a wrong password, it asks again, up to 3 times.

After a successful prompt, it offers to save the password in `deploy.ini`. The default answer is **no**. If you say yes:

- It's stored **in plain text** on your computer. The file is set to mode `600`.
- `deploy.ini` is added to `.git/info/exclude`. That's a local ignore rule that never changes `.gitignore`, so the repo stays clean.
- If `deploy.ini` is already committed to git, the script refuses to save the password there.

With `-y` (no questions), a missing or wrong password stops the deploy.

The password never shows up in a command line or a file on the server. It travels inside the script that SSH sends over its encrypted connection. sudo reads it through a small askpass helper, which holds no secret and is deleted when the script ends. To check a password, the script tries it once with `sudo -S`, so a typo counts as one failed attempt, not three. That matters on servers that lock accounts after a few failures.

If you'd rather not handle a password at all, passwordless sudo or deploying as root also work.

## What it does

1. **Local checks.** Stops if anything isn't committed, in the project repository or in `statamic/` for app-only repositories. Warns about commits that aren't pushed.
2. **Asks** for the environment, SSH host and server folder.
3. **Remote checks.** SSH, sudo (asks for the password if needed), Docker, `docker-compose.yml`, both `.env` files, and `COMPOSE_FILE` in the server's `.env`.
4. **Builds the assets** in the local node container with `npm run build`. It starts the container if needed.
5. **Uploads to an upload copy** on the server (`~/deploy-cache/<project>-<env>`), as your SSH user. The site isn't touched yet. The copy stays between deploys, so later uploads only send what changed.
6. **Previews** the changes to the live folder (`sudo rsync --dry-run` on the server) and asks for confirmation.
7. **Backs up** the current code to `~/deploy-backups` on the server, keeping the last 5.
8. **Copies** the upload copy into the live folder with `sudo rsync`. The transfer from your computer can't use a sudo password, which is why there are two steps.
9. **Owner and permissions:** `www-data:www-data`, folders `755`, files `644`. Only files that differ are changed, so this stays quick. `.env` files keep their own owner and mode.
10. **Docker, Composer and caches.** `docker compose up -d --build` runs on every deploy. It's cached, so it only takes a few seconds when nothing changed, and an image left stale by an earlier failed deploy still gets rebuilt. Then `vendor` and the Composer cache are given to `www-data`, because fresh Docker volumes start owned by root. Then, as `www-data` inside the `statamic` container: `composer install --no-dev`, `config:clear`, `cache:clear`, `view:clear`, `route:clear`, `optimize`, `stache:warm` and `static:clear`.
11. **Restarts `statamic`** if the server's `.env` has `OPCACHE_VALIDATE_TIMESTAMPS=0`, so OPcache drops the old code.
12. **Health check** on `STATAMIC_URL` from the server's `.env`, or on `site_url` in `deploy.ini`. See [Password-protected sites](#password-protected-sites).

## Password-protected sites

If staging is behind HTTP basic auth (Nginx `auth_basic` or Apache `AuthType Basic`), add the login to the environment's section of `deploy.ini`:

```ini
[staging]
site_user = client
site_password = the-password
```

or set `DEPLOY_SITE_PASSWORD` instead of `site_password`. Quotes around the values are fine. Put a password in quotes if it contains ` ;` or ` #`: without quotes, either one after a space starts a comment. The health check then logs in and expects `200`. If the login is rejected, the deploy finishes with "the health check failed".

The login is only sent to the site's own host, over http or https, and only after the site asks for it, so a redirect to another host never receives it.

Without `site_user`, a `401` still counts as up, with a note. In that case the check only shows that Nginx or Apache answers, not that PHP and Statamic work.

Two other notes:

- `--warm` doesn't work behind basic auth: `static:warm` gets a `401` for every page. Pages are cached on their first real visit instead.
- Leave `/.well-known/` outside the password protection, or certbot renewals fail.

## What is uploaded

Only what the server's Docker stack runs: `docker-compose.yml`, `docker-compose.remote.yml`, `docker/` and `statamic/`. Everything else at the top of the project folder (`docs/`, `README.md`, the `*.example` templates, `deploy.py`, `.gitignore`…) stays on your computer. To upload another top-level file, add it to `extra_includes` in `deploy.ini`, for example `/Caddyfile`.

Inside `statamic/`, these development-only files aren't uploaded either: `tests/`, `.github/`, `.vscode/`, `.idea/`, `.editorconfig`, `.gitattributes`, `.gitignore`, `.prettierrc*`, `.prettierignore`, `phpunit.xml` and the `*.md` files at its root.

Files that are no longer uploaded are not deleted from the server, even with `--delete`. To list what's left over from older deploys, run this in the server folder, check the list, then remove the files by hand:

```bash
ls -A | grep -vxE '\.env|\.deployed|docker-compose\.yml|docker-compose\.remote\.yml|docker|statamic'
```

## Never uploaded or deleted

`.env` files, `certs/`, `.git/`, and from `statamic/`: `vendor/` (a Docker volume on the server), `node_modules/`, `storage/`, `content/`, `users/`, `resources/users/`, `resources/forms/`, `public/assets/`, `public/img/`, `public/static/`, `public/vendor/`, `public/hot` and `database/*.sqlite`.

Content edited in the Control Panel stays on the server. To push local content on purpose, copy it by hand.

## Server requirements

- The project folder is already set up, with `.env` (with `COMPOSE_FILE=docker-compose.yml:docker-compose.remote.yml`) and `statamic/.env`.
- **The SSH user is root or can use sudo**, with or without a password (see [The sudo password](#the-sudo-password)). The files belong to `www-data`, so copying, chown and chmod run with sudo. If the user is in the `docker` group, Docker runs without sudo.
- Some free space in the SSH user's home for the upload copy and the backups. The upload copy is the code without content, uploads or `vendor`.
- On servers with no `www-data` user (RHEL/Rocky), set `owner = 33:33` in `deploy.ini`. That's the `www-data` uid inside the PHP container.

## Rollback

```bash
python3 deploy.py --env production --list-backups
python3 deploy.py --env production --rollback                     # latest
python3 deploy.py --env production --rollback <backup-name>.tar.gz
```

A rollback restores the code files, then runs the same server steps, including `composer install` from the restored `composer.lock`. Files added since the backup are not removed.



## Deploying by hand (without deploy.py)

These are the same steps `deploy.py` runs, for when you can't or don't want to use it. The examples use the staging server: `DigitalOceanTMServer` is the SSH host alias and `/data/webs/constructure` the server folder.

### 1. On your computer: build and upload

```bash
cd ~/Dockers/constructure
git status                                  # everything committed?
docker compose exec -T node npm run build   # builds statamic/public/build

# Upload to a copy in your home on the server. The live site isn't touched yet.
# Only docker-compose.yml, docker/ and statamic/ are sent, without server-owned folders.
rsync -rltz --checksum --delete --delete-excluded \
  --exclude '/statamic/.env' --exclude '/statamic/.env.*' \
  --exclude '/statamic/vendor/' --exclude '/statamic/node_modules/' --exclude '/statamic/storage/' \
  --exclude '/statamic/bootstrap/cache/*.php' --exclude '/statamic/content/' --exclude '/statamic/users/' \
  --exclude '/statamic/resources/users/' --exclude '/statamic/resources/forms/' \
  --exclude '/statamic/public/assets/' --exclude '/statamic/public/img/' --exclude '/statamic/public/static/' \
  --exclude '/statamic/public/storage' --exclude '/statamic/public/vendor/' --exclude '/statamic/public/hot' \
  --exclude '/statamic/public/.well-known/' --exclude '/statamic/public/*.tar.gz' \
  --exclude '/statamic/statamic_peak/' --exclude '/statamic/tests/' --exclude '.DS_Store' \
  --include '/docker-compose.yml' --include '/docker/' --include '/statamic/' --exclude '/*' \
  ./ DigitalOceanTMServer:deploy-cache/constructure-staging/
```

### 2. On the server: back up and copy into the live folder

```bash
ssh DigitalOceanTMServer
sudo -i
cd /data/webs/constructure

# Back up the code (not content, uploads, vendor or .env files)
mkdir -p /home/<you>/deploy-backups
tar --exclude=./.git --exclude=./.env --exclude=./statamic/.env --exclude=./statamic/vendor \
    --exclude=./statamic/node_modules --exclude=./statamic/storage --exclude=./statamic/content \
    --exclude=./statamic/users --exclude=./statamic/public/assets --exclude=./statamic/public/img \
    --exclude=./statamic/public/static --exclude=./statamic/public/vendor --exclude='./statamic/public/*.tar.gz' \
    -czf /home/<you>/deploy-backups/constructure-staging-$(date +%Y%m%d-%H%M%S).tar.gz .

# Preview, then copy. Never add --delete here: it would remove content, uploads and .env files.
rsync -rlt --checksum --itemize-changes --dry-run /home/<you>/deploy-cache/constructure-staging/ ./
rsync -rlt --checksum --itemize-changes /home/<you>/deploy-cache/constructure-staging/ ./
```

Then run the [server steps](#server-steps) below.

To roll back, extract a backup over the folder (`tar -xzf /home/<you>/deploy-backups/<backup>.tar.gz -C /data/webs/constructure`) and run the server steps again.

## Deploying with git on the server

If the server folder is a clone of the repository, the server can pull the code itself, without uploading anything. Check with `git -C /data/webs/constructure status`.

Git only brings what is committed. That's enough for Constructure:

- **The front-end build must be committed.** `statamic/public/build/` is in git and the server doesn't build assets. Run `docker compose exec node npm run build` on your computer, commit `public/build/` with the change and push, before pulling on the server.
- Git-ignored files on the server stay as they are: `.env`, `statamic/.env`, `docker-compose.override.yml`, `content/`, `users/`, `storage/`, `vendor/`, `public/assets/` and `public/index.php`.
- Committed files under `content/`, `resources/forms/` and `resources/users/` **are** updated by a pull, unlike with `deploy.py`. If the server copy of one was edited in the Control Panel, the pull stops with "Your local changes would be overwritten". Decide which version to keep before going on.

### One-time setup on the server

```bash
cd /data/webs/constructure
# The chmod in the server steps changes file modes (e.g. deploy.py loses its x bit).
# Without this, git sees every such file as modified.
git config core.fileMode false
```

If git says "detected dubious ownership" (the files belong to www-data, not root), allow the folder once:

```bash
git config --global --add safe.directory /data/webs/constructure
```

### Credentials

The repository is public, so `git pull origin main` needs no login.

If it becomes private, don't put a token in the pull URL: it is saved in root's shell history and, while git runs, anyone on the server can see it in the process list (`ps`). Use a read-only **deploy key** instead:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/constructure_deploy -N '' -C 'constructure staging'
cat ~/.ssh/constructure_deploy.pub   # add it in GitHub: repository Settings > Deploy keys (read-only)

cat >> ~/.ssh/config <<'CONF'
Host github-constructure
  HostName github.com
  User git
  IdentityFile ~/.ssh/constructure_deploy
  IdentitiesOnly yes
CONF

git remote set-url origin git@github-constructure:TsevdosMcNeil/constructure.git
git pull origin main   # no password or token from now on
```

If you must use a token, make it a fine-grained, read-only token for this repository only, and start the command with a space so bash doesn't save it in the history (works when `HISTCONTROL` includes `ignorespace`, the Ubuntu default):

```bash
 git pull 'https://<user>:<token>@github.com/TsevdosMcNeil/constructure.git' main
```

### Each deploy

```bash
# On your computer first: build, commit (including statamic/public/build) and push

ssh DigitalOceanTMServer
sudo -i
cd /data/webs/constructure
git status --short        # should be empty: local edits on the server block the pull
git log -1 --oneline      # note the current commit, to roll back to
git pull origin main
```

Then run the [server steps](#server-steps).

To roll back: `git reset --hard <commit>` (only tracked files change, content and `.env` files stay), then the server steps again.

## Server steps

After copying files by hand or pulling with git, run these as root (`sudo -i`) in the server folder. `deploy.py` runs the same.

```bash
cd /data/webs/constructure

# Rebuild the containers if docker/ or a compose file changed (cached: quick when nothing did)
docker compose up -d --build

# Owner and permissions. .env files are left out: chmod 644 would make them readable by every user.
docker compose exec -T -u root statamic sh -c 'mkdir -p vendor /tmp/composer && chown -R www-data:www-data vendor /tmp/composer'
find . ! -name .env -exec chown -h www-data:www-data {} +
find . -type d -exec chmod 755 {} +
find . -type f ! -name .env -exec chmod 644 {} +

# PHP dependencies and caches, as www-data (the PHP-FPM user), so new cache files stay writable
docker compose exec -T -u www-data statamic composer install --no-dev --prefer-dist --optimize-autoloader --no-interaction
docker compose exec -T -u www-data statamic php artisan config:clear
docker compose exec -T -u www-data statamic php artisan cache:clear
docker compose exec -T -u www-data statamic php artisan view:clear
docker compose exec -T -u www-data statamic php artisan route:clear
docker compose exec -T -u www-data statamic php artisan optimize
docker compose exec -T -u www-data statamic php please stache:warm
docker compose exec -T -u www-data statamic php please static:clear

# Re-execs PHP-FPM, dropping the shared-memory OPcache.
# Needed when the server's .env has OPCACHE_VALIDATE_TIMESTAMPS=0, harmless otherwise.
docker compose restart statamic
```

`composer install` matters whenever `statamic/composer.lock` changed. Without it, the new code runs with the old packages.

Running the artisan commands as root (without `-u www-data`) creates cache files owned by root, which PHP then can't overwrite. If that happens, run the `chown` line again.
