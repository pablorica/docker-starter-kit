#!/usr/bin/env bash
#
# new-statamic.sh — scaffold a local Statamic project on Docker, following the
# ~/Dockers/default template workflow. Two modes:
#
#   new   a fresh Statamic site, optionally with the Peak starter kit
#   repo  an existing project cloned from git; our Docker files are kept, the
#         repository's own versions are left for you to compare
#
# Usage:
#   ./new-statamic.sh
#
# Every question shows a default in [brackets]. Any question can be pre-answered
# by exporting its variable, e.g.:
#   PROJECT=tm-studio INSTALL_MODE=new ./new-statamic.sh
#
# Host requirements: docker (compose v2), mkcert (run `mkcert -install` once),
# git, perl, curl. PHP, Composer and Node run inside the containers.

set -Eeuo pipefail

# ---------------------------------------------------------------------------
# Personal defaults — edit once
# ---------------------------------------------------------------------------
DEFAULT_DOCKERS_DIR="$HOME/Dockers"
DEFAULT_CP_NAME="Pablo Rica"
DEFAULT_CP_EMAIL=""            # your Control Panel login email (blank = asked every time)
DEFAULT_GITHUB_ORG="pablorica"
# Staging domain suggested for each project: beta.<slug>.<suffix>
DEFAULT_STAGING_SUFFIX="tm-studio.co.uk"
# Project folder on the staging server: <base>/<slug>
DEFAULT_SERVER_BASE="/data/webs"
STATAMIC_PACKAGE="statamic/statamic"
PEAK_PACKAGE="studio1902/statamic-peak"

# Ports used in env.statamic.example that get replaced per project
TPL_SSL_PORT=8462
TPL_NODE_PORT=5175

# "source in template dir : destination in project dir"
TEMPLATE_FILES=(
  "env.statamic.example:env.statamic.example"
  "docker-compose.statamic.example.yml:docker-compose.yml"
  "docker-compose.statamic.remote.yml:docker-compose.remote.yml"
  "Caddyfile.statamic.example:Caddyfile"
  "gitignore.statamic.example:.gitignore"
  "nginx.statamic.staging:nginx.conf.staging"
  "apache.statamic.staging:apache.conf.staging"
  "docker_statamic:docker"
)
# Copied when present in the template (a warning if not)
OPTIONAL_FILES=(
  "docs/STATAMIC.md:docs/STATAMIC.md"
  "docs/statamic-replace-email-in-content.md:docs/statamic-replace-email-in-content.md"
  "docs/AUTOMATED-STATAMIC-DOCKER-SETUP.md:docs/AUTOMATED-STATAMIC-DOCKER-SETUP.md"
  # Deployment to staging/production (see docs/DEPLOY.md in the project)
  "deploy_statamic.py:deploy.py"
  "deploy.ini.example:deploy.ini.example"
  "docs/DEPLOY_STATAMIC.md:docs/DEPLOY.md"
)
# Vite dev-server settings for Docker: template path, and the file name inside the app
# (copied into the project's statamic/, never overwrites)
TEMPLATE_VITE_DOCKER="statamic/vite.config.docker.mjs"
VITE_DOCKER_FILE="vite.config.docker.mjs"
# statamic/.env fallback for repositories without a .env.example
TEMPLATE_APP_ENV="statamic/env.example"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
if [[ -t 1 ]]; then B=$'\e[1m' G=$'\e[32m' Y=$'\e[33m' R=$'\e[31m' N=$'\e[0m'; else B='' G='' Y='' R='' N=''; fi
step() { printf '\n%s%s==> %s%s\n' "$B" "$G" "$*" "$N"; }
info() { printf '    %s\n' "$*"; }
warn() { printf '%s[!] %s%s\n' "$Y" "$*" "$N" >&2; }
die()  { printf '%s[x] %s%s\n' "$R" "$*" "$N" >&2; exit 1; }
trap 'die "Command failed (line $LINENO): $BASH_COMMAND"' ERR

# ask VAR "Question" [default] [optional]   (skipped if VAR is already set in the environment)
ask() {
  local __v=$1 __q=$2 __d=${3:-} __opt=${4:-} __a
  if [[ -n ${!__v:-} ]]; then info "$__q: ${!__v}"; return; fi
  if ! read -rp "  $__q${__d:+ [$__d]}: " __a && [[ -z $__a && -z $__d && -z $__opt ]]; then
    die "No answer for \"$__q\" (input closed)."
  fi
  printf -v "$__v" '%s' "${__a:-$__d}"
}

# ask_yn VAR "Question" y|n
ask_yn() {
  local __v=$1 __q=$2 __d=${3:-y} __a __hint="y/N"
  [[ $__d == y ]] && __hint="Y/n"
  if [[ -n ${!__v:-} ]]; then return; fi
  read -rp "  $__q [$__hint]: " __a || true
  __a=${__a:-$__d}
  if [[ $__a =~ ^[Yy] ]]; then printf -v "$__v" y; else printf -v "$__v" n; fi
}

gen_pass() { { LC_ALL=C tr -dc 'A-Za-z0-9%^*_+=-' </dev/urandom || true; } | head -c 20; }

# ask_secret VAR "Question"   (blank = generate)
ask_secret() {
  local __v=$1 __q=$2 __a __b
  if [[ -n ${!__v:-} ]]; then return; fi
  while :; do
    read -rsp "  $__q (blank = generate): " __a || true; echo
    if [[ -z $__a ]]; then __a=$(gen_pass); info "Generated: $__a"; break; fi
    if [[ $__a == *"'"* ]]; then warn "Single quotes (') aren't allowed."; continue; fi
    read -rsp "  Repeat: " __b || true; echo
    [[ $__a == "$__b" ]] && break
    warn "They didn't match, try again."
  done
  printf -v "$__v" '%s' "$__a"
}

port_in_use() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

# wait_for "description" timeout_seconds cmd...
wait_for() {
  local desc=$1 timeout=$2; shift 2
  local t=0
  printf '    Waiting for %s' "$desc"
  until "$@" >/dev/null 2>&1; do
    (( t >= timeout )) && { echo " timed out"; return 1; }
    printf '.'; sleep 2; (( t += 2 ))
  done
  echo " ok"
}

# .env editing (perl + env vars, so any character in a value is safe)
env_replace_all()  { FROM=$1 TO=$2 perl -pi -e 's/\Q$ENV{FROM}\E/$ENV{TO}/g' .env; }
env_replace_port() { FROM=$1 TO=$2 perl -pi -e 's/(?<!\d)\Q$ENV{FROM}\E(?!\d)/$ENV{TO}/g' .env; }
# set_env_in FILE KEY VALUE [quote|dquote]   (appends the key if it isn't there)
set_env_in() {
  local f=$1 k=$2 v=$3
  case ${4:-} in quote) v="'$v'";; dquote) v="\"$v\"";; esac
  if grep -q "^$k=" "$f"; then
    K=$k V=$v perl -pi -e 's/^\Q$ENV{K}\E=.*/$ENV{K}=$ENV{V}/' "$f"
  else
    printf '%s=%s\n' "$k" "$v" >> "$f"
  fi
}
set_env() { set_env_in .env "$@"; }
get_env_in() { sed -n "s/^$2=//p" "$1" | tail -n1 | sed -e 's/[[:space:]]#.*$//' -e "s/^['\"]//" -e "s/['\"]\$//"; }
# APP_NAME, APP_ENV, APP_DEBUG and APP_URL come from the root .env (docker-compose.yml passes them
# to the containers, and real environment variables win over statamic/.env). Comment them out in
# statamic/.env, so the root .env is the only place to change them.
APP_KEYS_IN_ROOT="APP_NAME APP_ENV APP_DEBUG APP_URL"
app_env_to_root() {
  local f=statamic/.env k
  [[ -f $f ]] || return 0
  for k in $APP_KEYS_IN_ROOT; do
    K=$k perl -pi -e 's/^(\Q$ENV{K}\E=.*)$/# $1   <- set in the project root .env (docker-compose.yml)/' "$f"
  done
}
# file_replace FILE FROM TO   (literal text)
file_replace() { FROM=$2 TO=$3 perl -pi -e 's/\Q$ENV{FROM}\E/$ENV{TO}/g' "$1"; }

dc() { docker compose "$@"; }
# PHP / Composer / please / artisan in the statamic container, as www-data
# (the PHP-FPM user), so cache and content files stay writable by the site
php_run() { dc exec -T -u www-data statamic "$@"; }
# Same, with a terminal, for commands that ask questions
php_tty() { if [[ -t 0 && -t 1 ]]; then dc exec -u www-data statamic "$@"; else dc exec -T -u www-data statamic "$@"; fi; }
node_run() { dc exec -T node "$@"; }
# The vendor and composer-cache volumes start empty and owned by root: give them to www-data
fix_volumes() { dc exec -T -u root statamic sh -c 'mkdir -p /var/www/html/vendor && chown -R www-data:www-data /var/www/html/vendor /tmp/composer'; }
valid_php() { [[ $1 =~ ^8\.[0-9]$ ]]; }

# composer install for an existing repository. If composer.lock doesn't fit the
# container's PHP version, offer to rebuild with another PHP or update the blockers.
composer_install_repo() {
  local log tries=0 locked fix new_php
  log=$(mktemp)
  while :; do
    if php_run composer install --no-interaction --prefer-dist --no-progress 2>&1 | tee "$log"; then
      rm -f "$log"; return 0
    fi
    if ! grep -qi 'your php version' "$log" || (( ++tries > 3 )); then
      rm -f "$log"; die "composer install failed. See the output above."
    fi
    locked=$(sed -n 's/.* - \([A-Za-z0-9_.-]*\/[A-Za-z0-9_.-]*\) is locked to version.*/\1/p' "$log" | sort -u | tr '\n' ' ')
    warn "The repository's composer.lock doesn't fit PHP $PHP_VERSION (the container's version)."
    info "  1) Rebuild the statamic container with another PHP version (composer.lock stays as it is)."
    info "     Recommended: use the live server's PHP version."
    info "  2) Update only the packages that block PHP $PHP_VERSION (changes composer.lock):"
    info "     ${locked:-(package names not found in the output)}"
    info "  3) Stop"
    fix=''; ask fix "Choose 1, 2 or 3" 1
    case $fix in
      1)
        while :; do
          new_php=''; ask new_php "PHP version (e.g. 8.3, 8.2)" "8.3"
          valid_php "$new_php" && break
          warn "Use a version like 8.3."
        done
        PHP_VERSION=$new_php
        set_env PHP_VERSION "$PHP_VERSION"
        step "Rebuilding the statamic container with PHP $PHP_VERSION"
        dc build --pull statamic
        dc up -d statamic
        wait_for "the statamic container" 90 dc exec -T statamic php -v || die "The statamic container didn't start. Check: docker compose logs statamic"
        fix_volumes
        ;;
      2)
        [[ -n $locked ]] || { rm -f "$log"; die "Couldn't read the package names. Run composer update by hand."; }
        # shellcheck disable=SC2086
        php_run composer update --no-interaction --no-progress --with-all-dependencies $locked \
          || { rm -f "$log"; die "composer update failed. See the output above."; }
        warn "composer.lock changed: review it with git diff before committing."
        ;;
      *)
        rm -f "$log"
        die "Stopped. Set PHP_VERSION in $PROJECT_DIR/.env, run 'docker compose up -d --build statamic', then composer install."
        ;;
    esac
  done
}

# ---------------------------------------------------------------------------
# Pre-flight
# ---------------------------------------------------------------------------
for cmd in docker git mkcert perl curl; do
  command -v "$cmd" >/dev/null || die "'$cmd' is not installed."
done
docker compose version >/dev/null 2>&1 || die "Docker Compose v2 ('docker compose') is required."
docker info >/dev/null 2>&1 || die "Docker isn't running."
if [[ $(uname -s) != Darwin ]]; then
  warn "Not macOS: on Linux, files the containers write in ./statamic may belong to www-data/root."
  warn "See 'Linux file permissions' in AUTOMATED-STATAMIC-DOCKER-SETUP.md if PHP can't write."
fi

# ---------------------------------------------------------------------------
# Questions
# ---------------------------------------------------------------------------
step "Project configuration"
while :; do
  ask PROJECT "New project slug (folder + local domain, e.g. tm-studio)"
  [[ $PROJECT =~ ^[a-z0-9][a-z0-9-]*$ ]] && break
  warn "Use lowercase letters, numbers and hyphens only."; PROJECT=''
done

ask DOCKERS_DIR "Folder where your Docker projects live" "$DEFAULT_DOCKERS_DIR"
DOCKERS_DIR=${DOCKERS_DIR/#\~/$HOME}
while :; do
  ask TEMPLATE_DIR "Template project to copy files from (press Enter for the default)" "$DOCKERS_DIR/default"
  TEMPLATE_DIR=${TEMPLATE_DIR/#\~/$HOME}
  [[ $TEMPLATE_DIR == /* ]] || TEMPLATE_DIR="$DOCKERS_DIR/$TEMPLATE_DIR"
  [[ -d $TEMPLATE_DIR ]] && break
  warn "Template folder not found: $TEMPLATE_DIR"; TEMPLATE_DIR=''
done

while :; do
  ask INSTALL_MODE "New Statamic site, or an existing repository? (new/repo)" "new"
  [[ $INSTALL_MODE == new || $INSTALL_MODE == repo ]] && break
  warn "Answer new or repo."; INSTALL_MODE=''
done
if [[ $INSTALL_MODE == repo ]]; then
  while :; do
    ask STATAMIC_REPO "Repository URL (SSH recommended, e.g. git@github.com:$DEFAULT_GITHUB_ORG/$PROJECT.git)"
    [[ -n $STATAMIC_REPO ]] && break
    warn "Required."
  done
  ask REPO_BRANCH "Branch (blank = the repository's default)" "" optional
fi

while :; do
  ask SITE_TITLE "Site name (APP_NAME)" "$PROJECT"
  [[ $SITE_TITLE != *"'"* ]] && break
  warn "Single quotes (') aren't allowed."; SITE_TITLE=''
done

# Suggest the next SSL port after the highest one used by any project (Statamic and
# WordPress projects share the same range). Inline comments are stripped first.
env_ports() { grep -hsE "$1" "$DOCKERS_DIR"/*/.env 2>/dev/null | cut -d= -f2 | sed 's/#.*//' | tr -dc '0-9\n' | awk '$1 >= 1 && $1 <= 65535' | sort -n -u || true; }
USED_PORTS=$(env_ports '^[A-Z_]*PORT=')
last_ssl=$(env_ports '^(STATAMIC|WORDPRESS)_SSL_PORT=' | tail -n1)
sug_ssl=$(( ${last_ssl:-$TPL_SSL_PORT} + 1 ))
ask SSL_PORT  "HTTPS port (STATAMIC_SSL_PORT; PHP-FPM port on the server)" "$sug_ssl"
ask NODE_PORT "Node/Vite port (NODE_PORT)" "$(( SSL_PORT - 3200 ))"
for p in "$SSL_PORT" "$NODE_PORT"; do
  if ! [[ $p =~ ^[0-9]+$ ]] || (( p < 1 || p > 65535 )); then die "Invalid port: $p"; fi
  port_in_use "$p" && warn "Port $p looks busy on this machine."
  grep -qx "$p" <<<"$USED_PORTS" && warn "Port $p is already set in another project's .env."
done
[[ $SSL_PORT != "$NODE_PORT" ]] || die "The HTTPS and Node ports must be different."

while :; do
  ask STAGING_DOMAIN "Staging domain (Nginx/Apache staging configs)" "beta.$PROJECT.$DEFAULT_STAGING_SUFFIX"
  [[ $STAGING_DOMAIN =~ ^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]] && break
  warn "Enter a domain like beta.$PROJECT.$DEFAULT_STAGING_SUFFIX (no https://)."; STAGING_DOMAIN=''
done
ask SERVER_DIR "Project folder on the staging server" "$DEFAULT_SERVER_BASE/$PROJECT"
SERVER_DIR=${SERVER_DIR%/}

if [[ $INSTALL_MODE == new ]]; then
  ask_yn DO_PEAK "Install the Peak starter kit (studio1902/statamic-peak)?" y
  if [[ $DO_PEAK == y ]]; then
    ask_yn PEAK_INTERACTIVE "Answer Peak's own setup questions yourself? (no = Peak's defaults)" y
  fi
else
  DO_PEAK=n
fi

while :; do
  ask PHP_VERSION "PHP version for the statamic container (existing site: match the live server)" "8.4"
  valid_php "$PHP_VERSION" && break
  warn "Use a version like 8.4 or 8.3."; PHP_VERSION=''
done
if [[ $INSTALL_MODE == new ]] && (( ${PHP_VERSION#8.} < 3 )); then
  warn "Statamic 6 needs PHP 8.3 or newer."
fi

ask_yn CREATE_USER "Create a Control Panel super user?" y
if [[ $CREATE_USER == y ]]; then
  ask CP_NAME "CP user name" "$DEFAULT_CP_NAME"
  while :; do
    ask CP_EMAIL "CP user email" "$DEFAULT_CP_EMAIL"
    [[ $CP_EMAIL =~ ^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$ ]] && break
    warn "Enter a valid email."; CP_EMAIL=''
  done
  ask_secret CP_PASSWORD "CP user password"
fi

if [[ $INSTALL_MODE == new ]]; then
  ask_yn DO_GIT "Push to a new (empty) GitHub repository?" y
  if [[ $DO_GIT == y ]]; then
    ask GITHUB_ORG  "GitHub user/organisation" "$DEFAULT_GITHUB_ORG"
    ask GITHUB_REPO "Repository URL (SSH recommended)" "git@github.com:$GITHUB_ORG/$PROJECT.git"
  fi
else
  DO_GIT=n
fi
ask_yn OPEN_BROWSER "Open the site and the Control Panel in your browser at the end?" y
ask_yn START_VITE "Start the Vite dev server at the end?" y

PROJECT_DIR="$DOCKERS_DIR/$PROJECT"
HOST="$PROJECT.localhost"
SITE_URL="https://$HOST:$SSL_PORT"

# Check template files before touching anything
for pair in "${TEMPLATE_FILES[@]}"; do
  [[ -e "$TEMPLATE_DIR/${pair%%:*}" ]] || die "Missing template file: $TEMPLATE_DIR/${pair%%:*}"
done
[[ -f "$TEMPLATE_DIR/$TEMPLATE_VITE_DOCKER" ]] || die "Missing template file: $TEMPLATE_DIR/$TEMPLATE_VITE_DOCKER"
if [[ -e $PROJECT_DIR ]] && [[ -n $(ls -A "$PROJECT_DIR" 2>/dev/null) ]]; then
  die "$PROJECT_DIR already exists and isn't empty."
fi

if [[ $INSTALL_MODE == new ]]; then
  MODE_LABEL="new site ($( [[ $DO_PEAK == y ]] && echo "Statamic + Peak" || echo "plain Statamic" ))"
else
  MODE_LABEL="existing repository: $STATAMIC_REPO${REPO_BRANCH:+ ($REPO_BRANCH)}"
fi
step "Summary"
cat <<EOF
    Folder        $PROJECT_DIR
    Mode          $MODE_LABEL
    Site          $SITE_URL  ("$SITE_TITLE")
    Control Panel $SITE_URL/cp
    Ports         HTTPS $SSL_PORT · Node $NODE_PORT
    PHP           $PHP_VERSION
    Staging       $STAGING_DOMAIN  ($SERVER_DIR, PHP-FPM on 127.0.0.1:$SSL_PORT)
    CP user       $( [[ $CREATE_USER == y ]] && echo "$CP_NAME <$CP_EMAIL>" || echo "no" )
    GitHub        ${GITHUB_REPO:-no}
EOF
ask_yn GO "Continue?" y
[[ $GO == y ]] || die "Aborted."

# ---------------------------------------------------------------------------
# 1. Folder + SSL certificate
# ---------------------------------------------------------------------------
step "Creating project folder and SSL certificate"
mkdir -p "$PROJECT_DIR/certs"
cd "$PROJECT_DIR"
mkcert -cert-file ./certs/local.pem -key-file ./certs/local-key.pem "$HOST"

# ---------------------------------------------------------------------------
# 2. Copy template files
# ---------------------------------------------------------------------------
step "Copying files from $TEMPLATE_DIR"
for pair in "${TEMPLATE_FILES[@]}"; do
  src=${pair%%:*}; dst=${pair#*:}
  mkdir -p "$(dirname "$dst")"
  cp -R "$TEMPLATE_DIR/$src" "$dst"
  info "$src -> $dst"
done
for pair in "${OPTIONAL_FILES[@]}"; do
  src=${pair%%:*}; dst=${pair#*:}
  if [[ -e "$TEMPLATE_DIR/$src" ]]; then
    mkdir -p "$(dirname "$dst")"; cp -R "$TEMPLATE_DIR/$src" "$dst"; info "$src -> $dst"
  else
    warn "Optional template file not found, skipped: $src"
  fi
done

# ---------------------------------------------------------------------------
# 3. .env (Docker stack)
# ---------------------------------------------------------------------------
step "Creating .env"
cp env.statamic.example .env
env_replace_all  "default" "$PROJECT"   # COMPOSE_PROJECT_NAME, container names, host, logo path
env_replace_port "$TPL_SSL_PORT"  "$SSL_PORT"
env_replace_port "$TPL_NODE_PORT" "$NODE_PORT"
set_env COMPOSE_PROJECT_NAME "$PROJECT"
set_env APP_NAME             "$SITE_TITLE" quote
set_env STATAMIC_HOST        "$HOST"
set_env STATAMIC_SSL_PORT    "$SSL_PORT"
set_env NODE_PORT            "$NODE_PORT"
set_env PHP_VERSION          "$PHP_VERSION"
info "Containers: $(get_env_in .env STATAMIC_CONTAINER), $(get_env_in .env NODE_CONTAINER), $(get_env_in .env CADDY_CONTAINER)"
info "APP_URL inside the containers: $SITE_URL"

# ---------------------------------------------------------------------------
# 4. Staging server configs (Nginx / Apache)
# ---------------------------------------------------------------------------
step "Filling in nginx.conf.staging and apache.conf.staging"
for conf in nginx.conf.staging apache.conf.staging; do
  [[ -f $conf ]] || continue
  file_replace "$conf" "__PROJECT__"    "$PROJECT"
  file_replace "$conf" "__DOMAIN__"     "$STAGING_DOMAIN"
  file_replace "$conf" "__SERVER_DIR__" "$SERVER_DIR"
  file_replace "$conf" "__FPM_PORT__"   "$SSL_PORT"
  left=$(grep -o '__[A-Z_]*__' "$conf" | sort -u | tr '\n' ' ' || true)
  if [[ -n $left ]]; then warn "$conf still has placeholders: $left"
  else info "$conf: $STAGING_DOMAIN -> $SERVER_DIR/statamic/public, PHP-FPM 127.0.0.1:$SSL_PORT"; fi
done

# ---------------------------------------------------------------------------
# 5. Existing repository: clone it without overwriting our Docker files
# ---------------------------------------------------------------------------
REPO_LAYOUT=''
MISSING_INDEX=n
MISSING_CONTENT=n
USER_CREATED=n
if [[ $INSTALL_MODE == repo ]]; then
  step "Cloning $STATAMIC_REPO"
  CLONE_DIR=$(mktemp -d "$DOCKERS_DIR/.$PROJECT-clone.XXXXXX")
  git clone ${REPO_BRANCH:+--branch "$REPO_BRANCH"} "$STATAMIC_REPO" "$CLONE_DIR" \
    || { rm -rf "$CLONE_DIR"; die "Clone failed. Check the URL and your GitHub access (ssh -T git@github.com)."; }

  if [[ -f $CLONE_DIR/statamic/composer.json ]]; then
    # Whole project in the repo (Docker files + statamic/): the repo becomes the project root.
    REPO_LAYOUT=project
    info "Layout: whole project (Docker files + statamic/) — the repository root is the project root."
    mv "$CLONE_DIR/.git" .git
    rm -rf "$CLONE_DIR"
    git reset -q                       # index = the repo's HEAD; our files stay in the folder
    # Restore every repo file that's missing locally. Files we already copied
    # (docker-compose.yml, Caddyfile, docker/…) are kept: `git diff` shows the differences.
    while IFS= read -r -d '' f; do
      git checkout -q -- "$f"
    done < <(git ls-files --deleted -z)
  elif [[ -f $CLONE_DIR/composer.json ]] && grep -q '"statamic/cms"' "$CLONE_DIR/composer.json"; then
    # Only the Statamic app in the repo: it goes into statamic/, with its own .git.
    REPO_LAYOUT=app
    info "Layout: Statamic app only — cloned into statamic/ (the git repository is statamic/)."
    mv "$CLONE_DIR" statamic
    chmod 755 statamic   # mktemp -d creates the folder as 700: PHP-FPM (www-data) couldn't read the app
  else
    rm -rf "$CLONE_DIR"
    die "Couldn't find the Statamic app in the repository (no composer.json with statamic/cms at its root or in statamic/)."
  fi

  # The front controller every request goes through. Some repositories don't track it.
  if [[ ! -f statamic/public/index.php ]]; then
    warn "statamic/public/index.php is NOT in the repository, so every page will say \"File not found\"."
    warn "Copy it from the live/staging server (statamic/public/index.php), then reload the page."
    warn "Check why it's missing: cd statamic && git check-ignore -v public/index.php"
    MISSING_INDEX=y
  fi

  # Content and users are often kept out of git (they live on the server)
  missing_data=''
  [[ -d statamic/content ]] || missing_data+=' content/'
  [[ -d statamic/users ]] || missing_data+=' users/'
  if [[ -n $missing_data ]]; then
    warn "The repository has no statamic/{${missing_data# }} (probably in its .gitignore), so the site has no pages yet:"
    warn "every URL returns 404. Copy them from the server: see 'Content that isn't in git' in the runbook."
    MISSING_CONTENT=y
  fi

  # statamic/.env: never in git. Start from the repo's .env.example, or our fallback.
  if [[ ! -f statamic/.env ]]; then
    if [[ -f statamic/.env.example ]]; then
      cp statamic/.env.example statamic/.env; info "statamic/.env created from the repository's .env.example"
    elif [[ -f "$TEMPLATE_DIR/$TEMPLATE_APP_ENV" ]]; then
      cp "$TEMPLATE_DIR/$TEMPLATE_APP_ENV" statamic/.env; info "statamic/.env created from the template's $TEMPLATE_APP_ENV"
    else
      printf 'APP_KEY=\nAPP_URL=\n' > statamic/.env; warn "No .env.example found: statamic/.env created almost empty. Review it."
    fi
  fi
else
  mkdir -p statamic
fi

# ---------------------------------------------------------------------------
# 6. Docker stack
# ---------------------------------------------------------------------------
# Bind-mounted single file must exist as a file
[[ -f Caddyfile ]] || die "Caddyfile is missing or isn't a file (a folder?) in $PROJECT_DIR"

step "Building and starting Docker"
# caddy:2 is pulled; the statamic (PHP) and node images are built from ./docker,
# with --pull so their base images (php:8.4-fpm, node) are refreshed too.
dc pull --ignore-buildable || warn "Pull failed — continuing with the images you already have."
dc build --pull
dc up -d
dc ps

wait_for "the statamic container" 90 dc exec -T statamic php -v || die "The statamic container didn't start. Check: docker compose logs statamic"
fix_volumes

# ---------------------------------------------------------------------------
# 7. Statamic app
# ---------------------------------------------------------------------------
if [[ $INSTALL_MODE == new ]]; then
  step "Installing Statamic"
  # create-project needs an empty target, and /var/www/html already holds the vendor
  # mount point, so the skeleton is created in /tmp and copied across.
  php_run rm -rf /tmp/statamic-skeleton
  php_run composer create-project --no-install --no-scripts --no-interaction --prefer-dist \
    "$STATAMIC_PACKAGE" /tmp/statamic-skeleton
  php_run sh -c 'cp -a /tmp/statamic-skeleton/. /var/www/html/ && rm -rf /tmp/statamic-skeleton'
  # The skeleton's own post-create steps
  php_run php -r "file_exists('.env') || copy('.env.example', '.env');"
  php_run composer install --no-interaction --prefer-dist --no-progress
  php_run php artisan key:generate --ansi
  php_run php -r "file_exists('database/database.sqlite') || touch('database/database.sqlite');"
  php_run php artisan migrate --force --ansi || warn "migrate failed (only needed for database features)."

  if [[ $DO_PEAK == y ]]; then
    step "Installing the Peak starter kit"
    peak_cmd=(php please starter-kit:install "$PEAK_PACKAGE" --clear-site --without-user)
    if [[ $PEAK_INTERACTIVE == y && -t 0 ]]; then
      info "Peak asks its own questions now. Suggested answers:"
      info "  • Overwrite .env with the Peak presets → Yes"
      info "  • Install npm dependencies → No (this script runs npm in the node container)"
      info "  • GitHub workflow for update PRs → No (it lands in statamic/.github, which GitHub ignores here)"
      php_tty "${peak_cmd[@]}" || die "Peak install failed. See the output above."
    else
      php_run "${peak_cmd[@]}" --no-interaction || die "Peak install failed. See the output above."
    fi
  fi
  app_env_to_root
  info "statamic/.env: APP_NAME/APP_ENV/APP_DEBUG/APP_URL commented out — they're set in the root .env."
else
  step "Installing the repository's dependencies"
  app_env_to_root
  info "statamic/.env: APP_NAME/APP_ENV/APP_DEBUG/APP_URL commented out — they're set in the root .env."
  composer_install_repo
  if [[ -z $(get_env_in statamic/.env APP_KEY) ]]; then
    php_run php artisan key:generate --ansi
  fi
  for c in "please stache:clear" "please static:clear" "artisan cache:clear" "artisan config:clear" "artisan view:clear"; do
    # shellcheck disable=SC2086
    php_run php $c >/dev/null 2>&1 || warn "php $c failed"
  done
  info "Caches cleared."
fi

# ---------------------------------------------------------------------------
# 8. Front end (node container)
# ---------------------------------------------------------------------------
VITE_OK=n
step "Front-end dependencies and build"
vite_cfg=''
for c in vite.config.js vite.config.mjs vite.config.ts vite.config.mts; do
  if [[ -f statamic/$c ]]; then vite_cfg=$c; break; fi
done
if [[ -z $vite_cfg ]]; then
  warn "No vite.config.* in statamic/ — skipping the Vite setup."
else
  if [[ -f statamic/$VITE_DOCKER_FILE ]]; then
    info "statamic/$VITE_DOCKER_FILE already exists — kept."
  else
    cp "$TEMPLATE_DIR/$TEMPLATE_VITE_DOCKER" "statamic/$VITE_DOCKER_FILE"
    [[ $vite_cfg == vite.config.js ]] || file_replace "statamic/$VITE_DOCKER_FILE" "./vite.config.js" "./$vite_cfg"
    info "statamic/$VITE_DOCKER_FILE added (Docker dev-server settings on top of $vite_cfg)."
  fi
  # detectTls looks for Valet/Herd certificates, which don't exist in Docker (Caddy does TLS),
  # and Vite then stops with "Unable to find Valet certificate files". It can't be overridden
  # from vite.config.docker.mjs, so switch it off in the project's config.
  if grep -qE 'detectTls[[:space:]]*:' "statamic/$vite_cfg" && ! grep -qE 'detectTls[[:space:]]*:[[:space:]]*false[[:space:]]*,?[[:space:]]*$' "statamic/$vite_cfg"; then
    perl -pi -e 's/(detectTls\s*:\s*)[^,\n]+/${1}false/' "statamic/$vite_cfg"
    warn "statamic/$vite_cfg: detectTls set to false (Caddy does TLS in Docker). Review it with git diff."
  fi
  VITE_OK=y
fi

if [[ -f statamic/package.json ]]; then
  wait_for "the node container" 60 node_run node -v || die "The node container didn't start. Check: docker compose logs node"
  info "npm install can take a few minutes on the first run (no progress is shown)."
  node_run npm install --no-audit --no-fund
  # A build, so the site works without the dev server (no "Vite manifest not found")
  node_run npm run build || warn "npm run build failed — see the output above."
  # A dev server that was killed leaves public/hot behind, which breaks the build's assets
  rm -f statamic/public/hot
else
  warn "No statamic/package.json — skipping npm."
  VITE_OK=n
fi

# ---------------------------------------------------------------------------
# 9. Control Panel user
# ---------------------------------------------------------------------------
if [[ $CREATE_USER == y ]]; then
  step "Creating the Control Panel user"
  if [[ $INSTALL_MODE == repo ]] && compgen -G "statamic/users/*.yaml" >/dev/null; then
    info "The repository already has CP users (statamic/users/) — skipped. Use one of those, or run:"
    info "  docker compose exec -u www-data statamic php please make:user"
  elif php_run php please make:user --help 2>/dev/null | grep -q -- '--password'; then
    if php_run php please make:user "$CP_EMAIL" --super --password="$CP_PASSWORD" --name="$CP_NAME"; then
      info "Super user $CP_EMAIL created."; USER_CREATED=y
    else
      warn "Couldn't create the user. Run: docker compose exec -u www-data statamic php please make:user"
    fi
  elif [[ -t 0 && -t 1 ]]; then
    # Older Statamic: make:user has no --password option, so answer its questions
    info "This Statamic version asks for the user's details itself. Use: $CP_EMAIL / the password above, super user: yes."
    if php_tty php please make:user; then USER_CREATED=asked; else warn "Couldn't create the user. Run: docker compose exec -u www-data statamic php please make:user"; fi
  else
    warn "This Statamic version can't create a user without questions. Run: docker compose exec -u www-data statamic php please make:user"
  fi
fi

# ---------------------------------------------------------------------------
# 10. Git
# ---------------------------------------------------------------------------
if [[ $DO_GIT == y ]]; then
  step "Connecting to GitHub: $GITHUB_REPO"
  git init -q
  git remote add origin "$GITHUB_REPO"
  BRANCH=$(git ls-remote --symref origin HEAD 2>/dev/null | awk '/^ref:/{sub("refs/heads/","",$2); print $2}' || true)
  BRANCH=${BRANCH:-main}
  git symbolic-ref HEAD "refs/heads/$BRANCH"
  if git fetch -q origin "$BRANCH" 2>/dev/null; then
    # Adopt the remote history (e.g. LICENSE) without touching local files
    git reset -q "origin/$BRANCH"
    while IFS= read -r -d '' f; do git checkout -q -- "$f"; done < <(git ls-files --deleted -z)
  fi
  PUSH=y
  for secret in .env certs/local-key.pem statamic/.env; do
    if ! git check-ignore -q "$secret"; then
      warn "$secret is NOT in .gitignore and would be committed."
      PUSH=''; ask_yn PUSH "Commit anyway?" n
    fi
  done
  if [[ $PUSH == y ]]; then
    git add -A
    git commit -q -m "Initial commit: Statamic scaffold"
    if git push -u origin "$BRANCH"; then info "Pushed to $BRANCH."
    else warn "Push failed — check your GitHub auth, then run: git push -u origin $BRANCH"; fi
  else
    warn "Skipped commit. Fix .gitignore, then commit and push manually."
  fi
fi

# Existing repository: what to review
if [[ $REPO_LAYOUT == project ]]; then
  step "Repository files to review"
  differ=$(git diff --name-only || true)
  ours_only=$(git ls-files --others --exclude-standard || true)
  if [[ -n $differ ]]; then
    info "The repository has its own version of these files. OURS are in place (the stack runs with them):"
    while IFS= read -r f; do info "  M  $f"; done <<<"$differ"
    info "Compare:              git diff -- <file>"
    info "Keep the repo's one:  git checkout -- <file>"
  else
    info "No differences with the repository's versions of our files."
  fi
  if [[ -n $ours_only ]]; then
    info "Files the repository doesn't have (ours, untracked):"
    while IFS= read -r f; do info "  ?? $f"; done <<<"$ours_only"
  fi
elif [[ $REPO_LAYOUT == app ]]; then
  step "Repository files to review"
  repo_docker=$(cd statamic && find . -maxdepth 2 \( -name 'docker-compose*.y*ml' -o -name 'compose*.y*ml' \
    -o -name 'Dockerfile*' -o -name 'Caddyfile*' -o -name 'nginx*.conf*' -o \( -name 'docker' -type d \) \) \
    -not -path './vendor/*' -not -path './node_modules/*' 2>/dev/null | sed 's|^\./|statamic/|' || true)
  if [[ -n $repo_docker ]]; then
    info "The repository has its own Docker/server files. The stack uses OURS (project root); compare them:"
    while IFS= read -r f; do info "  $f"; done <<<"$repo_docker"
  else
    info "The repository has no Docker files of its own."
  fi
  info "The git repository is statamic/ — run git commands there. The Docker files in the project"
  info "root aren't in any repository (back them up, or add them to a separate repo)."
fi

# ---------------------------------------------------------------------------
# 11. Check the site
# ---------------------------------------------------------------------------
step "Checking $SITE_URL"
CA_FILE="$(mkcert -CAROOT 2>/dev/null || true)/rootCA.pem"
[[ -f $CA_FILE ]] || CA_FILE=''
http_code() { curl -s -o /dev/null -w '%{http_code}' --max-time 30 --resolve "$HOST:$SSL_PORT:127.0.0.1" "$@" || true; }
check_page() {
  local c
  c=$(http_code ${CA_FILE:+--cacert "$CA_FILE"} "$1")
  if [[ $c == 000 ]]; then
    c=$(http_code -k "$1")
  fi
  printf '%s' "$c"
}
site_up() { [[ $(check_page "$SITE_URL/") =~ ^[23] ]]; }
wait_for "the home page" 90 site_up || true
home=$(check_page "$SITE_URL/")
cp_code=$(check_page "$SITE_URL/cp")
if [[ $home =~ ^[23] ]]; then info "Home page      $home  ok"; else warn "Home page returned $home"; fi
if [[ $cp_code =~ ^[23] ]]; then info "Control Panel  $cp_code  ok"; else warn "Control Panel returned $cp_code"; fi
if [[ $MISSING_INDEX == y && ! -f statamic/public/index.php ]]; then
  warn "statamic/public/index.php is still missing: copy it from the server (see the warning above)."
elif [[ $MISSING_CONTENT == y && $home == 404 ]]; then
  warn "404 is expected: the repository has no content. Copy statamic/content (and users) from the server."
elif [[ ! $home =~ ^[23] || ! $cp_code =~ ^[23] ]]; then
  warn "Look at: docker compose logs statamic caddy  ·  statamic/storage/logs/laravel.log"
  warn "For a full error page set STATAMIC_DEBUG=true in .env, then: docker compose up -d statamic"
fi
# check_page runs in a subshell, so test the certificate once more here
if [[ -n $CA_FILE && $(http_code --cacert "$CA_FILE" "$SITE_URL/") == 000 && $(http_code -k "$SITE_URL/") != 000 ]]; then
  warn "The certificate isn't trusted. Run 'mkcert -install' once, then restart the browser."
fi

# ---------------------------------------------------------------------------
# Done
# ---------------------------------------------------------------------------
step "All set 🎉"
cat <<EOF
    Site          $SITE_URL/
    Control Panel $SITE_URL/cp
    Folder        $PROJECT_DIR
EOF
if [[ $USER_CREATED == y ]]; then info "CP user       $CP_EMAIL / $CP_PASSWORD"
elif [[ $USER_CREATED == asked ]]; then info "CP user       the one you just created"; fi

if [[ $OPEN_BROWSER == y ]]; then
  if command -v open >/dev/null; then open "$SITE_URL/"; open "$SITE_URL/cp"
  elif command -v xdg-open >/dev/null; then xdg-open "$SITE_URL/" >/dev/null 2>&1 || true
  fi
fi

VITE_CMD=(docker compose exec node npx vite --config "$VITE_DOCKER_FILE")
if [[ $START_VITE == y && $VITE_OK == y ]]; then
  step "Starting the Vite dev server (Ctrl+C to stop)"
  exec "${VITE_CMD[@]}"
elif [[ $VITE_OK == y ]]; then
  info "Start the dev server later with: cd $PROJECT_DIR && ${VITE_CMD[*]}"
fi
