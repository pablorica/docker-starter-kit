# Automated Statamic + Docker setup

How to create a local Statamic project on Docker automatically with `new-statamic.sh`, plus every step for doing it by hand.

`new-statamic.sh` sets up a local Statamic site that runs on Docker, in one of two modes:

- **new**: a fresh Statamic site, optionally with the [Peak](https://statamic.com/starter-kits/studio1902/peak) starter kit.
- **repo**: an existing project cloned from git. Our Docker files are used, and the repository's own versions are left in place for you to compare.

It follows the same steps as the manual installation, using `~/Dockers/default` as the template project. Before it does anything, it asks you for every value that changes from one project to the next.

- [Requirements](#requirements)
- [Quick start](#quick-start)
- [What the script asks](#what-the-script-asks)
- [New site or existing repository](#new-site-or-existing-repository)
- [What the script does](#what-the-script-does)
- [How the stack fits together](#how-the-stack-fits-together)
- [Vite dev server (HMR)](#vite-dev-server-hmr)
- [Staging server (Nginx or Apache)](#staging-server-nginx-or-apache)
- [Deploying with deploy.py](#deploying-with-deploypy)
- [Personal defaults](#personal-defaults)
- [Manual installation (step by step)](#manual-installation-step-by-step)
- [Useful commands](#useful-commands)
- [Stopping the script and starting again](#stopping-the-script-and-starting-again)
- [Troubleshooting](#troubleshooting)
- [Security notes](#security-notes)

---

## Requirements

On your machine:

| Tool | Notes |
|---|---|
| Docker + Docker Compose v2 | `docker compose version` must work and Docker must be running |
| mkcert | Run `mkcert -install` **once** per machine so browsers trust the local certificates |
| git | Clones existing projects and pushes new ones |
| perl, curl | Used to edit `.env` safely and to check the site at the end (preinstalled on macOS) |

PHP, Composer and Node **don't** need to be installed locally. They run inside the `statamic` and `node` containers.

You also need the template project at `~/Dockers/default` with these files:

| File | Becomes (in the project) |
|---|---|
| `env.statamic.example` | `env.statamic.example` and `.env` |
| `docker-compose.statamic.example.yml` | `docker-compose.yml` |
| `docker-compose.statamic.remote.yml` | `docker-compose.remote.yml` |
| `Caddyfile.statamic.example` | `Caddyfile` |
| `gitignore.statamic.example` | `.gitignore` |
| `nginx.statamic.staging` | `nginx.conf.staging` |
| `apache.statamic.staging` | `apache.conf.staging` |
| `docker_statamic/` | `docker/` (PHP and Node Dockerfiles) |
| `statamic/vite.config.docker.mjs` | `statamic/vite.config.docker.mjs` |
| `statamic/env.example` | `statamic/.env`, only for a repository without its own `.env.example` |
| `docs/STATAMIC.md`, `docs/statamic-replace-email-in-content.md`, `docs/AUTOMATED-STATAMIC-DOCKER-SETUP.md` | `docs/` (optional: a warning if missing) |
| `deploy_statamic.py` | `deploy.py` (optional) |
| `deploy.ini.example` | `deploy.ini.example` (optional) |
| `docs/DEPLOY_STATAMIC.md` | `docs/DEPLOY.md` (optional) |

For new projects pushed to GitHub, you need an **empty** GitHub repository and GitHub access through SSH keys or the `gh` CLI.

---

## Quick start

```bash
# Once: put the script in ~/Dockers and make it executable
cp ~/Dockers/default/new-statamic.sh ~/Dockers/
chmod +x ~/Dockers/new-statamic.sh

# For each project
cd ~/Dockers
./new-statamic.sh
```

Answer the questions. To accept a default shown in `[brackets]`, press **Enter**. Before it changes anything, the script shows a summary and asks you to confirm.

### Pre-answering questions

Any question can be answered in advance with an environment variable. The script then skips that question:

```bash
# New Peak site
PROJECT=tm-studio SITE_TITLE="TM Studio" INSTALL_MODE=new ./new-statamic.sh

# Existing project
PROJECT=archio INSTALL_MODE=repo STATAMIC_REPO=git@github.com:pablorica/archio.git ./new-statamic.sh
```

Variable names: `DOCKERS_DIR`, `TEMPLATE_DIR`, `PROJECT`, `INSTALL_MODE` (new/repo), `STATAMIC_REPO`, `REPO_BRANCH`, `SITE_TITLE`, `SSL_PORT`, `NODE_PORT`, `PHP_VERSION`, `STAGING_DOMAIN`, `SERVER_DIR`, `DO_PEAK` (y/n), `PEAK_INTERACTIVE` (y/n), `CREATE_USER` (y/n), `CP_NAME`, `CP_EMAIL`, `CP_PASSWORD`, `DO_GIT` (y/n), `GITHUB_ORG`, `GITHUB_REPO`, `OPEN_BROWSER` (y/n), `START_VITE` (y/n).

---

## What the script asks

| Question | Default | Used for |
|---|---|---|
| Project slug | — | Folder name, local domain (`<slug>.localhost`), `COMPOSE_PROJECT_NAME` and the container names (`statamic_<slug>`, `node_<slug>`, `caddy_<slug>`) |
| Dockers folder | `~/Dockers` | Parent folder for all projects |
| Template project folder | `~/Dockers/default` | Source of the files that get copied |
| New site or existing repository? | `new` | See [New site or existing repository](#new-site-or-existing-repository) |
| Repository URL | — (required in repo mode) | The project to clone |
| Branch | blank = the repository's default | Branch to clone |
| Site name | the slug | `APP_NAME` |
| HTTPS port | the highest WordPress/Statamic SSL port in your other projects + 1 | `STATAMIC_SSL_PORT` (replaces `8462`). On the server, the same port is PHP-FPM's |
| Node/Vite port | HTTPS port − 3200 | `NODE_PORT` (replaces `5175`) |
| PHP version | `8.4` | `PHP_VERSION`: the `statamic` container is built from `php:<version>-fpm`. For an existing site, use the live server's version (see [PHP version](#php-version)) |
| Staging domain | `beta.<slug>.tm-studio.co.uk` | `server_name` / `ServerName` in the staging configs |
| Project folder on the staging server | `/data/webs/<slug>` | `root` / `DocumentRoot` in the staging configs |
| Install the Peak starter kit? | yes | New sites only. No = plain Statamic |
| Answer Peak's own setup questions yourself? | yes | No = Peak runs with its defaults (`--no-interaction`) |
| Create a Control Panel super user? | yes | In repo mode, skipped if the repository already has users in `users/` |
| CP user name / email / password | `Pablo Rica` / your default (or asked) / generated if blank | The CP login |
| Push to a new GitHub repository? | yes | New sites only |
| GitHub user/organisation, repository URL | `pablorica`, `git@github.com:<org>/<slug>.git` | `origin` remote |
| Open the site and the CP in the browser? | yes | Opens both at the end (macOS `open`) |
| Start the Vite dev server at the end? | yes | Runs Vite in the foreground (stop it with `Ctrl+C`) |

The script warns you when a port is busy on your machine or already set in another project's `.env`. Passwords and the site name can't contain a single quote (`'`).

---

## New site or existing repository

### New site

1. Statamic is installed with Composer (`statamic/statamic`, latest stable) into `statamic/`.
2. With Peak, the starter kit is installed on top (`php please starter-kit:install studio1902/statamic-peak --clear-site`). Peak then asks its own questions. Suggested answers:

   | Peak asks | Answer |
   |---|---|
   | Install the paid Peak Commands addon? | Your choice (it needs a licence, also in development) |
   | Overwrite `.env` with the Peak presets? | **Yes** |
   | Install npm dependencies? | **No**: the PHP container has no Node. The script runs `npm install` in the `node` container afterwards |
   | GitHub workflow for update PRs? | **No**: it would land in `statamic/.github`, and GitHub only reads `.github` at the repository root, which here is the project folder |
   | Exclude `public/_build` from git? | Yes if the server builds the assets, No if you commit the build |
   | The rest (locale, timezone, mailer, Imagick…) | Your choice |

3. The project folder (Docker files + `statamic/`) becomes one git repository and is pushed to GitHub, if you said yes.

### Existing repository

The script clones the repository and looks for the Statamic app (a `composer.json` that requires `statamic/cms`):

| Repository layout | What happens |
|---|---|
| **Whole project**: the repo has `statamic/composer.json` (Docker files + `statamic/`, like the projects this script creates) | The repository root **is** the project folder. Our template files are copied first, then every repository file that isn't there yet is restored. Where the repository has its own `docker-compose.yml`, `Caddyfile`, `docker/`…, **ours stay in place** and git shows them as modified |
| **App only**: `composer.json` at the repo root | The repository goes into `statamic/` with its own `.git`. Our Docker files sit around it in the project folder, outside the repository |

Then it creates `statamic/.env` from the repository's `.env.example` (or the template's `statamic/env.example`), comments out `APP_NAME`/`APP_ENV`/`APP_DEBUG`/`APP_URL` there (they come from the root `.env`), runs `composer install`, generates `APP_KEY` if it's empty, clears the caches, installs the npm packages and runs a build.

At the end it lists what to review:

```text
==> Repository files to review
    The repository has its own version of these files. OURS are in place (the stack runs with them):
      M  Caddyfile
      M  docker-compose.yml
    Compare:              git diff -- <file>
    Keep the repo's one:  git checkout -- <file>
```

`git diff -- docker-compose.yml` shows exactly what our version changes compared to the repository's. Keep whichever is better for each file and commit the result. For an app-only repository, the script lists any Docker or server files inside `statamic/` for you to compare by hand.

### Content that isn't in git

Many projects keep the site's data out of the repository. Statamic stores it as files, and editors change it on the server through the CP. Check the repository's `.gitignore` for lines like:

```gitignore
statamic/content     # entries, pages, globals, navigation…
statamic/users       # CP users
statamic/public/*    # index.php, .htaccess, uploaded assets (images…)
```

When those are ignored, a fresh clone has no pages (**every URL is a 404**), no CP users, and possibly no `public/index.php` (**"File not found."**). The script warns about all three. Copy them from the server (adjust the user, host and path):

```bash
cd ~/Dockers/<project>
SERVER=user@staging-server
DIR=/data/webs/<project>/statamic

rsync -avz "$SERVER:$DIR/content/"       statamic/content/
rsync -avz "$SERVER:$DIR/users/"         statamic/users/          # or create your own: php please make:user
rsync -avz --exclude build/ "$SERVER:$DIR/public/" statamic/public/  # index.php, .htaccess, assets
rsync -avz "$SERVER:$DIR/storage/forms/" statamic/storage/forms/  # optional: form submissions

docker compose exec -u www-data statamic php please stache:clear
docker compose exec -u www-data statamic php please static:clear
```

`--exclude build/` keeps your local build, which matches your local code. Run the same commands again whenever you want fresh content from the server.

> If a missing page shows a **500 error** instead of the 404 template, the 404 page (or the layout) uses entry variables that don't exist there. For example, `{{ collection:handle }}` with no entry makes Antlers look for a collection tag. Wrap it in `{{ if collection }} … {{ /if }}`.

### PHP version

An existing project's `composer.lock` was resolved for the PHP version it was built with. Some locked packages don't allow newer PHP (e.g. `nette/utils` v4.0.4 requires PHP below 8.4), and Composer then stops with *"your php version (8.4.x) does not satisfy that requirement"*.

When that happens, the script doesn't stop. It offers:

| Choice | What it does | When to use it |
|---|---|---|
| **1) Rebuild with another PHP version** | Sets `PHP_VERSION` in `.env`, rebuilds the `statamic` container, and runs `composer install` again. `composer.lock` isn't touched | **Recommended.** Use the live server's PHP version, so local matches production |
| 2) Update only the blocking packages | `composer update --with-all-dependencies <the packages in the error>`. Changes `composer.lock` | When you're moving the site to a newer PHP anyway. Review `git diff composer.lock` and test before deploying |
| 3) Stop | — | To decide later |

To avoid the question, answer the PHP version up front, e.g. `PHP_VERSION=8.3 ./new-statamic.sh`. To check the live server's version: `php -v` there (or `docker compose exec statamic php -v` if it runs this stack).

To change the version of an existing project later: edit `PHP_VERSION` in `.env`, then `docker compose up -d --build statamic`.

> The repository's content and users come with it, so log in with an existing CP account. If `users/` is ignored in that repository, the script creates the super user you asked for.

---

## What the script does

1. **Pre-flight checks.** docker, docker compose, mkcert, git, perl and curl are installed and Docker is running. Every template file exists and the project folder doesn't exist yet or is empty.
2. **Project folder and SSL certificate.** Creates `~/Dockers/<slug>/certs` and runs `mkcert` for `<slug>.localhost`. (No `pma.` name: a Statamic project has no database or phpMyAdmin.)
3. **Copies the template files** from `~/Dockers/default`, renaming them (e.g. `Caddyfile.statamic.example` becomes `Caddyfile`, `deploy_statamic.py` becomes `deploy.py`).
4. **Creates `.env`** (the Docker stack's settings) from `env.statamic.example`:
   - replaces `default` with the slug (`COMPOSE_PROJECT_NAME`, container names, `STATAMIC_HOST`, the CP logo path)
   - replaces ports `8462` and `5175` with the new ones
   - sets `APP_NAME` (in single quotes, so `&` and `$` are safe)
   - leaves `STATAMIC_URL` as it is: `https://${STATAMIC_HOST}:${STATAMIC_SSL_PORT}`, which Docker Compose fills in
5. **Fills in the staging configs** (`nginx.conf.staging`, `apache.conf.staging`): staging domain, server folder and PHP-FPM port.
6. **Repo mode: clones the repository** as described [above](#existing-repository).
7. **Starts Docker.** Pulls `caddy:2`, builds the `statamic` (PHP-FPM, `PHP_VERSION`) and `node` images with `--pull` so their base images are refreshed, and starts everything. Then it gives the `vendor` and Composer-cache volumes to `www-data`, the PHP-FPM user.
8. **Installs Statamic** (new) or the repository's dependencies (repo), as described above. If an existing `composer.lock` doesn't fit the PHP version, it asks what to do (see [PHP version](#php-version)). All PHP commands run as `www-data`, so cache and content files stay writable by the site.
9. **Front end.** Copies `vite.config.docker.mjs` into `statamic/` (see [Vite dev server](#vite-dev-server-hmr)), then runs `npm install` and `npm run build` in the `node` container, so the site works even without the dev server.
10. **Control Panel user.** `php please make:user <email> --super`.
11. **GitHub** (new sites only): `git init`, adopts the remote history if the repository already has commits (e.g. a LICENSE), stops and asks if `.env`, `statamic/.env` or `certs/local-key.pem` isn't ignored, then commits and pushes.
12. **Checks the site.** Requests `https://<slug>.localhost:<port>/` and `/cp` and reports the status codes (`200`, or `302` for the CP login redirect, are fine). It uses mkcert's root certificate, so a certificate problem shows up here too.
13. **Summary.** Prints the URLs and the CP login, opens both pages and starts the Vite dev server in the foreground.

If a command fails, the script stops and shows the line that failed.

---

## How the stack fits together

| Service | Image | Job |
|---|---|---|
| `statamic` | built from `docker/php` (PHP-FPM in the `PHP_VERSION` from `.env`, default 8.4; Imagick, Composer) | Runs Statamic. Speaks FastCGI on port 9000, not HTTP |
| `caddy` | `caddy:2` | **Local only** (`local-only` profile). HTTPS on `https://<slug>.localhost:<port>`, serves `public/` and hands `.php` to `statamic`. Also proxies the Vite dev server |
| `node` | built from `docker/node` | Runs npm and Vite. Kept alive with `tail -f /dev/null`, so you use `docker compose exec node …` |

Two `.env` files:

| File | What it holds |
|---|---|
| `.env` (project root) | The Docker stack: ports, container names, `APP_NAME`, `APP_ENV`, `STATAMIC_DEBUG`, `STATAMIC_URL`, OPcache. Read by `docker-compose.yml` |
| `statamic/.env` | The app: `APP_KEY`, mail, Statamic settings, licence key |

`docker-compose.yml` passes `APP_NAME`, `APP_ENV`, `APP_DEBUG` (from `STATAMIC_DEBUG`) and `APP_URL` (from `STATAMIC_URL`) to the containers, and real environment variables win over `statamic/.env`. So these four live **only in the root `.env`**. The script comments them out in `statamic/.env`, e.g.:

```ini
# APP_URL="https://tm-studio.localhost:8463"   <- set in the project root .env (docker-compose.yml)
```

To change one, edit the root `.env`, then run `docker compose up -d statamic node`. Containers only read environment variables when they're created.

`vendor/` and `node_modules/` live in Docker volumes (`<slug>_vendor`, `<slug>_node_modules`), not on your Mac. That's faster and keeps them out of the project folder. To see what's in them, use `docker compose exec statamic ls vendor`.

---

## Vite dev server (HMR)

```bash
cd ~/Dockers/<project>
docker compose exec node npx vite --config vite.config.docker.mjs
```

`statamic/vite.config.docker.mjs` loads the project's own `vite.config.js` and only adds the `server` settings Docker needs, so the project config (inputs, Tailwind, Peak's `_build` folder…) stays untouched. It works the same for Peak, a plain Statamic site or an existing repository.

How the requests travel:

1. Vite writes `APP_URL` (`https://<slug>.localhost:<port>`) to `public/hot`.
2. Statamic sees `public/hot` and points the page's CSS/JS at that URL: `/@vite/client`, `/resources/css/site.css`…
3. The browser asks Caddy for them over the site's own HTTPS origin, so there's no mixed content and no second certificate. Caddy passes them to `node:<NODE_PORT>`, and the HMR websocket too (`wss://<slug>.localhost:<port>/_vite/ws`).

When you stop Vite with `Ctrl+C`, it deletes `public/hot` and the site uses the build in `public/_build` again. If Vite was killed instead (e.g. `docker compose down`), delete the file by hand: `rm statamic/public/hot`.

To build the assets: `docker compose exec node npm run build`.

> If an existing project's `vite.config.js` sets `detectTls`, set it to `false`. It looks for Valet/Herd certificates, which don't exist in Docker, and Vite stops with "Unable to find Valet certificate files".

---

## Staging server (Nginx or Apache)

On the server there's **no Caddy and no Node**: `docker-compose.remote.yml` publishes PHP-FPM on `127.0.0.1:${STATAMIC_SSL_PORT}`, and the server's Nginx or Apache serves `public/` from disk and sends `.php` to the container.

| File | Server |
|---|---|
| `nginx.conf.staging` | Nginx |
| `apache.conf.staging` | Apache (2.4.26+) |

Both are templates. The script fills them in for each project:

| Placeholder | Replaced with | Example |
|---|---|---|
| `__PROJECT__` | Project slug (log file names) | `tm-studio` |
| `__DOMAIN__` | Staging domain | `beta.tm-studio.tm-studio.co.uk` |
| `__SERVER_DIR__` | Project folder on the server (the one with `docker-compose.yml`) | `/data/webs/tm-studio` |
| `__FPM_PORT__` | `STATAMIC_SSL_PORT` | `8466` |

Nginx/Apache read static files from the **host** path (`__SERVER_DIR__/statamic/public`), but PHP-FPM only knows the **container** path (`/var/www/html/public`). That's why both configs set `SCRIPT_FILENAME` to the container path.

Both configs:

- return `404` for hidden files and folders (`.git`, `.env`…), except `/.well-known/` so Let's Encrypt keeps working
- send missing asset URLs to Statamic instead of `404`, because Glide generates resized images (`/img/…`) the first time they're requested
- allow 50 MB uploads, matching `post_max_size` in `docker/php/conf.d/custom.ini`

The Nginx config has a commented `try_files` line for Statamic's **full** static caching (`STATAMIC_STATIC_CACHING_STRATEGY=full`).

Both have an optional **basic auth** block (commented out), to put staging behind a password. The comments show how to create the password file (`/etc/nginx/htpasswd/<project>` or `/etc/apache2/htpasswd/<project>`). The Apache block keeps `/.well-known/` open, so certbot renewals keep working. If you enable it, add `site_user` and `site_password` to `deploy.ini` so the deploy health check can log in (see `docs/DEPLOY.md`).

> **WordPress's `apache.conf.staging` doesn't work for Statamic.** It uses `ProxyPass` to an HTTP container, and the Statamic container speaks FastCGI. Use `apache.statamic.staging`.

### Installing it on the server

**Nginx:**

```bash
sudo cp nginx.conf.staging /etc/nginx/sites-available/<project>.conf
sudo ln -s /etc/nginx/sites-available/<project>.conf /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d <staging-domain>
```

**Apache:**

```bash
sudo a2enmod proxy proxy_fcgi rewrite headers
sudo cp apache.conf.staging /etc/apache2/sites-available/<project>.conf
sudo a2ensite <project>
sudo apachectl configtest && sudo systemctl reload apache2
sudo certbot --apache -d <staging-domain>
```

> **Apache + certbot:** certbot copies the `VirtualHost` into `<project>-le-ssl.conf` (port 443), which is the one that actually serves the site. If you change the config **after** running certbot, make the same change there too.

**Nginx, once per server:** add a catch-all `default_server` that drops requests with an unknown `Host` header. Without it, a request with a spoofed `Host` reaches the first site, and Statamic's static cache can store pages with the wrong domain in them:

```nginx
server {
    listen 80 default_server;
    listen [::]:80 default_server;
    listen 443 ssl default_server;
    listen [::]:443 ssl default_server;
    ssl_reject_handshake on;
    server_name _;
    return 444;
}
```

Check that hidden files are blocked:

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://<staging-domain>/.env        # 404
curl -s -o /dev/null -w '%{http_code}\n' https://<staging-domain>/.git/HEAD   # 404
```

### The server's `.env`

Start from a copy of the local `.env`, then change these values:

| Variable | On the server | Why |
|---|---|---|
| `COMPOSE_PROFILES` | commented out | Otherwise Caddy starts and tries to publish the same port as PHP-FPM |
| `COMPOSE_FILE` | `docker-compose.yml:docker-compose.remote.yml` (uncomment it) | Publishes PHP-FPM on `127.0.0.1` and keeps `node` out of the normal run |
| `STATAMIC_URL` | `https://<staging-domain>` (replace the whole line) | The public URL, without a port |
| `APP_ENV` | `production` (or `staging`) | |
| `STATAMIC_DEBUG` | `false` | No error details to visitors |
| `PHP_VERSION` | the server's target version | Keep it the same as local, so `composer.lock` installs the same way |
| `OPCACHE_VALIDATE_TIMESTAMPS` | `0` | Faster. After each deploy, run `docker compose restart statamic` |

And in `statamic/.env` on the server: a new `APP_KEY` (`php artisan key:generate`), the Statamic licence key, real mail settings, and `STATAMIC_STATIC_CACHING_STRATEGY` if you use static caching.

### Deploying

Use `deploy.py` from your computer: see [Deploying with deploy.py](#deploying-with-deploypy). These are the server-side steps it runs, in case you need to run them by hand on the server:

```bash
cd <server-dir>
git pull
docker compose up -d --build                                                  # uses both compose files (COMPOSE_FILE)
docker compose exec -u www-data statamic composer install --no-dev --optimize-autoloader
docker compose --profile build-only run --rm node sh -c "npm install && npm run build"   # if public/_build isn't committed
docker compose exec -u www-data statamic php please stache:clear
docker compose exec -u www-data statamic php please static:clear
docker compose exec -u www-data statamic php artisan optimize
docker compose restart statamic                                               # with OPCACHE_VALIDATE_TIMESTAMPS=0
docker compose ps                                                             # statamic only: no caddy, no node
```

---

## Deploying with deploy.py

Each project gets `deploy.py`, which uploads your local changes to the staging or production server. The full guide is `docs/DEPLOY.md` in the project (`docs/DEPLOY_STATAMIC.md` in the template).

```bash
cd ~/Dockers/<project>
python3 deploy.py --dry-run            # checks + list of changes, the live site isn't touched
python3 deploy.py --env staging        # deploy (asks for the SSH host and server folder the first time)
python3 deploy.py --env production --rollback   # restore the latest backup
```

In short, it:

1. stops if anything isn't committed (in the project, or in `statamic/` for app-only repositories)
2. builds the assets in the local `node` container (`npm run build`)
3. uploads the code to a copy on the server, shows what will change in the live folder and asks for confirmation
4. backs up the live code (the last 5 are kept), then copies the changes in with `sudo rsync`
5. sets the owner to `www-data` and the permissions, then runs `composer install --no-dev` and clears and rebuilds the caches inside the `statamic` container
6. restarts `statamic` when `OPCACHE_VALIDATE_TIMESTAMPS=0`, or rebuilds it when `docker/` or a compose file changed
7. checks that `STATAMIC_URL` (from the server's `.env`) responds

It **never uploads or deletes** server data: the `.env` files, `content/`, `users/`, `storage/`, uploaded assets, the Glide and static caches, and `vendor/`. Content edited in the Control Panel stays on the server.

Before the first deploy, the server needs:

- the project folder set up as in [Staging server](#staging-server-nginx-or-apache), with its own `.env` (including `COMPOSE_FILE=docker-compose.yml:docker-compose.remote.yml`) and `statamic/.env`
- an SSH user that is root or can use `sudo`
- the `vendor` and Composer-cache volumes owned by `www-data`, once, after the first `docker compose up -d` (they start out owned by root, so `composer install` as `www-data` would fail):

  ```bash
  docker compose exec -u root statamic sh -c 'mkdir -p vendor && chown -R www-data:www-data vendor /tmp/composer'
  ```

Your answers (SSH host and server folder) are saved per environment in `deploy.ini`, next to `deploy.py`. `deploy.ini.example` shows every setting. If you save the sudo password there, `deploy.py` sets the file to mode `600` and ignores it locally in `.git/info/exclude`. It never goes into git.

---

## Personal defaults

The top of the script has a block of personal defaults. These are the values offered when you press Enter:

```bash
DEFAULT_DOCKERS_DIR="$HOME/Dockers"
DEFAULT_CP_NAME="Pablo Rica"
DEFAULT_CP_EMAIL=""                       # your CP login email (blank = asked every time)
DEFAULT_GITHUB_ORG="pablorica"
DEFAULT_STAGING_SUFFIX="tm-studio.co.uk"  # suggested staging domain: beta.<slug>.<suffix>
DEFAULT_SERVER_BASE="/data/webs"          # suggested server folder: <base>/<slug>
STATAMIC_PACKAGE="statamic/statamic"
PEAK_PACKAGE="studio1902/statamic-peak"

# Ports in env.statamic.example that get replaced per project
TPL_SSL_PORT=8462
TPL_NODE_PORT=5175
```

If you add or rename files in `~/Dockers/default`, update `TEMPLATE_FILES` (required files) or `OPTIONAL_FILES` (copied when present) in the same block. Subfolders such as `docs/` are created automatically.

---

## Manual installation (step by step)

These are the same steps the script runs, in case you need to run any of them by hand. Replace the placeholders:

| Placeholder | Example |
|---|---|
| `<project>` | `tm-studio` |
| `<ssl-port>` / `<node-port>` | `8466` / `5266` |
| `<php-version>` | `8.4` (new) or the live server's version, e.g. `8.3` |
| `<staging-domain>` | `beta.tm-studio.tm-studio.co.uk` |
| `<server-dir>` | `/data/webs/tm-studio` |
| `<github-user>` | `pablorica` |

### 1. Docker

#### Create the project folder and the SSL certificate

```bash
mkdir -p ~/Dockers/<project>/certs
cd ~/Dockers/<project>
mkcert -cert-file ./certs/local.pem -key-file ./certs/local-key.pem <project>.localhost
```

#### Copy the files from the template project

```bash
cd ~/Dockers/<project>
cp ../default/env.statamic.example env.statamic.example
cp ../default/docker-compose.statamic.example.yml docker-compose.yml
cp ../default/docker-compose.statamic.remote.yml docker-compose.remote.yml
cp ../default/Caddyfile.statamic.example Caddyfile
cp ../default/gitignore.statamic.example .gitignore
cp ../default/nginx.statamic.staging nginx.conf.staging
cp ../default/apache.statamic.staging apache.conf.staging
cp -R ../default/docker_statamic docker
mkdir -p docs
cp ../default/docs/STATAMIC.md ../default/docs/statamic-replace-email-in-content.md docs/
cp ../default/docs/AUTOMATED-STATAMIC-DOCKER-SETUP.md docs/
cp ../default/deploy_statamic.py deploy.py
cp ../default/deploy.ini.example deploy.ini.example
cp ../default/docs/DEPLOY_STATAMIC.md docs/DEPLOY.md
```

#### Create and edit the `.env` file

```bash
cp env.statamic.example .env
```

Replace in `.env`:

| Find | Replace with |
|---|---|
| `default` (everywhere) | `<project>` |
| `8462` | `<ssl-port>` (`STATAMIC_SSL_PORT`) |
| `5175` | `<node-port>` (`NODE_PORT`) |

and set `APP_NAME='<Site name>'`. For an existing site, set `PHP_VERSION` to the live server's version (e.g. `8.3`). Leave `STATAMIC_URL` as it is: Docker Compose fills in `${STATAMIC_HOST}` and `${STATAMIC_SSL_PORT}`. To see the final values: `docker compose config --environment`.

#### Fill in the staging configs

```bash
for f in nginx.conf.staging apache.conf.staging; do
  perl -pi -e 's/__PROJECT__/<project>/g; s/__DOMAIN__/<staging-domain>/g; s|__SERVER_DIR__|<server-dir>|g; s/__FPM_PORT__/<ssl-port>/g' "$f"
done
```

#### Start the stack

```bash
mkdir -p statamic                  # new site (an existing app goes here instead, see below)
docker compose pull --ignore-buildable
docker compose build --pull
docker compose up -d
docker compose ps
```

Expected output:

```
NAME                   ...   PORTS
caddy_<project>        ...   0.0.0.0:<ssl-port>-><ssl-port>/tcp
node_<project>         ...   127.0.0.1:<node-port>-><node-port>/tcp
statamic_<project>     ...   9000/tcp
```

Give the `vendor` and Composer-cache volumes to `www-data` (they start empty and owned by root):

```bash
docker compose exec -u root statamic sh -c 'mkdir -p vendor && chown -R www-data:www-data vendor /tmp/composer'
```

### 2a. New Statamic site

`composer create-project` needs an empty folder, and `statamic/` already holds the `vendor` mount point, so create the skeleton in `/tmp` inside the container and copy it across:

```bash
docker compose exec -u www-data statamic composer create-project --no-install --no-scripts --prefer-dist statamic/statamic /tmp/statamic-skeleton
docker compose exec -u www-data statamic sh -c 'cp -a /tmp/statamic-skeleton/. /var/www/html/ && rm -rf /tmp/statamic-skeleton'

# The skeleton's own post-install steps
docker compose exec -u www-data statamic cp .env.example .env
docker compose exec -u www-data statamic composer install
docker compose exec -u www-data statamic php artisan key:generate
docker compose exec -u www-data statamic touch database/database.sqlite
docker compose exec -u www-data statamic php artisan migrate --force
```

In `statamic/.env`, comment out `APP_NAME`, `APP_ENV`, `APP_DEBUG` and `APP_URL`: they come from the root `.env` (see [How the stack fits together](#how-the-stack-fits-together)).

#### Peak (optional)

```bash
docker compose exec -u www-data statamic php please starter-kit:install studio1902/statamic-peak --clear-site --without-user
```

See the [suggested answers](#new-site) to Peak's questions. Answer **No** to installing npm dependencies.

### 2b. Existing repository

**Whole project** (the repo has `statamic/composer.json`): adopt the repository's history without overwriting the files you just copied.

```bash
cd ~/Dockers/<project>
git init
git remote add origin git@github.com:<github-user>/<project>.git
git fetch origin
git reset origin/main                              # keeps your local files untouched (use the repo's default branch)
git ls-files --deleted -z | xargs -0 git checkout --   # restores everything that's missing locally
git status                                         # M = the repo has its own version: compare with git diff
```

**App only** (`composer.json` at the repo root):

```bash
cd ~/Dockers/<project>
git clone git@github.com:<github-user>/<project>.git statamic
```

Then, in both cases:

```bash
cp statamic/.env.example statamic/.env             # then comment out APP_NAME, APP_ENV, APP_DEBUG and APP_URL
docker compose exec -u www-data statamic composer install
docker compose exec -u www-data statamic php artisan key:generate   # only if APP_KEY is empty
docker compose exec -u www-data statamic php please stache:clear
docker compose exec -u www-data statamic php please static:clear
docker compose exec -u www-data statamic php artisan cache:clear
```

### 3. Front end

```bash
cp ../default/statamic/vite.config.docker.mjs statamic/
docker compose exec node npm install
docker compose exec node npm run build
```

If the app's Vite config isn't `vite.config.js` (e.g. `vite.config.mjs`), change the `import projectConfig from './vite.config.js'` line in `vite.config.docker.mjs` to match.

### 4. Control Panel user

```bash
docker compose exec -u www-data statamic php please make:user <email> --super --name="<Name>" --password='<password>'
# or interactively:
docker compose exec -u www-data statamic php please make:user
```

### 5. Check it works

Open `https://<project>.localhost:<ssl-port>/` and the Control Panel at `https://<project>.localhost:<ssl-port>/cp`. Or from the terminal:

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://<project>.localhost:<ssl-port>/     # 200
curl -s -o /dev/null -w '%{http_code}\n' https://<project>.localhost:<ssl-port>/cp   # 302 (to the login page)
```

### 6. GitHub (new sites)

Create an empty repository on GitHub first (e.g. `https://github.com/<github-user>/<project>`).

```bash
cd ~/Dockers/<project>
git init
git remote add origin git@github.com:<github-user>/<project>.git
git check-ignore .env statamic/.env certs/local-key.pem   # all three must be listed
git add .
git commit -m "Initial commit: Statamic scaffold"
git push -u origin main
```

> Don't put a personal access token in the clone/push URL. It gets saved in your shell history and in notes. Use SSH or `gh auth login` instead.

---

## Useful commands

```bash
cd ~/Dockers/<project>

docker compose up -d                                                # start the stack
docker compose down                                                 # stop everything (volumes are kept)
docker compose ps                                                   # status
docker compose logs -f statamic caddy                               # follow logs
docker compose exec node npx vite --config vite.config.docker.mjs   # Vite dev server (foreground)
docker compose exec node npm run build                              # production build
docker compose exec node npm install <package>                      # npm (any npm command)
docker compose exec -u www-data statamic composer update            # Composer (any composer command)
docker compose exec -u www-data statamic php please <command>       # Statamic CLI
docker compose exec -u www-data statamic php artisan <command>      # Laravel CLI
tail -f statamic/storage/logs/laravel.log                           # Laravel log
```

Clearing caches: see "Clear cache and static files" in `docs/STATAMIC.md`.

---

## Stopping the script and starting again

To stop the script at any point, press `Ctrl+C`. Nothing is undone automatically, and the script refuses to run again while the project folder exists. So clean up before you rerun it. What's left over depends on when you stopped it:

| Left over | Created by | Why it matters |
|---|---|---|
| The project folder `~/Dockers/<slug>` | Step 1 | The script stops with *"already exists and isn't empty"* |
| A temporary clone `~/Dockers/.<slug>-clone.XXXXXX` | Repo mode, while cloning | Harmless, but takes space |
| Containers `statamic_<slug>`, `caddy_<slug>`, `node_<slug>` | *Starting Docker* and later | **They keep running** and hold the ports (*"Port … looks busy"*, then *"port is already allocated"*). With the same slug, the new containers also clash by name |
| Volumes `<slug>_vendor`, `<slug>_node_modules`, `<slug>_composer_cache` | *Starting Docker* and later | A rerun would reuse them, e.g. a `vendor/` installed for the wrong PHP version |
| Images `<slug>-statamic`, `<slug>-node` | *Starting Docker* | Harmless (rebuilt on the next run), but they take space |

Deleting the folder **doesn't** stop the containers. Always stop Docker first.

### Clean up: the project folder still exists

```bash
cd ~/Dockers/<slug>
docker compose --profile local-only down -v --remove-orphans --rmi local   # containers, volumes and the built images
cd ~/Dockers
rm -rf <slug> .<slug>-clone.*
```

`-v` removes the volumes. `--rmi local` removes the images built for this project (not `caddy:2`).

### Clean up: you already deleted the folder

```bash
SLUG=<slug>
docker rm -f "statamic_$SLUG" "caddy_$SLUG" "node_$SLUG" 2>/dev/null
docker volume rm "${SLUG}_vendor" "${SLUG}_node_modules" "${SLUG}_composer_cache" 2>/dev/null
docker image rm "${SLUG}-statamic" "${SLUG}-node" 2>/dev/null
rm -rf ~/Dockers/."$SLUG"-clone.*
```

`2>/dev/null` hides the "no such container/volume" messages for things that were never created.

### Check that nothing is left

```bash
SLUG=<slug>
docker ps -a --format '{{.Names}}' | grep "$SLUG"     # containers: should print nothing
docker volume ls --format '{{.Name}}' | grep "$SLUG"  # volumes: should print nothing
lsof -nP -iTCP:<ssl-port> -sTCP:LISTEN                # port: should print nothing
lsof -nP -iTCP:<node-port> -sTCP:LISTEN
```

If a port is still busy, find out who holds it:

```bash
docker ps --format 'table {{.Names}}\t{{.Ports}}' | grep <ssl-port>
```

If it's another project's container, stop that project (`cd ~/Dockers/<other> && docker compose down`) or choose different ports.

### Run the script again

```bash
cd ~/Dockers
./new-statamic.sh
```

You can reuse the same slug and ports. Pre-answer what you already know, so the questions you've answered before are skipped, e.g. `PHP_VERSION=8.3 ./new-statamic.sh`. See [Pre-answering questions](#pre-answering-questions).

---

## Troubleshooting

| Problem | What to check |
|---|---|
| "Port X looks busy" / "already set in another project's .env" | Another project uses that port. Stop it with `docker compose down`, or choose different ports. |
| "… already exists and isn't empty" after a failed run | Remove the half-made project, containers and volumes first. See [Stopping the script and starting again](#stopping-the-script-and-starting-again). |
| "Port … looks busy" with the ports of an earlier attempt | That attempt's containers are still running. See [Stopping the script and starting again](#stopping-the-script-and-starting-again). |
| Browser shows a certificate warning | Run `mkcert -install` once, then restart the browser. |
| Every URL returns 404 (the 404 template, or a 500 from it) | The repository has no `content/`. See [Content that isn't in git](#content-that-isnt-in-git). |
| Every page shows only *"File not found."* | PHP-FPM can't find `public/index.php`. Check `ls statamic/public/index.php`. Some repositories don't track it (check `git check-ignore -v public/index.php` in the app). Copy it from the live/staging server, then reload. |
| *"The \"--password\" option does not exist"* in `laravel.log` | Older Statamic's `make:user` has no `--password`. The script then runs `make:user` interactively. To do it by hand: `docker compose exec -u www-data statamic php please make:user`. |
| `502` from Caddy | `statamic` isn't running: `docker compose ps`, `docker compose logs statamic`. |
| `500` error page | `statamic/storage/logs/laravel.log`. For the full error in the browser, set `STATAMIC_DEBUG=true` in the **root** `.env`, then `docker compose up -d statamic`. |
| "Vite manifest not found" | No build yet: `docker compose exec node npm run build`. |
| CSS/JS don't load, requests to `/@vite/client` fail | `public/hot` is left over from a dev server that was killed. Delete it: `rm statamic/public/hot`. |
| `APP_URL is not set` / "Cannot read properties of undefined (reading 'startsWith')" | The `node` service has no `APP_URL`. Check its `environment:` in `docker-compose.yml` (it comes from `STATAMIC_URL`). |
| "Unable to find Valet certificate files" | The project's `vite.config.js` uses `detectTls`. Set it to `false` (see [Vite dev server](#vite-dev-server-hmr)). |
| `npm install` hangs after *"npm warn deprecated puppeteer@…"* | Puppeteer is downloading Chrome, which can hang in the Alpine container (no ARM build). `docker-compose.yml` sets `PUPPETEER_SKIP_DOWNLOAD=true` for the `node` service so it's skipped. In older projects, add it there, or run `docker compose exec -e PUPPETEER_SKIP_DOWNLOAD=true -e PUPPETEER_SKIP_CHROMIUM_DOWNLOAD=true node npm install`. |
| Vite doesn't notice file changes | Set `VITE_USE_POLLING=true` in the root `.env`, then `docker compose up -d node`. |
| HMR doesn't connect (`wss://…/_vite/ws` fails) | Vite must run with `--config vite.config.docker.mjs`, and the `Caddyfile` must have the Vite routes. `docker compose logs caddy`. |
| `APP_NAME`/`APP_URL`/`APP_DEBUG` changes in `statamic/.env` do nothing | They come from the root `.env`: change them there, then `docker compose up -d statamic node` (see [How the stack fits together](#how-the-stack-fits-together)). |
| Changes to PHP files don't show | `OPCACHE_VALIDATE_TIMESTAMPS` is `0` (production setting). Set it to `1` locally, or `docker compose restart statamic`. |
| "Statamic Pro is required" when creating a user | The site already has users and Pro is off. Set `STATAMIC_PRO_ENABLED=true` in `statamic/.env` (a Pro licence is needed in production). |
| *"your php version (8.4.x) does not satisfy that requirement"* | The repository's `composer.lock` needs an older PHP. See [PHP version](#php-version): set `PHP_VERSION=8.3` (or the live server's version) in `.env`, then `docker compose up -d --build statamic` and `composer install` again. |
| Peak install failed | Read the output above it. The usual cause is a Composer conflict with the Statamic version. Run `docker compose exec -u www-data statamic php please starter-kit:install studio1902/statamic-peak --clear-site` again by hand. |
| Clone failed | Check GitHub access: `ssh -T git@github.com` or `gh auth status`. |
| `Permission denied` writing `storage/`, `content/`, `users/` | See Linux file permissions below. On macOS this shouldn't happen. |
| Docker: `bind source path does not exist` for the Caddyfile | `Caddyfile` is missing. If it exists as a **folder**, delete the folder and copy the file from the template again. |

### Linux file permissions

On macOS, Docker Desktop maps file ownership for you. On Linux, files in `./statamic` keep their real owner, so PHP-FPM (`www-data`, uid 33) may not be able to write to `storage/`, `bootstrap/cache/`, `content/`, `users/` or `public/img/`. Either give those folders to uid 33:

```bash
sudo chown -R 33:33 statamic/storage statamic/bootstrap/cache statamic/content statamic/users statamic/public
```

or run the containers as your own user (uncomment the `user:` lines in `docker-compose.yml` and set the PHP-FPM user in the image accordingly).

---

## Security notes

- **Never commit `.env`, `statamic/.env` or `certs/`.** The script stops and asks if they aren't in `.gitignore`.
- **Don't store GitHub tokens or passwords in plain-text notes or in git URLs.** If a token has been exposed, revoke it in **GitHub → Settings → Developer settings → Personal access tokens**.
- For GitHub access, use SSH keys (`git@github.com:...`) or the GitHub CLI (`gh auth login`).
- The script prints the CP password at the end so you can save it in your password manager.
- Each environment needs its own `APP_KEY`: generate a new one on the server.
- On Nginx servers, add the `default_server` catch-all once (see [Staging server](#staging-server-nginx-or-apache)) to protect the static cache from spoofed `Host` headers.
