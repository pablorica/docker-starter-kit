# Change Log
All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](http://keepachangelog.com/)
and this project adheres to [Semantic Versioning](http://semver.org/).


---

## [1.2.0] - 2026-12-11

### Added
 - Statamic 4 support (`statamic/cms` `^4.0 || ^5.0 || ^6.0`, PHP `^8.0`). Tested on Statamic 4.58: top bar, logo and icons recoloured, badge and tab title.
 - README: installing on older sites when Composer blocks packages with security advisories (`--no-blocking`, or `--no-security-blocking` on Composer 2.9).

## [1.1.0] - 2026-12-11

### Added
 - Local environment: green top bar (`#2e7d32`), "● LOCAL" badge (`#7ed38a` on `#0b2e13`) and "[LOCAL]" in the tab title. Detected by `APP_ENV=local`, or by `ENVIRONMENT_COLOURS_LOCAL_URL`. Remove the `local` entry from the published config to keep local machines uncoloured.
 - README: "Checking it's working" (`composer show`, `environment-colours:status` with example output and what each result means, the browser, CP > Addons).

## [1.0.0] - 2026-12-11

### Added
 - Statamic addon version of the Codigo Environment Colours WordPress plugin, for Statamic 5 and 6.
 - Environment detection by the URL the Control Panel is opened on (host, port and path; scheme, trailing slash and host case ignored, as in the plugin), with APP_ENV as a fallback. `detect` setting: `auto`, `url` or `app_env`.
 - Production: red top bar (`#b32d2e`) and a "● LIVE" badge. Staging: gold top bar (`#947000`) and a "● STAGING" badge (`#d5a927` on `#211b0a`), from the plugin's palette.
 - Coloured stripe along the top of every CP page, login screen included.
 - "[LIVE]" / "[STAGING]" in front of the browser tab title.
 - Settings in `.env` (`ENVIRONMENT_COLOURS_*`) or the publishable `config/environment-colours.php`, where more environments can be added.
 - `php please environment-colours:status` shows the settings and what is detected.
 - Unrecognised environments keep the normal Control Panel.
 - README: installing with Docker (`docker compose exec statamic ...`) and on a remote server from the zip (scp, unzip into `addons/codigo/`, composer, `.env`, check; also updating and removing).
 - PUBLISHING.md: steps to publish the addon on Packagist and the Statamic Marketplace.
