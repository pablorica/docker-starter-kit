
# Change Log

All notable changes to this project will be documented in this file.
 
The format is based on [Keep a Changelog](http://keepachangelog.com/)
and this project adheres to [Semantic Versioning](http://semver.org/).

---

## [0.9.1] - 2026-12-18

### Added

 - **Synchronisation of remote/local databases** A reusable, interactive Python CLI utility for copying a production WordPress database to a local Docker Compose development environment over SSH.


## [0.9.0] - 2026-12-11

### Added
 - Environment Colours addon (`codigo/statamic-environment-colours`) in `statamic/addons/codigo/statamic-environment-colours`. The Control Panel gets a red top bar and a "● LIVE" badge on production, and a gold top bar and a "● STAGING" badge on staging, plus a coloured stripe on the login screen and "[LIVE]" / "[STAGING]" in the tab title. 

## [0.8.2] - 2026-12-09

### Added

 - `deploy_wordpress.py` builds locally and deploys only compiled and runtime files to staging or production, with a backup, rollback, optional media and database push, and a health check. Documented in `docs/DEPLOY_WORDPRESS.md`, with `deploy_wordpress.ini.example`.


## [0.8.1] - 2026-12-07

### Added

- `deploy_statamic.py`: deploys a Statamic project from `~/Dockers/<project>` to a staging or production server that runs the same Docker setup.
  - Checks that everything is committed, builds the assets in the local `node` container, and uploads the code to a copy on the server (the live site isn't touched yet).
  - Shows the changes to the live folder and asks for confirmation, backs up the live code (keeping the last 5), then copies the changes in with `sudo rsync`.
  - Sets the owner (`www-data`) and permissions, runs `composer install --no-dev`, clears and rebuilds the Laravel/Statamic caches, and restarts or rebuilds the `statamic` container when needed. Then it checks the site responds (with HTTP basic auth if the site uses it).
  - Never uploads or deletes server data: `.env` files, `content/`, `users/`, `storage/`, uploaded assets, the Glide and static caches, and `vendor/`.
  - Options: `--dry-run`, `--rollback`, `--list-backups`, `--glide`, `--warm`, `--search`, `--delete`, `--restart`, `--skip-build` and more.
  - The sudo password comes from `DEPLOY_SUDO_PASSWORD`, `deploy.ini` or a prompt, and never appears in a command line or a file on the server.
- `deploy_statamic.ini.example`: every `deploy.py` setting, per environment.
- `docs/DEPLOY_STATAMIC.md`: guide for `deploy.py` (usage, the sudo password, what it does, password-protected sites, what is never uploaded, server requirements, rollback).
- `new-statamic.sh`: copies the deployment files into new projects: `deploy_statamic.py` → `deploy.py`, `deploy.ini.example` → `deploy.ini.example`, `docs/DEPLOY_STATAMIC.md` → `docs/DEPLOY.md`. They're optional, like the docs: a warning if one is missing from the template.
- Optional HTTP basic auth (commented out) in `nginx.conf.staging`, `nginx.statamic.staging`, `apache.conf.staging` and `apache.statamic.staging`, with the commands to create the password file. The Apache versions keep `/.well-known/` open for certbot, and in `apache.conf.staging` phpMyAdmin keeps its own password (`.htpasswd-pma`).
- `docs/AUTOMATED-STATAMIC-DOCKER-SETUP.md`: new "Deploying with deploy.py" section (what it does, what it never touches, what the server needs before the first deploy), the deployment files in the template table and manual copy steps, and a note about the basic-auth option.

### Changed

- `nginx.conf.staging` and `nginx.statamic.staging`: no `listen 80` in the site block. Certbot manages the port-80 redirect block, and with both blocks on port 80 for the same name Nginx ignores the second one, so the site (and its password) could be served over plain HTTP.
- `docs/AUTOMATED-STATAMIC-DOCKER-SETUP.md`: the server "Deploying" commands now point to `deploy.py`, and are kept as the manual fallback.

## [0.8.0] - 2026-12-07

### Added

- `new-statamic.sh`: interactive script that creates a local Statamic project on Docker from the `default` template, in two modes:
  - **new**: a fresh Statamic site (`statamic/statamic`, latest stable), optionally with the Peak starter kit (`studio1902/statamic-peak`), answering Peak's questions yourself or with its defaults.
  - **repo**: an existing project cloned from git. It detects the layout: the whole project (Docker files + `statamic/`), where the repository becomes the project folder, or only the Statamic app, which goes into `statamic/`. Our Docker files are kept, and the script lists the repository's own versions to compare (`git diff -- <file>`, `git checkout -- <file>` to keep theirs).
  - Asks for project slug, site name, ports, PHP version, staging domain and server folder, Peak, Control Panel user, GitHub repository, and whether to open the browser and start Vite at the end.
  - Suggests the next free HTTPS port across all WordPress and Statamic projects in `~/Dockers` (Node = HTTPS − 3200), and warns if a port is busy or already set in another project's `.env`.
  - Creates the mkcert certificate, copies the template files, writes `.env`, builds and starts the stack, installs Composer and npm dependencies, runs a production build, creates a super user and checks that `/` and `/cp` respond (using mkcert's root certificate).
  - New sites: optionally pushes to an empty GitHub repository, stopping to ask if `.env`, `statamic/.env` or `certs/local-key.pem` isn't ignored.
  - Every question can be answered in advance with an environment variable (e.g. `PROJECT=foo PHP_VERSION=8.3 ./new-statamic.sh`). The script stops with an error, instead of looping, when a required answer is missing and input is closed.
- `new-statamic.sh`: if an existing `composer.lock` doesn't allow the container's PHP version, it offers to rebuild the `statamic` container with another PHP version (recommended: the live server's), update only the blocking packages, or stop.
- `new-statamic.sh`: warns when a cloned repository has no `public/index.php` ("File not found.") or no `content/` / `users/` (every URL returns 404), and explains how to copy them from the server.
- `docs/AUTOMATED-STATAMIC-DOCKER-SETUP.md`: runbook for the script, with the same structure as the WordPress one: requirements, questions, new site vs existing repository, PHP version, content that isn't in git, how the stack fits together, Vite dev server, staging server, manual installation, useful commands, stopping the script and cleaning up (containers, volumes, images, ports), troubleshooting and security notes.
- `Caddyfile.statamic.example`: local HTTPS with the mkcert certificate, `php_fastcgi` to the `statamic` container, and the Vite dev server (assets and the HMR websocket on `/_vite/ws`) proxied over the same HTTPS origin.
- `statamic/vite.config.docker.mjs`: loads the project's own `vite.config.js` and only adds the Docker dev-server settings (`origin`, host, port, HMR), so the project config stays untouched. Works with Vite 8.1+ (`server.ws`) and older Vite (`server.hmr`). Run it with `docker compose exec node npx vite --config vite.config.docker.mjs`.
- `nginx.statamic.staging` and `apache.statamic.staging`: staging templates (`__PROJECT__`, `__DOMAIN__`, `__SERVER_DIR__`, `__FPM_PORT__`) for the Statamic container, which speaks FastCGI. Both block hidden files with a 404 (except `.well-known`) and allow 50 MB uploads. Nginx has a commented line for Statamic's full static caching.
- `gitignore.statamic.example`: root `.gitignore` for Statamic projects (tracks the Docker files, lock files, `public/index.php` and `.htaccess`, favicons and logos; ignores secrets, certificates, content, users and uploads).
- `env.statamic.example`: `COMPOSE_PROJECT_NAME`, `PHP_VERSION` and `VITE_USE_POLLING`.

### Changed

- `APP_NAME`, `APP_ENV`, `APP_DEBUG` and `APP_URL` now live only in the root `.env` (`APP_NAME`, `APP_ENV`, `STATAMIC_DEBUG`, `STATAMIC_URL`). `docker-compose.yml` passes them to the containers, and the script comments them out in `statamic/.env`, so there's one place to change them.
- `docker_statamic/php/Dockerfile`: the PHP version comes from `PHP_VERSION` (build arg, default `8.4`) instead of being fixed at 8.4.
- `docker-compose.statamic.example.yml`: `PHP_VERSION` build arg; `node` gets `APP_URL`, `NODE_PORT`, `VITE_USE_POLLING` and `PUPPETEER_SKIP_DOWNLOAD`; `OPCACHE_VALIDATE_TIMESTAMPS` defaults to `1`; defaults for the container names; the `Caddyfile` mount uses the long bind syntax, so Docker refuses to start if the file is missing instead of creating an empty folder.
- `docker-compose.statamic.remote.yml`: `restart: unless-stopped` for `statamic`.
- `env.statamic.example`: comments for each setting; Caddy's `LOG_LEVEL` is `info`.
- `statamic/env.example`: now only the fallback `statamic/.env` for repositories without their own `.env.example`. Laravel 11+ variable names (`CACHE_STORE`, `BROADCAST_CONNECTION`), and no `APP_*` values.
- `docs/STATAMIC.md`: the old "Install Statamic in Docker" section is replaced by a link to the runbook and the day-to-day Docker commands.
- The local certificate only covers `<slug>.localhost` (Statamic has no phpMyAdmin).

### Fixed

- `docker-compose.statamic.example.yml`: the `node` service had both `image:` and `build:`, so `docker compose pull` replaced the custom Node image and `docker/node/Dockerfile` was never used.
- Vite "Cannot read properties of undefined (reading 'startsWith')": the `node` container had no `APP_URL`.
- Vite "Unable to find Valet certificate files": the script sets `detectTls: false` in the project's `vite.config.js` (Caddy does TLS in Docker).
- `npm install` hanging while Puppeteer downloaded Chrome in the Alpine container (no ARM build). Puppeteer and Browsershot are only needed for Peak's social images.
- `statamic/env.example`: `APP_KEY=************` isn't a valid key and made Laravel fail; it's now empty and generated by `php artisan key:generate`.
- `env.statamic.example`: removed `LOG_CHANNEL`, `CACHE_DRIVER`, `FILESYSTEM_DISK`, `QUEUE_CONNECTION` and `SESSION_*`, which were never passed to a container. An empty `OPCACHE_VALIDATE_TIMESTAMPS` turned the PHP file check off.
- Nginx staging config: missing images returned 404 instead of reaching Statamic, so Glide never generated new resized images (`/img/…`).
- The WordPress `apache.conf.staging` can't serve Statamic (it uses `ProxyPass` to an HTTP container), replaced by `apache.statamic.staging`.
- `new-statamic.sh`: an app-only repository was cloned into a folder with `700` permissions; `make:user --password` failed on older Statamic (it now asks interactively); the CP login was shown in the summary even when no user was created.
- `gitignore.statamic.example`: files inside excluded folders (`content/globals/collections_settings.yaml`, `public/assets/marker.png`) and favicons listed before `statamic/public/*` were still ignored.
- `README.md`: the WordPress script link pointed to `docs/README-new-wp-sage.md`, renamed to `docs/AUTOMATED-SAGE-DOCKER-SETUP.md` in 0.6.5.

### Removed

- `nginx.statamic.example`, replaced by `nginx.statamic.staging`.

## [0.7.2] - 2026-12-03

### Fixed – NGINX external DNS dependency

- Resolved the production hostname at request time (`resolver` + variable in `proxy_pass`) instead of at NGINX startup, so a DNS failure for the live site can no longer block NGINX from starting or reloading and take down the other websites on the server.
- Added explicit DNS resolvers and connection/read timeouts (5s/15s) to the remote media fallback.
- Kept the existing behaviour of loading media files from the production website when they're not available locally.
- Staging configs: `__DOMAIN__` (`server_name` / `ServerName`, certbot) now uses the staging domain instead of the production domain.

### Added

- `nginx.conf.staging`: optional media offload block (commented out), matching the Apache one: serves `/wp-content/uploads/` from disk and falls back to the live site. HTTPS by default, with SNI (`proxy_ssl_server_name on`).
- `apache.conf.staging`: 5s/15s timeouts for the media fallback (`<Proxy>` + `ProxySet`), so a slow live site doesn't hold workers for `ProxyTimeout` (300s).
- `new-wp-sage.sh`: new **Staging domain** question (`STAGING_DOMAIN`, default `beta.<slug>.tm-studio.co.uk`, set by `DEFAULT_STAGING_SUFFIX`). It must differ from the production domain.

### Changed

- `new-wp-sage.sh`: `__LIVE_DOMAIN__` is now filled in from `PROD_DOMAIN`, so enabling the media offload only means uncommenting the block.
- `PROD_DOMAIN` is now clearly the production (live) domain: question text and docs examples now use `productiondomain.com`.
- `apache.conf.staging`: moved the `SSLProxyEngine` comment onto its own line.
- Docs: new "Media offload (optional)" section, plus `<staging-domain>` in the certbot, curl and server `.env` steps.

## [0.7.1] - 2026-11-16

### Added

- SAGE documentation

## [0.7.0] - 2026-11-16

### Added
- `docker-compose.wordpress.yml`: shared `x-wp-env` block, so `wordpress` and `wpcli` always get the same environment (`wpcli` now also gets `APP_ENV` and `ACF_PRO_LICENSE`).
- `docker-compose.wordpress.yml`: MySQL healthcheck now also gates `phpmyadmin` and `wpcli`; the root password is read inside the container instead of being written into the config.
- `new-wp-sage.sh`: asks whether to use the low-memory MySQL settings (default: yes) and writes `./mysql.cnf` (the contents of `mysql-lowmem.cnf`, or an empty `[mysqld]` = MySQL defaults).
- `new-wp-sage.sh`: checks that `wp-config.php`, `uploads.ini`, `Caddyfile` and `mysql.cnf` exist as files before starting Docker.
- `nginx.conf.staging` and `apache.conf.staging`: block hidden files and folders (`.git`, `.env`, `.htaccess`…) with a 404, except `.well-known` (Let's Encrypt).

### Changed
- Renamed `.env.example` to `env.wordpress`. `new-wp-sage.sh` copies it into new projects and creates `.env` from it.
- `env.wordpress`: values derived from `PROJECT_NAME`, the ports and the theme name (`MYSQL_DATABASE`, `WORDPRESS_HOME`, `CADDY_HOSTNAME`, `VITE_PATH`) instead of being repeated.
- `docker-compose.wordpress.yml`: the Compose project, container names (`<project>_mysql`, `_wordpress`, `_phpmyadmin`, `_caddy`, `_node`) and volumes come from `PROJECT_NAME`; the database host is fixed as `mysql:3306`.
- `docker-compose.wordpress.yml`: `wpcli` moved to the `tools` profile, next to `composer` (`docker compose run --rm wpcli …` starts it on demand).
- `docker-compose.wordpress.yml`: single-file mounts (`wp-config.php`, `uploads.ini`, `Caddyfile`, `mysql.cnf`) use the long bind syntax, so Docker refuses to start if a file is missing instead of creating an empty folder.
- `apache.conf.staging`: `/logs/` now returns 404 (was 403), the same as `nginx.conf.staging`. The `Require all denied` rule stays as a fallback.
- `new-wp-sage.sh`: the MySQL readiness check uses the values inside the container, so it works with `${...}` values in `.env`.
- `mysql-lowmem.cnf`: generic comments, and a warning about `max_connections = 40` on servers with real traffic.
- `docs/AUTOMATED-SAGE-DOCKER-SETUP.md`: updated for all of the above, with a new "MySQL settings (`mysql.cnf`)" section, the low-memory question, derived `.env` values (`docker compose config --environment` to see them), the `x-wp-env` block in the ACF and salts sections, the 404 rules for `/logs/` and hidden files, and two new troubleshooting rows.

### Removed
- `env.wordpress`: `MYSQL_HOST`, `MYSQL_CONTAINER`, `WORDPRESS_CONTAINER`, `PHPMYADMIN_CONTAINER`, `WPCLI_CONTAINER`, `CADDY_CONTAINER`, `NODE_CONTAINER` (now derived in `docker-compose.wordpress.yml`) and the commented `SAGE_*` lines.

### Fixed
- `mysql-lowmem.cnf` ended up as an empty folder in new projects: the script never copied it, so Docker created a folder at the mount path and MySQL silently ran with its default settings.
- `nginx.conf.staging`: phpMyAdmin's basic-auth file pointed to `/data/webs/__PROJECT__/` instead of `/srv/docker/__PROJECT__/` (as in `apache.conf.staging`).

## [0.6.8] - 2026-11-06

### Changed
- `.gitignore.example`: the theme folder is now the `__THEME__` placeholder (it was hardcoded as `codigo`). `new-wp-sage.sh` replaces it with the theme name.
- Renamed `.gitignore.example` to `gitignore.wordpress.example`, so other project types (e.g. Statamic) can have their own. `new-wp-sage.sh` copies it into new projects as `.gitignore`.

## [0.6.7]- 2026-11-06

### Added
- `new-wp-sage.sh`: generates unique WordPress salts for each project in `.env`, and warns if `docker-compose.yml` doesn't pass them to WordPress.
- `docs/AUTOMATED-SAGE-DOCKER-SETUP.md`: "WordPress salts" section (template changes and generating salts for the server) and "The server's `.env`" (`COMPOSE_PROFILES`, `WORDPRESS_DEBUG`, `APP_ENV`, `WORDPRESS_HOME`, salts, and starting the stack with `docker-compose.remote.yml`).

### Changed
- `new-wp-sage.sh`: no staging-port questions. The Nginx and Apache configs use `WORDPRESS_SSL_PORT` and `PHPMYADMIN_PORT`, matching `docker-compose.remote.yml`.

## [0.6.6]- 2026-11-06

### Changed
- `nginx.conf.staging` and `apache.conf.staging` are now templates (`__PROJECT__`, `__DOMAIN__`, `__APP_PORT__`, `__PMA_PORT__`). `new-wp-sage.sh` fills them in and asks for the two staging ports.
- `apache.conf.staging`: blocks `/logs/`, removes the duplicate `/pma/` proxy rules, and moves the optional media offload block before the catch-all `ProxyPass /`.
- `docs/AUTOMATED-SAGE-DOCKER-SETUP.md`: new "Staging server (Nginx or Apache)" section.

## [0.6.5]- 2026-11-06

### Added
- `new-wp-sage.sh`: optional ACF PRO install through ACF's official Composer repository (licence key asked with hidden input and stored only in `.env`). The plugin is activated with WP-CLI, and the licence activates automatically through `ACF_PRO_LICENSE`.
- `docs/AUTOMATED-SAGE-DOCKER-SETUP.md`: "ACF PRO licence" section (template changes for `docker-compose.wordpress.yml`, `wp-config.php.example` and `.env.example`), manual install steps and troubleshooting.


### Changed
- Renamed `docs/README-new-wp-sage.md` to `docs/AUTOMATED-SAGE-DOCKER-SETUP.md`, and linked it from `docs/SAGE.md`.


## [0.6.4]- 2026-11-06

### Changed
- `docs/ALPINE.md`: updated for Sage 11 + Vite. Fixed the Barba re-initialisation (uses `barba.hooks`), the Focus and Intersect examples, and the stack list. Added `x-cloak`, automatic registration of components in `resources/js/alpine/`, tips for Alpine with Blade, and accessibility attributes in the examples.
- `docs/SAGE.md`: Alpine.js section with a quick setup and a link to `docs/ALPINE.md`.
- `new-wp-sage.sh`: also copies `docs/ALPINE.md` into new projects.

## [0.6.3]- 2026-11-06

### Changed
- `docs/PostCSS.md`: rewritten for Sage 11 + Tailwind 4. No `postcss.config.js` or extra packages needed; custom CSS imported in `app.css` inside cascade layers; standard CSS nesting; migration checklist and troubleshooting.
- `docs/SAGE.md`: new "Custom CSS (PostCSS)" section linking to `docs/PostCSS.md`.
- `new-wp-sage.sh`: also copies `docs/PostCSS.md` into new projects.

## [0.6.2]- 2026-11-06

### Changed
- `new-wp-sage.sh`: copies `docs/SAGE.md` into new projects and replaces Sage's default `vite.config.js` with the template's custom one after installing Sage. Both are checked before the script starts.
- `docs/README-new-wp-sage.md`: documents both files and their manual copy steps.

## [0.6.1]- 2026-11-06

### Changed
- `SAGE.md`: all Composer, npm and WP-CLI commands run through Docker. Added the Vite environment variables and the new `vite.config.js` (no Vue). Fonts and colours are configured in CSS for Tailwind 4 (`@theme`), with no JS config. Added a Tailwind 3 → 4 table and Alpine.js (planned).

## [0.6.0]- 2026-11-06

### Added
- `new-wp-sage.sh`: interactive script that creates a new local WordPress + Sage project on Docker from the `default` template.
  - Asks for project slug, site title, theme name, ports, MySQL passwords, production domain, WordPress admin details, Sage version and GitHub repository.
  - Suggests the next free ports from existing projects in `~/Dockers` (SSL +1, phpMyAdmin = SSL + 100, Node = SSL − 3200) and warns if a port is busy.
  - Generates passwords when left blank. Passwords are written to `.env` in single quotes so characters like `$`, `&` and `%` work.
  - Creates the mkcert certificates, copies the template files and writes `.env` (slug, theme, ports, passwords, `CADDY_PRODUCTION_DOMAIN`).
  - Starts the Docker stack and waits until MySQL accepts the WordPress user.
  - Optionally installs WordPress with WP-CLI and sets "Discourage search engines".
  - Installs Sage as the theme (removes its developer files), runs Composer and activates the theme.
  - Optionally connects the project to GitHub and pushes, keeping files already in the remote (e.g. LICENSE). Stops and asks before committing if `.env` or the certificate key isn't ignored by `.gitignore`.
  - Optionally starts the Node dev server at the end.
  - Every question can be answered in advance with an environment variable (e.g. `PROJECT=foo ./new-wp-sage.sh`).
- `README-new-wp-sage.md`: documentation for the script (requirements, questions, steps, defaults, troubleshooting), plus the full manual installation guide.

### Security
- No passwords or tokens are stored in the script. The GitHub instructions use SSH or `gh auth` instead of access tokens in URLs.

## [0.5.1] - 2026-07-28

### Updated

- [Services](https://app.asana.com/1/1198727466849836/project/1215042979527993/task/1216846847329163) - Add padding to the top and bottom of services section


## [0.5.0] - 2026-07-28

### Updated

- Docker files

## [0.3.5] - 2026-07-27

### Updated

- July 2026 Updates

## [0.3.4] - 2026-06-18

### Updated

- [Header | Small logo](https://app.asana.com/1/1198727466849836/project/1215042979527993/task/1215794859420147)

- [Top menu font to Bold instead of Light](https://app.asana.com/1/1198727466849836/project/1215042979527993/task/1215794859420145)



## [0.3.3] - 2026-06-18

### Updated

- [Footer Leading](https://app.asana.com/1/1198727466849836/project/1215042979527993/task/1215794859420155)


## [0.3.2] - 2026-06-18

### Updated

- [Mobile version](https://app.asana.com/1/1198727466849836/project/1215042979527993/task/1215794859420158)


## [0.3.1] - 2026-06-17

### Updated


- [Header | Small logo](https://app.asana.com/1/1198727466849836/project/1215042979527993/task/1215794859420147)


## [0.3.0] - 2026-06-17

### Added

- [Header | Dark layer over the image](https://app.asana.com/1/1198727466849836/project/1215042979527993/task/1215794859420141)

## [0.2.2] - 2026-06-16

### Added

- General page & title


## [0.2.1] - 2026-06-16

### Added

- Responsive layout


## [0.2.0] - 2026-06-15

### Added

- Staging


## [0.1.5] - 2026-06-15

### Added

- Grid

## [0.1.4] - 2026-06-15

### Added

- Footer

## [0.1.3] - 2026-06-15

### Added

- Header

## [0.1.2] - 2026-06-15

### Added

- SAGE ACF Composer

## [0.1.1] - 2026-06-12

### Added

 - Font sizes
 - PostCSS files

## [0.1.0] - 2026-06-11

### Added

 - Colour palette
 - Font family

## [0.0.10] - 2026-03-08

### Added

- APP_ENV variable to the project to differentiate between local, development and production environments
- docker-compose.override.yml.example
- wp-config.php.example 

### Updated

- wp-config.php file updated to use the new APP_ENV variable


## [0.0.9] - 2026-03-08

### Added

- SAGE Tools
  - ACF Composer
  - Sage Directives

## [0.0.8] - 2026-03-08

### Added

- Primary Menu


## [0.0.7] - 2026-03-08

### Added

- AlpineJS


## [0.0.6] - 2026-03-07

### Added

- PostCSS


## [0.0.5] - 2026-03-06

### Added

Added Gutenberg customisation for the block editor, including:
 - block styles
 - block variations
 - editor filters

## [0.0.4] - 2026-03-04

### Added

- Node added to Docker
  - To make **Sage (Vite) development work inside Docker with HTTPS**, we introduced a dedicated **Node service** and updated the **Caddy reverse proxy**.

## [0.0.3] - 2026-03-02

### Added

- Vite config

## [0.0.2] - 2026-03-02

### Added

- Fonts and colours 

## [0.0.1] - 2026-03-02

### Added

- First Push


