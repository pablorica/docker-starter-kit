# Environment Colours for Statamic

A small Statamic addon that makes the current environment obvious in the Control Panel, so nobody edits the live site thinking it is staging. It is the Statamic version of the Codigo Environment Colours WordPress plugin.

[![version](https://img.shields.io/badge/version-1.2.0-blue.svg)](https://semver.org)

| Environment | Top bar | Badge | Tab title |
| --- | --- | --- | --- |
| Production | Red `#b32d2e` | ● LIVE | `[LIVE] …` |
| Staging | Gold `#947000` | ● STAGING | `[STAGING] …` |
| Local | Green `#2e7d32` | ● LOCAL | `[LOCAL] …` |
| Unrecognised | Normal | None | Normal |

A coloured stripe also runs along the top of every CP page, including the login screen.

## Requirements

- Statamic 4, 5 or 6 (tested on 4.58, 5.74 and 6.44)
- PHP 8.0+ (whatever the site's Statamic needs)

## Installation

The addon is not on Packagist. Install it from a git repository or from a folder in the site.

**From a git repository** (e.g. once it is pushed to GitHub). In the site's `composer.json`:

```json
"repositories": [
    { "type": "vcs", "url": "https://github.com/<owner>/statamic-environment-colours" }
]
```

```bash
composer require codigo/statamic-environment-colours
```

**From a folder in the site** (Statamic's convention for local addons):

```bash
mkdir -p addons/codigo
cp -r statamic-environment-colours addons/codigo/
composer config repositories.environment-colours path "addons/codigo/statamic-environment-colours"
composer require codigo/statamic-environment-colours:"*"
```

Commit the `addons/` folder so it is deployed with the site. Laravel finds the addon by itself, nothing to register.

### In Docker

When the site runs in Docker, run Composer and the addon's commands inside the PHP container, not on your computer. Use the **service** name from `docker-compose.yml` (not the `container_name`), e.g. `statamic` in Constructure:

```bash
docker compose exec statamic composer install          # after pulling a site that already requires the addon
docker compose exec statamic composer require codigo/statamic-environment-colours:"*"
docker compose exec statamic php please environment-colours:status
docker compose exec statamic php artisan config:clear   # after changing .env
```

On a server, run them in the folder that holds the server's compose file (or add `-f <file>`).

### On a remote server, from the zip on your computer

Use this for a site that is changed directly on the server. If the site is deployed from git or with a deploy script, add the addon to the project on your computer instead (steps above), commit it and deploy as usual: otherwise the next deploy overwrites the server's `composer.json` and removes the `addons/` folder.

Replace `user@server` with your SSH login and `/path/to/site` with the folder holding the site's `composer.json` and `artisan` (in a Docker project, the folder mounted into the PHP container, e.g. `.../constructure/statamic`).

**1. Upload the zip** (on your computer):

```bash
scp ~/Downloads/statamic-environment-colours-1.0.0.zip user@server:/tmp/
```

Add `-P 2222` if SSH uses another port, or `-i ~/.ssh/key` for a specific key.

**2. Unzip it into the site's `addons/` folder** (on the server):

```bash
ssh user@server
cd /path/to/site
mkdir -p addons/codigo
unzip -o /tmp/statamic-environment-colours-1.0.0.zip -d addons/codigo/
ls addons/codigo/statamic-environment-colours    # composer.json, src, config, ...
rm /tmp/statamic-environment-colours-1.0.0.zip
```

If `unzip` is missing, install it (`sudo apt install unzip`) or use `python3 -m zipfile -e /tmp/statamic-environment-colours-1.0.0.zip addons/codigo/`. If the site's files belong to the web server user, run the commands with `sudo` and fix the owner afterwards, e.g. `sudo chown -R www-data:www-data addons`.

**3. Install it with Composer** (still in `/path/to/site`):

```bash
composer config repositories.environment-colours path "addons/codigo/statamic-environment-colours"
composer require codigo/statamic-environment-colours:"*" --update-no-dev --optimize-autoloader
```

In Docker, run Composer inside the PHP container, from the folder with the server's compose file:

```bash
cd /path/to/project       # folder with docker-compose.yml
docker compose exec statamic composer config repositories.environment-colours path "addons/codigo/statamic-environment-colours"
docker compose exec statamic composer require codigo/statamic-environment-colours:"*" --update-no-dev --optimize-autoloader
```

**4. Set the URLs and check** (add the lines to the server's `.env`, see Configuration below):

```bash
nano .env                                 # ENVIRONMENT_COLOURS_PRODUCTION_URL / _STAGING_URL
php artisan config:clear                  # or config:cache if the site caches its config
php please environment-colours:status
```

(In Docker: `docker compose exec statamic php artisan config:clear` and `docker compose exec statamic php please environment-colours:status`.)

Open the Control Panel and reload: the top bar and badge should show the environment.

**Updating** to a newer zip: repeat steps 1 and 2 (`unzip -o` overwrites the old files), then `composer update codigo/statamic-environment-colours` and `php artisan config:clear`.

**Removing**: `composer remove codigo/statamic-environment-colours`, then `composer config --unset repositories.environment-colours` and `rm -rf addons/codigo/statamic-environment-colours`.

**Keep the project in step:** `composer require` changed the server's `composer.json` and `composer.lock`. Copy those changes, and the `addons/` folder, back into the project's repository, or a later deploy will undo them.

### Older sites: "not loaded, because they are affected by security advisories"

Recent Composer versions (2.9+) refuse to install package versions that have known security advisories. On an older site (e.g. Statamic 4 on Laravel 9), that includes the versions already in its `composer.lock`, so `composer require` fails even though the addon itself is fine.

Install the addon without that check, for this one command, and without `-W` so nothing else is upgraded:

```bash
composer require codigo/statamic-environment-colours:"*" --no-blocking
# Docker:
docker compose exec statamic composer require codigo/statamic-environment-colours:"*" --no-blocking
```

On Composer 2.9, use `--no-security-blocking` instead of `--no-blocking` (`composer --version` shows which one you have). Add `--update-no-dev --optimize-autoloader` on a server. Later `composer install` runs from the lock file are not blocked; later `composer update` runs need the same flag.

To turn the check off for the whole site instead (it is then off for every update, so prefer the flag): `composer config policy.advisories.block false` (Composer 2.10+) or `composer config audit.block-insecure false` (Composer 2.9).

The advisories are real: plan an upgrade of the site's Statamic and Laravel.

## Configuration

Set the site URLs in `.env` on **each** server (the same two lines everywhere is fine):

```dotenv
ENVIRONMENT_COLOURS_PRODUCTION_URL=https://example.com
ENVIRONMENT_COLOURS_STAGING_URL=https://staging.example.com
```

Local machines turn green through `APP_ENV=local` without any setting. `ENVIRONMENT_COLOURS_LOCAL_URL` is there if a local URL needs matching too.

Check it on the server:

```bash
php please environment-colours:status
php please environment-colours:status --url=https://staging.example.com   # try another URL
```

(In Docker: `docker compose exec <service> php please environment-colours:status`.)

If a server's config is cached, run `php artisan config:cache` (or `config:clear`) after changing `.env`.

### How the environment is found

`ENVIRONMENT_COLOURS_DETECT` (default `auto`):

- `auto`: the URL the Control Panel is opened on is compared with the configured URLs. If none matches, `APP_ENV` is used (`production` → production, `staging` → staging, `local` → local).
- `url`: URLs only.
- `app_env`: `APP_ENV` only, no URLs needed.

URLs are compared like the WordPress plugin does: on host, port and path. `http` and `https` count as the same, as do a trailing slash and the host's case. `www.example.com` and `example.com` are different, so list both if the CP opens on both (comma-separated):

```dotenv
ENVIRONMENT_COLOURS_PRODUCTION_URL=https://example.com,https://www.example.com
```

URLs come first because staging servers often run with `APP_ENV=production`.

### Other settings

| `.env` | Default | |
| --- | --- | --- |
| `ENVIRONMENT_COLOURS_ENABLED` | `true` | `false` switches everything off on that server |
| `ENVIRONMENT_COLOURS_HEADER` | `true` | Tint the CP top bar |
| `ENVIRONMENT_COLOURS_STRIPE` | `4` | Height in px of the top stripe, `0` for none |
| `ENVIRONMENT_COLOURS_BADGE` | `true` | Show the badge |
| `ENVIRONMENT_COLOURS_BADGE_POSITION` | `bottom-left` | `bottom-left`, `bottom-right`, `top-left` or `top-right` |
| `ENVIRONMENT_COLOURS_TITLE_PREFIX` | `true` | `[LABEL]` in front of the tab title |

To change labels or colours, drop the green on local machines (remove the `local` entry), or add environments (e.g. `uat`), publish the config:

```bash
php artisan vendor:publish --tag=environment-colours-config
```

and edit `config/environment-colours.php`. Each environment has `url`, `app_env`, `label`, `description` (badge tooltip), `colour` and `colour_text` (top bar), and `accent` and `accent_text` (badge). The first one that matches wins.

## Checking it's working

Run these on the site (local or server). In Docker, put `docker compose exec statamic` in front, e.g. `docker compose exec statamic php please environment-colours:status`.

**1. Composer has installed it:**

```bash
composer show codigo/statamic-environment-colours
```

Good: it prints `name : codigo/statamic-environment-colours`, the version (`versions : * 1.2.0`) and, for a folder install, `path : …/addons/codigo/statamic-environment-colours`. `Package … not found` means it isn't installed: run `composer install` (or the `composer require` from Installation).

**2. Statamic has loaded it, and what it detects:**

```bash
php please environment-colours:status
php please environment-colours:status --url=https://staging.example.com   # as if the CP were opened there
```

Good output:

```text
Enabled:  yes
Detect:   auto
URL:      https://staging.example.com  (staging.example.com)
APP_ENV:  production

+-------------+-----------------------------+------------+---------+---------+
| Environment | URLs                        | APP_ENV    | Label   | Colour  |
+-------------+-----------------------------+------------+---------+---------+
| production  | https://example.com         | production | LIVE    | #b32d2e |
| staging     | https://staging.example.com | staging    | STAGING | #947000 |
| local       | -                           | local      | LOCAL   | #2e7d32 |
+-------------+-----------------------------+------------+---------+---------+
Detected: staging
```

- `Detected:` names the environment the CP will show. Without `--url` it checks `APP_URL`; the browser uses the address the CP is opened on.
- `Detected: unrecognised` means no URL or `APP_ENV` matched: check the URLs in `.env` (`www`, ports, paths) and run `php artisan config:clear`.
- `Command "environment-colours:status" is not defined` means Statamic hasn't loaded the addon: run `php please addons:discover` and `php artisan optimize:clear`.
- `Enabled: no` means `ENVIRONMENT_COLOURS_ENABLED=false` is set.

**3. In the browser:** open the Control Panel and reload. The top bar has the environment's colour, the badge shows in the bottom-left corner, and the tab title starts with `[LIVE]`, `[STAGING]` or `[LOCAL]`. If the terminal says the right environment but the CP doesn't change, clear the browser cache or run `php artisan view:clear`.

**4. In CP > Addons:** the addon is listed on the **Installed** tab, at the bottom under "Unlisted Addons", until it is on the Statamic Marketplace (see [PUBLISHING.md](PUBLISHING.md)).

## How it works

- A view composer on Statamic's CP `<head>` partial (`statamic::partials.head`, used by every CP page and the login screen in Statamic 4, 5 and 6) pushes a `<style>` block and a short script to its `head` stack. No assets to publish or build.
- Statamic 6: the top bar colour comes from the theme variable `--theme-color-global-header-bg`, which the addon overrides (light and dark mode). Statamic 4 and 5: the `.global-header` bar, its logo and icons are recoloured directly.
- The script adds the badge and keeps the tab title prefix when Statamic 6 changes the title between pages.
- The front end of the site is not touched.

## Limitations

- A visual aid only: it does not stop anyone editing production or protect staging.
- A Statamic Pro custom CP theme in Statamic 6 still gets its top bar overridden on recognised environments. Turn that off with `ENVIRONMENT_COLOURS_HEADER=false`.
- Future Statamic versions may rename the top bar; the stripe, badge and title keep working regardless.

## Publishing

To list the addon on the Statamic Marketplace (so the CP shows it as a card with a details page), see [PUBLISHING.md](PUBLISHING.md).

## Changelog

[CHANGELOG.md](CHANGELOG.md)

## License

MIT. Copyright 2026 Pablo Rica.
