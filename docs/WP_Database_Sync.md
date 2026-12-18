# WP Database Sync

A reusable, interactive Python CLI utility for copying a production WordPress database to a local Docker Compose development environment over SSH.

## 1. Purpose

Refresh a local WordPress database from production without manually exporting, downloading, importing and replacing URLs. The utility supports production installations running either directly on a server or inside Docker Compose. Each project has its own INI configuration; the Python script remains unchanged.

This is a standalone developer utility, not a WordPress plugin installed in `wp-content/plugins`. It synchronises databases only, not uploads, themes, plugins, configuration files or Docker volumes. It is not a deployment tool and does not push local data to production.

## 2. Requirements

- Python 3.8+ (standard library only; no pip dependencies).
- SSH client and working access to the production server.
- WP-CLI and compatible MySQL/MariaDB client tools in the relevant environments.
- Docker with Docker Compose on the local machine; a running local database service and a configured WP-CLI service.
- A valid WordPress configuration on each side, with sufficient database permissions for export on production and export/reset/import/check locally.
- Enough local disk space for both compressed backups and the imported database.

The local WP-CLI command must support non-interactive standard input/output. Test this before using the utility. The current script expects a Docker Compose command locally.

## 3. Recommended directory structure

```text
~/Scripts/wp-db-sync/
├── README.md
├── wp_db_sync.py
├── .gitignore
├── projects/
│   ├── example.ini          # Commented reusable template
│   └── another-project.ini
└── backups/
    └── my-project/
        ├── <timestamp>-production.sql.gz
        └── <timestamp>-local-before.sql.gz
```

Keep the utility outside individual website repositories if you want to share it across projects. The `backups` directory is created automatically next to the script. Its project subdirectory is based on the INI filename without its extension.

## 4. Installation

Place the supplied Python script and `projects/example.ini` template in the directory above. Copy the template and edit the new configuration before running the utility:

```bash
cd ~/Scripts/wp-db-sync
python3 wp_db_sync.py --help
cp projects/example.ini projects/my-project.ini
nano projects/my-project.ini
python3 wp_db_sync.py projects/my-project.ini
```

Alternatively, make the script executable:

```bash
chmod +x wp_db_sync.py
./wp_db_sync.py projects/my-project.ini
```

No virtual environment or package installation is required.

## 5. Project configuration

Create a separate INI file for each website by copying `projects/example.ini`. Keep the original template unchanged in version control. The supplied template contains placeholder values and comments explaining every setting:

```ini
# ============================================================
# WP Database Sync - Example project configuration
# ============================================================
# Copy this file to projects/my-project.ini and update the values.
# Run: python3 wp_db_sync.py projects/my-project.ini
# Lines starting with # are comments.

[production]

# Public URL of the production WordPress website.
url = https://example.com/

# SSH alias defined in ~/.ssh/config, or user@hostname.
# Test the connection first: ssh my-production-server
ssh_host = my-production-server

# Absolute path to the remote project directory.
# For non-Docker projects, use the WordPress installation directory.
# For Docker projects, use the directory from which Docker Compose runs.
project_dir = /path/to/production/project

# Whether production runs in Docker: yes or no.
# This is the default answer to the interactive Docker question.
docker = no

# WP-CLI command used when production does not run in Docker.
# Adjust if WP-CLI requires a custom executable or additional arguments.
wp_command = wp

# WP-CLI command used when production runs in Docker.
# Replace wpcli with the appropriate Docker Compose service name.
# -T disables pseudo-terminal allocation for database streaming.
docker_wp_command = docker compose run --rm -T wpcli


# Optional arguments passed to WP-CLI database subcommands.
# Leave empty by default. Only use flags supported by the relevant client.
# Never put database-only flags such as --skip-ssl in wp_command.
db_args =

# Command-specific overrides: uncomment to replace db_args for that command.
# An explicitly empty override disables inherited arguments.
# db_check_args =
# db_export_args =
# db_import_args =
# db_reset_args =
# db_query_args =

[local]

# Local website URL, without a port.
# The script asks whether to replace production URLs with this URL.
url = https://my-project.localhost

# Local web server port (not the database port).
# Used only if you choose to include the port in URL replacement.
port = 8443

# Path to the local Docker Compose project directory.
# The ~ character represents your local home directory.
project_dir = ~/Dockers/my-project

# WP-CLI command for the local Docker environment.
# Replace wpcli with the appropriate Docker Compose service name.
# IMPORTANT: verify that this command connects ONLY to a local database.
wp_command = docker compose run --rm -T wpcli

# Optional arguments passed to WP-CLI database subcommands.
# Leave empty by default. Only use flags supported by the relevant client.
# Never put database-only flags such as --skip-ssl in wp_command.
db_args =

# Command-specific overrides: uncomment to replace db_args for that command.
# An explicitly empty override disables inherited arguments.
# db_check_args =
# db_export_args =
# db_import_args =
# db_reset_args =
# db_query_args =

# Local compatibility recipe (tested with MariaDB client 11.8.9 / MySQL 8.0.36).
# If needed, REPLACE the corresponding settings above; do not add duplicate keys.
# UID/GID 33:33 is commonly www-data; verify it suits your project.
# wp_command = docker compose run --rm -T -u 33:33 wpcli
# db_args =
# db_check_args = --skip-ssl
# db_export_args = --skip-ssl
# db_query_args = --skip-ssl
# db_reset_args =
# db_import_args =
# This disables TLS for selected commands: isolated local databases ONLY.
# Test check, export and query before syncing; test reset/import on a disposable DB.
# Never use --skip-ssl as a global WP-CLI option or apply it to production.
```

| Setting | Description |
| --- | --- |
| `production.url` | Production HTTP(S) origin. A trailing slash is optional. |
| `production.ssh_host` | SSH alias or host, not a full `ssh` command. |
| `production.project_dir` | Absolute remote directory from which WP-CLI or Docker Compose should run. |
| `production.docker` | Default answer to the production Docker prompt (`yes` or `no`). |
| `production.wp_command` | Command for a non-Docker WordPress installation. |
| `production.docker_wp_command` | Command for a Docker-based production installation. |
| `local.url` | Local HTTP(S) origin without a port. |
| `local.port` | Port optionally appended during URL replacement. |
| `local.project_dir` | Local Docker Compose project directory; `~` is expanded. |
| `local.wp_command` | Local WP-CLI command, beginning with `docker compose`. |

Use distinct production and local hostnames. The script expects origins, not URLs with subdirectory paths, queries or fragments. The service name `wpcli` is only an example and may be changed to suit your Compose setup.

### Optional database client arguments

Both sections accept `db_args` and `db_<command>_args` for `check`, `export`, `import`, `reset` and `query`. Command-specific values replace (not append to) the general value. An explicit empty value disables inheritance; omitted values inherit. Arguments are parsed with `shlex.split`, not executed as shell code. Existing INI files need no changes. Only production export is used remotely; the current workflow does not invoke `db query`. Local backup, reset, import, checks and recovery all use the same argument builder. Non-database commands are unchanged. Use trusted configuration files and client-compatible flags only; do not override database connection targets.

### SSH configuration

Use an existing alias in `~/.ssh/config`, for example:

```sshconfig
Host my-production-server
    HostName server.example.com
    User deploy
    Port 22
    IdentityFile ~/.ssh/id_ed25519
```

Verify access with `ssh my-production-server`. The utility uses SSH without allocating a remote TTY (`ssh -T`). Database credentials are obtained by WP-CLI from the WordPress configuration; do not put passwords or private keys in the INI file.

## 6. Interactive workflow

1. Load and validate the INI configuration.
2. Ask whether production runs in Docker, using the configured default.
3. Ask whether to replace production URLs (default: no).
4. If replacement is enabled, ask whether to include the local port (default: yes).
5. Display the source, local project directory and replacement choice.
6. Check the local database and display its configured host and name.
7. Ask for explicit confirmation before downloading and overwriting the local database (default: no).
8. Stream the production SQL export through SSH and compress it locally.
9. Export the existing local database as a recovery backup.
10. Reset the local database and import the production backup.
11. Check the imported database, optionally replace URLs and check the database again.
12. Display the backup paths and completion summary.

If import or replacement fails, the script offers to restore the previous local backup. Production is never intentionally reset, imported into or search-replaced.

## 7. Database commands

### Production without Docker

Executed over SSH from the configured remote directory:

```bash
wp db export - --quiet --add-drop-table
```

### Production with Docker

```bash
docker compose run --rm -T wpcli db export - --quiet --add-drop-table
```

The SQL stream is compressed with Python's gzip module on the local machine. No temporary production SQL file is required. SSH and export failures prevent the local reset from starting. The export is first written to a partial file and renamed after a successful process exit and a basic non-empty check.

### Local backup, reset and import

Equivalent commands (the script handles gzip streaming itself):

```bash
docker compose run --rm -T wpcli db export - --quiet --add-drop-table | gzip > local-before.sql.gz

docker compose run --rm -T wpcli db reset --yes

gunzip -c production.sql.gz | docker compose run --rm -T wpcli db import -

docker compose run --rm -T wpcli db check
```

Run local commands from the local Compose project directory. Resetting removes local-only tables too, rather than leaving stale data behind. The database must be dedicated to this project: `db reset` drops and recreates the configured database, including tables unrelated to WordPress if present.

## 8. URL replacement

| Replace URLs? | Include port? | Example resulting origin |
| --- | --- | --- |
| No | Not applicable | `https://example.com` (unchanged) |
| Yes | No | `https://my-project.localhost` |
| Yes | Yes | `https://my-project.localhost:8443` |

When enabled, the script uses WP-CLI rather than raw SQL string replacement, so PHP-serialised values are handled correctly.

```bash
docker compose run --rm -T wpcli search-replace \
  'https://example.com' 'https://my-project.localhost:8443' \
  --all-tables-with-prefix --precise --skip-columns=guid \
  --report-changed-only --skip-plugins --skip-themes
```

The trailing slash is removed from the configured origins before replacement. The command targets tables matching the WordPress prefix and skips GUID columns. It does not automatically replace HTTP variants, bare hostnames, escaped JSON URLs or alternative domains. Review those separately if needed. MU plugins can still load despite `--skip-plugins`.

### Keeping production URLs unchanged

Useful for debugging or when an exact copy of production data is preferred. Set local overrides in the local `wp-config.php` (or its environment-specific configuration):

```php
define('WP_HOME', 'https://my-project.localhost:8443');
define('WP_SITEURL', 'https://my-project.localhost:8443');
```

The utility never edits these constants. They override effective WordPress home/site URLs, not all hardcoded links in database content. Existing constants may also override values changed by search-replace. Check both raw database values and effective WordPress URLs when troubleshooting.

## 9. Backups and recovery

Every successful pair of exports creates two timestamped gzip files under `backups/<project>/`:

```text
20261218-131500-123456-production.sql.gz
20261218-131500-123456-local-before.sql.gz
```

The production backup can be reused for another local import. The actual backup directory is printed by the script; use that path if it differs from the example. The local-before backup is the recovery point. If an import or replacement fails or is interrupted, the script prompts to restore the local-before backup (default: yes). Recovery itself can fail, so retain the backup until verification is complete.

For manual recovery, adapt every command below to your configured `wp_command` and command-specific arguments (see troubleshooting). First verify the target is your dedicated local database and test the gzip archive:

```bash
gzip -t /absolute/path/to/local-before.sql.gz
cd ~/Dockers/my-project
docker compose run --rm -T wpcli db reset --yes
gunzip -c /absolute/path/to/local-before.sql.gz | docker compose run --rm -T wpcli db import -
docker compose run --rm -T wpcli db check
```

The utility applies a restrictive umask to newly created backup files/directories. Existing directory permissions are not changed. Backups are retained indefinitely in the current version; manage retention manually. Never commit database dumps to Git. A recommended `.gitignore` is:

```gitignore
# Database backups
backups/
*.partial

# Private project configurations
projects/*.ini
!projects/example.ini

# Python
__pycache__/
*.pyc
.venv/

# macOS
.DS_Store
```

This keeps the commented template available in version control while excluding real project configurations and database dumps. Git ignore rules do not remove files already tracked; review existing tracked files before publishing the repository.

## 10. Safety checklist

Before each run:

- Confirm the local Docker project and database host/name really point to a dedicated local database, not production or a shared database. The script displays these values but cannot independently guarantee isolation.
- Check SSH access and the configured WP-CLI commands.
- Ensure adequate disk space and compatible database versions.
- Stop local workers or other writers during the refresh where appropriate.
- Disable or sandbox outgoing emails, payment gateways, webhooks, cron jobs, analytics and other production integrations in the local environment before loading WordPress.
- Protect production data, including personal information and credentials stored by plugins. Use encrypted storage, appropriate access controls and sanitisation where required.

The current export check confirms successful command completion and non-empty decompressed output, not full SQL validity or full gzip integrity. `wp db check` is a database table check, not an application-level test. The script does not automatically anonymise data, clear caches or enforce network isolation.

## 11. Verification after import

From the local project directory:

```bash
docker compose run --rm -T wpcli db check
docker compose run --rm -T wpcli option get home
docker compose run --rm -T wpcli option get siteurl
docker compose run --rm -T wpcli db query "SELECT DATABASE();"
```

Check the frontend, WordPress admin, media links and representative pages. Confirm that the local table prefix matches the imported database. Clear relevant caches if necessary, and verify that no live integrations are being triggered. Uploads and code must already be available separately.

## 12. Troubleshooting

| Symptom | Checks |
| --- | --- |
| SSH connection fails | Test the alias, authentication and remote permissions. |
| WP-CLI not found remotely | Check the configured command, working directory and non-interactive SSH PATH. |
| Docker service not found | Run `docker compose config --services` in the relevant project directory. |
| Database connection fails | Check service health, credentials, network and WordPress configuration. |
| SQL import fails | Check backup integrity, database privileges, version compatibility, collations, disk space and whether stdout contained non-SQL output. Restore the local backup if necessary. |
| Redirects to production | Check WP_HOME/WP_SITEURL, database options, cached redirects and hardcoded URLs. |
| Missing media or styles | Database sync does not copy files; check uploads, code, assets and caches. |
| Unexpected URLs remain | Review protocol variants, escaped URLs, other domains and tables outside the WordPress prefix. |

### MariaDB client TLS certificate verification failure

A real synchronisation succeeded with MariaDB client 11.8.9 and MySQL server 8.0.36 using the following local-only configuration. No Docker image or Compose changes were required.

Typical symptoms:

- `mariadb-check: Got error: 2026: TLS/SSL error: Certificate verification failure: The certificate is NOT trusted.`
- `WARNING: option --ssl-verify-server-cert is disabled, because of an insecure passwordless login.` This is a warning, not necessarily a failed export; check the exit status.
- `Error: Parameter errors: unknown --skip-ssl-verify-server-cert parameter` when a database subcommand does not support the flag.
- `Error: Parameter errors: unknown --skip-ssl parameter` during `config get DB_HOST` when a database-only flag was placed in `wp_command`.

#### Confirmed local compatibility configuration

Replace the corresponding settings in the existing `[local]` section (do not duplicate keys):

```ini
[local]
wp_command = docker compose run --rm -T -u 33:33 wpcli
db_args =
db_check_args = --skip-ssl
db_export_args = --skip-ssl
db_query_args = --skip-ssl
db_reset_args =
db_import_args =
```

Keep the other local settings unchanged. UID/GID 33:33 is commonly `www-data`; verify the correct user for your image. Changing the user alone did not fix the TLS error. `--allow-root` was not needed in the successful configuration. Do not put `--skip-ssl` or `--skip-ssl-verify-server-cert` in `wp_command`, and avoid setting them in general `db_args`: reset/import and non-database commands may reject them. An explicitly empty override suppresses inherited arguments. The script does not use `db query` internally, but supports its argument setting.

`--skip-ssl` disables TLS for the selected client operations. Use only for an isolated, trusted local database; keep production certificate verification enabled. The generic template leaves all workarounds disabled by default. Other client versions may need different flags or trusted certificates.

#### Non-destructive preflight for a new project

Run from the local Compose project directory. First try the normal commands without TLS flags; if needed, test the exact compatibility commands below (adjust the service and user to your project):

```bash
docker compose run --rm -T -u 33:33 wpcli config get DB_HOST
docker compose run --rm -T -u 33:33 wpcli config get DB_NAME
docker compose run --rm -T -u 33:33 wpcli db check --skip-ssl
docker compose run --rm -T -u 33:33 wpcli db query 'SELECT VERSION();' --skip-ssl
docker compose run --rm -T -u 33:33 wpcli db export - --quiet --add-drop-table --skip-ssl > /dev/null
echo $?
```

Verify the host and database name are local, the check succeeds and the export exits with status 0. Check client version with `docker compose run --rm -T --entrypoint mariadb wpcli --version` if available. The alternative `--skip-ssl-verify-server-cert` worked for check/export/query in the tested environment but was rejected by a later operation when applied globally. Test reset/import and recovery only against a disposable database before using a new environment; the preflight does not prove destructive command compatibility.

#### If synchronisation fails

A failure during `config get` or the initial check occurs before reset. A failure after the recovery backup is created may leave the database reset or partially imported. Keep the original backup, inspect `SHOW TABLES;` using the working query flags, and verify the archive with `gzip -t /path/to/local-before.sql.gz`. Do not blindly rerun or reset. Restore the verified original backup if necessary, using the configured local command and per-command flags (including the check flag). Never apply TLS workarounds to production automatically.

## 13. Implementation notes

The Python script uses `argparse`, `configparser`, `subprocess`, `gzip`, `pathlib`, `shlex`, `datetime`, `urllib.parse` and other standard-library modules.

- `ask()` handles yes/no prompts and defaults.
- `run()` executes commands and raises on non-zero exit status.
- `export()` streams SQL into a gzip backup, using a temporary partial file.
- `get_db_args()` resolves per-command overrides and `build_db_command()` constructs database commands.
- `restore()` resets the local database, streams decompressed SQL into WP-CLI and checks the database.
- `main()` reads configuration, validates origins and commands, orchestrates the workflow and offers recovery.

Local commands are executed as argument lists without a shell. Remote command arguments and the remote directory are shell-quoted. The remote operation is an export only. The utility requires trusted configuration files.

## 14. Current status and testing

The Python syntax, CLI handling and configurable argument construction were previously checked. On 18 December 2026, a real end-to-end synchronisation succeeded from a non-Docker production server to local Docker using the compatibility configuration above. Production export, local backup, reset, import and final database check completed successfully, and both backup paths were reported. Optional URL replacement, recovery restoration and Docker-based production export remain independently unverified. Test each new environment before regular use.

Suggested acceptance tests:

- Non-Docker and Docker production exports.
- URL replacement disabled, enabled without port, and enabled with port.
- Cancellation before overwrite; failed SSH/export leaves local database untouched.
- Failed local backup prevents reset; failed import/replacement offers recovery.
- Recovery restores representative local-only data.
- Serialised WordPress data remains valid after replacement.
- Large database streaming, interrupted transfers and insufficient disk space.
- Effective URL overrides, local table prefix and application behaviour after import.

## 15. Potential future improvements

These are proposals, not implemented features:

- Dry-run and export-only modes; import an existing backup without reconnecting to production.
- Stronger local-target safeguards, database identity verification and typed destructive confirmation.
- Full gzip integrity validation before reset, checksums and SQL stream validation.
- Configurable backup retention, encryption and backup location.
- Structured logging and automated tests using disposable Docker databases.
- Optional data sanitisation, cache clearing and environment-specific post-import hooks.
- Configurable URL replacement mappings, including alternate protocols and domains.
- Project selection menu and configuration validation improvements.
- Support for non-Docker local environments and other CMS/frameworks (e.g. Statamic or Laravel) through separate database adapters.

Keep the initial implementation focused on WordPress and local Docker Compose. Add other platforms only after the core workflow is tested reliably.
