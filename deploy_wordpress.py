#!/usr/bin/env python3
"""
deploy.py - Deploy a Dockerised WordPress + Sage project (~/Dockers/<project>) to a
staging or production server that runs the same Docker setup
(docker-compose.yml + docker-compose.remote.yml behind an Nginx/Apache proxy).

Run it from the project folder (the one with docker-compose.yml and wordpress/):

  python3 deploy.py                    # asks: staging or production, SSH host, server folder
  python3 deploy.py --env staging      # skips the first question
  python3 deploy.py --dry-run          # local build + preview of the changes, the site isn't touched
  python3 deploy.py --push-uploads     # also copy local media (never deletes server media)
  python3 deploy.py --push-db          # also REPLACE the server database with the local one
  python3 deploy.py --list-backups
  python3 deploy.py --rollback         # restores the code from the most recent backup
  python3 deploy.py --help             # all options

What it does:
  1. Local checks: tools, .env, theme folder, everything committed to git (stops if not)
  2. Asks for the environment, SSH host and server folder (remembered in deploy.ini)
  3. Remote checks: SSH, sudo (asks for the password if needed), Docker, the project
     folder, its .env (same theme), how the stack was started, WP-CLI
  4. Builds a deploy copy in .deploy/build - only what the server runs:
       - committed files only (git), and only the managed paths: docker-compose*.yml,
         docker/, wp-config.php, uploads.ini and the theme (+ any tracked plugin)
       - no sources: no resources/css|js|fonts, node_modules, package*.json, vite.config.js,
         .md files, composer.lock...
       - + public/build (npm run build in the local node container)
       - + vendor (composer install --no-dev in the local composer container)
  5. Uploads it to an upload copy on the server (~/deploy-cache/<project>-<env>):
     the site isn't touched yet
  6. Shows the changes to the live folder and asks for confirmation
  7. Backs up the current code on the server
  8. Copies the upload copy into the live folder (sudo rsync). Only the managed paths are
     written: WordPress core, plugins, uploads, .env, logs... are NEVER changed or deleted
  9. Theme owner and permissions: www-data:www-data, folders 755, files 644; removes public/hot
 10. Restarts/recreates containers if a compose file, wp-config.php or uploads.ini changed
 11. wp acorn optimize:clear + optimize, wp rewrite flush, wp cache flush (WP-CLI container)
 12. Optional: media (--push-uploads) and database (--push-db, with a server DB backup and
     a URL search-replace)
 13. Checks the site responds (with basic auth if site_user is set)

sudo password: from the DEPLOY_SUDO_PASSWORD environment variable, sudo_password in
deploy.ini, or asked when needed. It reaches sudo through SSH's encrypted stdin and an
askpass helper, so it never appears in a command line or a file on the server.

Standard library only.
"""

import argparse
import configparser
import datetime
import fnmatch
import getpass
import gzip
import os
import re
import shlex
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent     # ~/Dockers/<project>
WP = "wordpress"                                  # the WordPress folder inside it
CONFIG_FILE = PROJECT_DIR / "deploy.ini"
DEPLOY_DIR = PROJECT_DIR / ".deploy"              # ignored by git (.* rule)
BUILD_DIR = DEPLOY_DIR / "build"
ENVIRONMENTS = ("staging", "production")
PASSWORD_ENV = "DEPLOY_SUDO_PASSWORD"
SITE_PASSWORD_ENV = "DEPLOY_SITE_PASSWORD"
SECRET_KEYS = ("sudo_password", "site_password")

# Top-level entries of the project that are deployed (if they exist and are committed).
ROOT_FILES = ["docker-compose.yml", "docker-compose.remote.yml", "wp-config.php", "uploads.ini"]
ROOT_DIRS = ["docker"]
COMPOSE_FILES = ("docker-compose.yml", "docker-compose.remote.yml")
MOUNTED_FILES = ("wp-config.php", "uploads.ini")   # single-file bind mounts: need a restart

# Never uploaded, anywhere.
GLOBAL_EXCLUDES = ["*.md", "LICENSE", "LICENSE.*", ".DS_Store", "*.map", ".env", ".env.*",
                   ".gitignore", ".gitattributes", ".editorconfig", "*.example"]

# Development-only files inside the theme (relative to it): never uploaded.
# A pattern ending in / is a folder. Blade views (resources/views) ARE uploaded.
THEME_DEV_ONLY = [
    "node_modules/", "resources/css/", "resources/js/", "resources/fonts/", "resources/images/",
    "public/hot", "package.json", "package-lock.json", "yarn.lock", "vite.config.js",
    "vite.config.*", "jsconfig.json", "tsconfig.json", "composer.lock", "pint.json",
    "phpunit.xml", "tests/", ".github/", ".vscode/", ".idea/", ".budfiles",
    ".prettierrc*", ".prettierignore", ".stylelintrc*", ".eslintrc*", "postcss.config.*",
    "tailwind.config.*",
]

# Inside the managed paths, these belong to the server: never written, never deleted.
PROTECTED = [".env", ".env.*", ".htaccess", ".user.ini", ".well-known/", ".DS_Store"]

CONTROL_PATH = os.path.expanduser("~/.ssh/cm-deploy-%C")


# --------------------------------------------------------------------------- output

def _c(code, text):
    return f"\033[{code}m{text}\033[0m" if sys.stdout.isatty() else text

def step(msg):  print("\n" + _c("1;34", f"==> {msg}"))
def info(msg):  print(f"    {msg}")
def ok(msg):    print(_c("32", f"    ✔ {msg}"))
def warn(msg):  print(_c("33", f"    ! {msg}"))

def fail(msg, code=1):
    print(_c("31", f"\n✖ {msg}"), file=sys.stderr)
    sys.exit(code)

def confirm(question, assume_yes, default=False):
    if assume_yes:
        return True
    hint = "[Y/n]" if default else "[y/N]"
    answer = input(_c("1", f"\n{question} {hint} ")).strip().lower()
    if not answer:
        return default
    return answer in ("y", "yes")

def ask(question, default=""):
    suffix = f" [{default}]" if default else ""
    answer = input(_c("1", f"{question}{suffix}: ")).strip()
    return answer or default


# --------------------------------------------------------------------------- settings

def unquote(value):
    """INI values keep quotes literally: 'skelly-couch' or "skelly-couch" → skelly-couch."""
    v = (value or "").strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        return v[1:-1]
    return v

def parse_secret(raw):
    """A password from deploy.ini, read without configparser's comment handling.

    'pa;ss' or "pa;ss"   → the text between the quotes; anything after it (a comment) is ignored
    pa;ss ; a comment    → unquoted: a ';' or '#' after a space starts a comment
    So a password with " ;" or " #" in it must be quoted."""
    v = (raw or "").strip()
    if v[:1] in ("'", '"'):
        end = v.find(v[0], 1)
        if end > 0:
            return v[1:end]
    return re.split(r"\s+[;#]", v, maxsplit=1)[0].strip()

def quote_secret(value):
    """The form save_settings() writes, so parse_secret() reads it back unchanged."""
    for q in ("'", '"'):
        if q not in value:
            return f"{q}{value}{q}"
    return None   # contains both quote characters: can't be stored

def parse_env(text):
    """KEY=VALUE lines of a Docker .env file (quotes and ' # comments' handled)."""
    values = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        if k.startswith("export "):
            k = k[7:].strip()
        v = v.strip()
        if v[:1] in ("'", '"') and v.find(v[0], 1) > 0:
            v = v[1:v.find(v[0], 1)]
        else:
            v = re.split(r"\s+#", v, maxsplit=1)[0].strip()
        values[k] = v
    return values

def split_list(value):
    return [x.strip() for x in re.split(r"[\n,]", value or "") if x.strip()]


class Target:
    """Where we deploy to: one [staging] or [production] section of deploy.ini."""

    def __init__(self, env, s):
        s = {k: unquote(v) for k, v in s.items()}
        self.env = env
        self.host = s.get("host", "").strip()          # host or Host alias from ~/.ssh/config
        self.user = s.get("user", "").strip()          # optional: empty = from ~/.ssh/config
        self.port = s.get("port", "").strip()
        self.ssh_key = os.path.expanduser(s.get("ssh_key", "").strip())
        self.path = s.get("path", "").strip().rstrip("/")
        self.branch = s.get("branch", "main" if env == "production" else "").strip()
        self.site_url = s.get("site_url", "").strip()    # empty = WORDPRESS_HOME from the server's .env
        self.health_paths = split_list(s.get("health_paths", "/")) or ["/"]
        self.site_user = s.get("site_user", "").strip()  # HTTP basic auth for the health check
        self.site_password = ""                          # read raw in resolve_target()
        self.owner = s.get("owner", "www-data:www-data").strip()
        self.backup_dir = s.get("backup_dir", "~/deploy-backups").strip().rstrip("/")
        self.keep_backups = int(s.get("keep_backups", "5") or 5)
        self.upload_dir = s.get("upload_dir", "").strip().rstrip("/")  # default: ~/deploy-cache/<folder>-<env>
        self.build_command = s.get(
            "build_command",
            'docker compose --profile dev run --rm -T node sh -lc '
            '"[ -x node_modules/.bin/vite ] || npm ci; npm run build"').strip()
        self.composer_command = s.get(
            "composer_command",
            "docker compose --profile tools run --rm -T -v {dir}:/build -w /build composer "
            "install --no-dev --optimize-autoloader --prefer-dist --no-interaction --no-progress").strip()
        self.extra_paths = split_list(s.get("extra_paths", ""))       # more project paths to deploy
        self.extra_excludes = split_list(s.get("extra_excludes", ""))  # more patterns never uploaded
        self.password = ""        # sudo password (only when the server asks for one)
        self.password_from = ""   # where it came from: environment, deploy.ini, prompt
        # filled in by preflight_remote()
        self.sudo = ""            # "sudo -A " when the SSH user isn't root
        self.docker = "docker"    # or "sudo -A docker"
        self.compose_args = ""    # "" (COMPOSE_FILE in .env) or "-f ... -f ..."
        self.wp = ""              # WP-CLI command on the server, empty if unavailable
        self.wp_user = ""         # uid:gid that owns wp-content (Apache's www-data, usually 33:33)
        self.server_env = {}
        self.server_plugins = []  # active plugins on the server
        self.theme = ""           # wordpress/wp-content/themes/<name>

    @property
    def target(self):
        return f"{self.user}@{self.host}" if self.user else self.host

    @property
    def compose(self):
        return f"{self.docker} compose {self.compose_args}".rstrip()

    @property
    def home(self):
        return self.site_url or self.server_env.get("WORDPRESS_HOME", "")

    @property
    def upload(self):
        """Upload copy on the server, relative to the SSH user's home unless absolute."""
        d = self.upload_dir or f"deploy-cache/{Path(self.path).name}-{self.env}"
        return d[2:] if d.startswith("~/") else d


def choose_env(args):
    if args.env:
        return args.env
    if args.yes:
        fail("--yes needs --env staging or --env production.")
    print()
    while True:
        answer = ask("Deploy to (s)taging or (p)roduction?", "staging").lower()
        for env in ENVIRONMENTS:
            if answer in (env, env[0]):
                return env
        warn("Please answer staging or production.")

def resolve_target(args):
    ini = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=(";",))
    ini.read(CONFIG_FILE)
    env = choose_env(args)
    section = dict(ini[env]) if env in ini else {}
    t = Target(env, section)

    # Passwords are read without inline comments, so they may contain ';' or '#'
    raw = configparser.ConfigParser(interpolation=None)
    raw.read(CONFIG_FILE)
    raw_section = raw[env] if env in raw else {}
    if os.environ.get(PASSWORD_ENV):
        t.password, t.password_from = os.environ[PASSWORD_ENV], f"${PASSWORD_ENV}"
    elif raw_section.get("sudo_password"):
        t.password, t.password_from = parse_secret(raw_section["sudo_password"]), CONFIG_FILE.name
    t.site_password = os.environ.get(SITE_PASSWORD_ENV) or parse_secret(raw_section.get("site_password", ""))
    if t.site_user and not t.site_password:
        fail(f"site_user is set in [{env}] but there's no site_password (or ${SITE_PASSWORD_ENV}).")
    if any(s.get(k) for s in (raw[x] for x in raw.sections()) for k in SECRET_KEYS):
        protect_config()

    host = args.host or t.host
    path = (args.path or t.path or f"/data/webs/{PROJECT_DIR.name}").rstrip("/")
    if not args.yes:
        host = ask(f"SSH host for {env} (host or ~/.ssh/config alias)", host)
        path = ask(f"Project folder on the {env} server", path).rstrip("/")
    if not host:
        fail(f"No SSH host for [{env}]. Pass --host or set 'host' in {CONFIG_FILE.name}.")
    if not path.startswith("/"):
        fail(f"The server folder must be an absolute path (got '{path}').")

    changed = {k: v for k, v in (("host", host), ("path", path)) if section.get(k, "").strip() != v}
    t.host, t.path = host, path
    if changed and not args.yes and confirm(f"Save these {env} settings to {CONFIG_FILE.name}?", False, default=True):
        save_settings(env, changed)
        ok(f"Saved to {CONFIG_FILE.name}")
    return t

def save_settings(env, values):
    """Update keys in one section of deploy.ini, keeping the rest of the file (and its comments)."""
    lines = CONFIG_FILE.read_text().splitlines() if CONFIG_FILE.exists() else []
    start = next((i for i, l in enumerate(lines) if l.strip() == f"[{env}]"), None)
    if start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append(f"[{env}]")
        lines += [f"{k} = {v}" for k, v in values.items()]
    else:
        end = next((i for i in range(start + 1, len(lines)) if lines[i].strip().startswith("[")), len(lines))
        for k, v in values.items():
            key = re.compile(rf"^\s*{re.escape(k)}\s*=")
            idx = next((i for i in range(start + 1, end) if key.match(lines[i])), None)
            if idx is None:
                lines.insert(start + 1, f"{k} = {v}")
                end += 1
            else:
                lines[idx] = f"{k} = {v}"
    CONFIG_FILE.write_text("\n".join(lines) + "\n")

def config_tracked():
    return (PROJECT_DIR / ".git").is_dir() and \
        git(PROJECT_DIR, "ls-files", "--error-unmatch", CONFIG_FILE.name) is not None

def protect_config():
    """deploy.ini holds a password: mode 600 and a local-only git ignore rule."""
    if config_tracked():
        warn(f"{CONFIG_FILE.name} holds a password but is committed to git! "
             f"Run `git rm --cached {CONFIG_FILE.name}`, commit, and change the password.")
        return
    os.chmod(CONFIG_FILE, 0o600)
    if (PROJECT_DIR / ".git").is_dir():
        exclude = PROJECT_DIR / ".git" / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        current = exclude.read_text() if exclude.exists() else ""
        if f"/{CONFIG_FILE.name}" not in current.split():
            exclude.write_text(current + ("" if current.endswith("\n") or not current else "\n")
                               + f"/{CONFIG_FILE.name}\n")

def save_password(t):
    """Store the sudo password in deploy.ini, making sure git never picks the file up."""
    if config_tracked():
        warn(f"{CONFIG_FILE.name} is committed to git, so the password was NOT saved there.\n"
             f"      Run `git rm --cached {CONFIG_FILE.name}` and commit, or use ${PASSWORD_ENV}.")
        return
    quoted = quote_secret(t.password)
    if quoted is None or "\n" in t.password:
        warn(f"This password can't be stored in {CONFIG_FILE.name} (it has both ' and \", or a line break). Use ${PASSWORD_ENV}.")
        return
    save_settings(t.env, {"sudo_password": quoted})
    protect_config()
    ok(f"Saved in {CONFIG_FILE.name} (mode 600, git-ignored locally via .git/info/exclude)")


# --------------------------------------------------------------------------- ssh / shell

def ssh_cmd(t):
    cmd = ["ssh"]
    if t.port:
        cmd += ["-p", t.port]
    cmd += ["-o", "ControlMaster=auto",
            "-o", f"ControlPath={CONTROL_PATH}",
            "-o", "ControlPersist=120"]
    if t.ssh_key:
        cmd += ["-i", t.ssh_key]
    return cmd

def sudo_prelude(t):
    """Lets `sudo -A` read the password from an environment variable of this remote shell.

    The askpass helper holds no secret (it prints $DEPLOY_SUDO_PASS), and the password
    travels inside the script on SSH's stdin, so it's never on a command line or on disk."""
    if not t.sudo:
        return ""
    return f"""export DEPLOY_SUDO_PASS={shlex.quote(t.password)}
DEPLOY_ASKPASS=$(mktemp "$HOME/.deploy-askpass.XXXXXX")
trap 'rm -f "$DEPLOY_ASKPASS"' EXIT
printf '#!/bin/sh\\nprintf "%%s\\\\n" "$DEPLOY_SUDO_PASS"\\n' > "$DEPLOY_ASKPASS"
chmod 700 "$DEPLOY_ASKPASS"
export SUDO_ASKPASS="$DEPLOY_ASKPASS"
"""

def remote(t, script, capture=False, check=True):
    """Run a bash script on the server (fed through stdin, so no quoting issues).

    The script is wrapped in { ... } </dev/null: bash reads the whole block before running
    it, and the commands inside get no stdin. Without that, a command that reads stdin
    (docker compose run/exec does) swallows the rest of the script, which then silently
    never runs."""
    body = "set -euo pipefail\n" + sudo_prelude(t) + script
    result = subprocess.run(
        ssh_cmd(t) + [t.target, "bash", "-s"],
        input="{\n" + body + "\n} </dev/null\n", text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture else None,
    )
    if check and result.returncode != 0:
        if capture and result.stdout:
            print(result.stdout)
        fail(f"Remote command failed (exit {result.returncode}).")
    return result

def local(cmd, cwd=None, capture=False):
    return subprocess.run(cmd, cwd=cwd, text=True, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE if capture else None,
                          stderr=subprocess.PIPE if capture else None)

def git(repo, *args):
    r = local(["git", "-C", str(repo), *args], capture=True)
    return r.stdout.strip() if r.returncode == 0 else None

def home_expr(d):
    """Shell-safe expression for a server folder; ~ or a relative path is under the remote $HOME."""
    if d == "~":
        return '"$HOME"'
    if d.startswith("~/"):
        d = d[2:]
    return shlex.quote(d) if d.startswith("/") else '"$HOME"/' + shlex.quote(d)

def rsync_ssh(t):
    return " ".join(shlex.quote(x) for x in ssh_cmd(t))


# --------------------------------------------------------------------------- local checks

def local_env():
    env_file = PROJECT_DIR / ".env"
    if not env_file.is_file():
        fail(f"No .env in {PROJECT_DIR} (copy .env.example and fill it in).")
    return parse_env(env_file.read_text())

def theme_rel(env):
    name = env.get("WORDPRESS_THEMENAME", "")
    if not name:
        fail("WORDPRESS_THEMENAME isn't set in the local .env.")
    return f"{WP}/wp-content/themes/{name}"

def preflight_local(allow_dirty):
    step(f"Local checks ({PROJECT_DIR})")
    for tool in ("ssh", "rsync", "docker", "git"):
        if not shutil.which(tool):
            fail(f"'{tool}' is not installed locally.")
    r = local(["rsync", "--version"], capture=True)
    version = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()[0].strip()
    if "version 2." in version and "openrsync" not in version:
        warn(f"Old rsync detected ({version}). Recommended: rsync 3.x")
    else:
        ok(version)

    if not (PROJECT_DIR / "docker-compose.yml").is_file():
        fail(f"No docker-compose.yml in {PROJECT_DIR}. Run deploy.py from the project folder.")
    env = local_env()
    theme = theme_rel(env)
    tdir = PROJECT_DIR / theme
    if not (tdir / "style.css").is_file():
        fail(f"No theme in {theme} (style.css not found). Check WORDPRESS_THEMENAME in .env.")
    if (tdir / "composer.json").is_file() and not (tdir / "composer.lock").is_file():
        fail(f"{theme}/composer.lock is missing - the deploy would resolve different package versions.")
    ok(f"Theme: {theme}")
    meta = check_git(allow_dirty)
    meta.update(env=env, theme=theme)
    return meta

def check_git(allow_dirty):
    if not (PROJECT_DIR / ".git").exists():
        fail("Not a git repository: deploy.py deploys the committed files, so it needs git.")
    # deploy.ini is never uploaded, and the build output / dev-server marker are rebuilt
    ignored = re.compile(rf"(^|/){re.escape(CONFIG_FILE.name)}$|/public/build/|/public/hot$|^\.deploy/")
    dirty = [l for l in (git(PROJECT_DIR, "status", "--porcelain") or "").splitlines()
             if not ignored.search(l[3:].strip('"'))]
    rev = git(PROJECT_DIR, "rev-parse", "--short", "HEAD") or "no-commits"
    branch = git(PROJECT_DIR, "rev-parse", "--abbrev-ref", "HEAD") or "-"
    if dirty:
        print("\n".join("    " + l for l in dirty))
        if not allow_dirty:
            fail("Uncommitted changes (listed above).\n"
                 "  Commit them first (or use --allow-dirty to deploy anyway).")
        warn("Deploying with uncommitted changes (--allow-dirty).")
        rev += "-dirty"
    ahead = git(PROJECT_DIR, "rev-list", "--count", "@{u}..HEAD")
    if ahead is None:
        warn(f"Branch '{branch}' has no upstream - can't check it's pushed.")
    elif ahead != "0":
        warn(f"{ahead} commit(s) not pushed to the remote yet.")
    ok(f"Git: {branch} @ {rev}" + ("" if dirty else ", everything committed"))
    return {"rev": rev, "branch": branch}

def check_branch(t, meta, allow_branch):
    if t.branch and meta["branch"] != t.branch:
        msg = f"{t.env} deploys from '{t.branch}', but you're on '{meta['branch']}'."
        if not allow_branch:
            fail(msg + "\n  Switch branch, set branch = in deploy.ini, or use --allow-branch.")
        warn(msg + " (--allow-branch)")


# --------------------------------------------------------------------------- build (local)

def managed_paths(t, meta):
    """Project paths the deploy owns. Folders end in '/'."""
    paths = [f for f in ROOT_FILES] + [d + "/" for d in ROOT_DIRS] + [meta["theme"] + "/"]
    tracked = (git(PROJECT_DIR, "ls-files", f"{WP}/wp-content/plugins", f"{WP}/wp-content/mu-plugins") or "")
    for f in tracked.splitlines():
        parts = f.split("/")
        paths.append("/".join(parts[:4]) + "/" if len(parts) >= 5 else f)
    for p in t.extra_paths:
        p = p.strip("/") + ("/" if (PROJECT_DIR / p.strip("/")).is_dir() else "")
        paths.append(p)
    seen, out = set(), []
    for p in paths:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out

def _match(rel, pattern):
    """rel is a path relative to some folder; a pattern ending in / is a folder (prefix),
    a pattern with a / is matched against the whole path, otherwise against the name."""
    if pattern.endswith("/"):
        return rel.startswith(pattern) or ("/" not in pattern.rstrip("/") and f"/{pattern}" in f"/{rel}")
    if "/" in pattern:
        return fnmatch.fnmatch(rel, pattern)
    return fnmatch.fnmatch(rel, pattern) if "/" not in rel else False

def is_excluded(path, theme, extra_excludes):
    name = path.rsplit("/", 1)[-1]
    if any(fnmatch.fnmatch(name, p) for p in GLOBAL_EXCLUDES):
        return True
    if path.startswith(theme + "/"):
        rel = path[len(theme) + 1:]
        if any(_match(rel, p) for p in THEME_DEV_ONLY):
            return True
    return any(path.startswith(p.strip("/") + "/") if p.endswith("/") else fnmatch.fnmatch(path, p.lstrip("/"))
               for p in extra_excludes)

def deploy_files(t, meta):
    """Committed (or, with --allow-dirty, present and not ignored) files to deploy."""
    out = git(PROJECT_DIR, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if out is None:
        fail("git ls-files failed.")
    paths = managed_paths(t, meta)
    files = []
    for f in sorted(set(x for x in out.split("\0") if x)):
        if not (PROJECT_DIR / f).is_file() and not (PROJECT_DIR / f).is_symlink():
            continue   # deleted in the working tree
        if not any(f == p or (p.endswith("/") and f.startswith(p)) for p in paths):
            continue
        if is_excluded(f, meta["theme"], t.extra_excludes):
            continue
        files.append(f)
    return files

def run_shell(cmd, what):
    info(cmd)
    if subprocess.run(cmd, shell=True, cwd=PROJECT_DIR, stdin=subprocess.DEVNULL).returncode != 0:
        fail(f"{what} failed (see the output above). Nothing was changed on the server.")

def build_assets(t, skip):
    tdir = PROJECT_DIR / t.theme
    if skip:
        step("Skipping the asset build (--skip-build)")
    else:
        step("Building front-end assets (local node container)")
        run_shell(t.build_command, "Asset build")
    public = tdir / "public"
    manifests = list(public.glob("*/manifest.json")) + list(public.glob("*/.vite/manifest.json"))
    if not manifests:
        fail(f"No Vite manifest in {t.theme}/public/build - the assets aren't built.")
    newest = max(manifests, key=lambda m: m.stat().st_mtime)
    age = datetime.datetime.now() - datetime.datetime.fromtimestamp(newest.stat().st_mtime)
    ok(f"Build manifest: {newest.relative_to(tdir)} ({int(age.total_seconds() // 60)} min old)")
    if (public / "hot").exists():
        info("public/hot exists (Vite dev server): it is never uploaded.")

def assemble(t, meta):
    """Fills .deploy/build with exactly what the server gets."""
    step(f"Assembling the deploy copy ({BUILD_DIR.relative_to(PROJECT_DIR)})")
    theme = meta["theme"]
    vendor = BUILD_DIR / theme / "vendor"
    keep = DEPLOY_DIR / "vendor-keep"
    # Keep the previous vendor/ so composer only installs what changed
    if keep.exists():
        shutil.rmtree(keep)
    if vendor.is_dir():
        DEPLOY_DIR.mkdir(exist_ok=True)
        vendor.rename(keep)
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True)

    files = deploy_files(t, meta)
    for f in files:
        src, dst = PROJECT_DIR / f, BUILD_DIR / f
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_symlink():
            os.symlink(os.readlink(src), dst)
        else:
            shutil.copy2(src, dst)
    info(f"{len(files)} committed file(s) (sources, docs and dev files left out)")

    # Vite build output (git-ignored, so copied separately)
    build_src = PROJECT_DIR / theme / "public" / "build"
    shutil.copytree(build_src, BUILD_DIR / theme / "public" / "build", symlinks=True)
    info(f"+ {theme}/public/build")

    # PHP dependencies, production only
    tdir = BUILD_DIR / theme
    if (tdir / "composer.json").is_file():
        shutil.copy2(PROJECT_DIR / theme / "composer.lock", tdir / "composer.lock")
        if keep.is_dir():
            keep.rename(vendor)
        step("Installing PHP dependencies (composer --no-dev, local composer container)")
        run_shell(t.composer_command.replace("{dir}", shlex.quote(str(tdir))), "composer install")
        (tdir / "composer.lock").unlink()   # only needed by composer, not by the site
        if not (vendor / "autoload.php").is_file():
            fail(f"composer didn't create {theme}/vendor/autoload.php.")
        info(f"+ {theme}/vendor")
    elif keep.exists():
        shutil.rmtree(keep)

    for p in (tdir / "public" / "hot",):
        if p.exists():
            p.unlink()
    total = sum(1 for _ in BUILD_DIR.rglob("*") if _.is_file())
    ok(f"Deploy copy ready: {total} file(s)")


# --------------------------------------------------------------------------- remote checks

def check_sudo(t, assume_yes):
    """Works out whether sudo is needed and, if it asks for a password, gets a working one."""
    r = remote(t, """
if [ "$(id -u)" = 0 ]; then echo "SUDO=root"
elif ! command -v sudo >/dev/null; then echo "SUDO=missing"
elif sudo -n true 2>/dev/null; then echo "SUDO=nopasswd"
else echo "SUDO=password"; fi
""", capture=True)
    mode = next((l.split("=", 1)[1] for l in (r.stdout or "").splitlines() if l.startswith("SUDO=")), "")
    if mode == "root":
        ok("Root access: SSH user is root")
        return
    if mode == "missing":
        fail("The SSH user isn't root and sudo isn't installed on the server.")
    t.sudo = "sudo -A "
    if mode == "nopasswd":
        ok("Root access: passwordless sudo")
        return

    prompted = False
    for _ in range(3):
        if not t.password:
            if assume_yes:
                fail(f"sudo needs a password: set ${PASSWORD_ENV}, or sudo_password in [{t.env}] of {CONFIG_FILE.name}.")
            t.password = getpass.getpass(_c("1", f"    sudo password for {t.target}: "))
            t.password_from, prompted = "prompt", True
            if not t.password:
                fail("No password given.")
        # sudo -S with one line on stdin: a wrong password costs one attempt, not three
        check = remote(t, """printf '%s\\n' "$DEPLOY_SUDO_PASS" | sudo -S -p '' -k -v 2>/dev/null && echo SUDO_OK || echo SUDO_BAD""",
                       capture=True, check=False)
        if "SUDO_OK" in (check.stdout or ""):
            ok(f"Root access: sudo with password (from {t.password_from})")
            if prompted and not assume_yes and confirm(
                    f"Save the sudo password in {CONFIG_FILE.name}? It's stored in plain text on this computer.",
                    False, default=False):
                save_password(t)
            return
        source = t.password_from
        t.password = ""
        if source != "prompt":
            warn(f"The sudo password from {source} was rejected.")
            if assume_yes:
                fail(f"Wrong sudo password in {source}.")
        else:
            warn("Wrong password, try again.")
    fail("sudo rejected the password 3 times.")

ENV_KEYS = ("COMPOSE_FILE", "COMPOSE_PROFILES", "WORDPRESS_HOME", "WORDPRESS_THEMENAME",
            "WORDPRESS_TABLE_PREFIX")

def preflight_remote(t, meta, assume_yes):
    step(f"Remote checks ({t.target}:{t.path})")
    p = shlex.quote(t.path)
    r = remote(t, f"""
test -d {p} || {{ echo "MISSING_DIR"; exit 0; }}
test -f {p}/docker-compose.yml || {{ echo "MISSING_COMPOSE"; exit 0; }}
test -d {p}/{WP} || echo "MISSING_WP"
command -v rsync >/dev/null || echo "MISSING_RSYNC"
""", capture=True)
    out = (r.stdout or "").splitlines()
    checks = {
        "MISSING_DIR": f"Server folder {t.path} does not exist (or the SSH user can't read it). "
                       "Set up the project there first (docs/DOCKER.md).",
        "MISSING_COMPOSE": f"No docker-compose.yml in {t.path} - is that the project folder?",
        "MISSING_WP": f"No {WP}/ folder in {t.path}.",
        "MISSING_RSYNC": "rsync is not installed on the server.",
    }
    for marker, message in checks.items():
        if marker in out:
            fail(message)
    ok("SSH connection works")

    check_sudo(t, assume_yes)
    S = t.sudo
    keys = "|".join(ENV_KEYS)
    r = remote(t, f"""
if docker compose version >/dev/null 2>&1 && docker info >/dev/null 2>&1; then echo "DOCKER=direct"; D="docker"
elif [ -n "{S}" ] && {S}docker info >/dev/null 2>&1; then echo "DOCKER=sudo"; D="{S}docker"
else echo "DOCKER=no"; exit 0; fi
{S}test -f {p}/.env || {{ echo "MISSING_ENV"; exit 0; }}
{S}grep -E '^({keys})=' {p}/.env | sed 's/^/ENV:/' || true
# The compose files the running wordpress container was started with
$D ps --filter label=com.docker.compose.project.working_dir={p} \\
      --filter label=com.docker.compose.service=wordpress \\
      --format 'CONFIG_FILES={{{{.Label "com.docker.compose.project.config_files"}}}}' | head -n1 || true
{S}test -f {p}/{WP}/wp-includes/version.php || echo "MISSING_CORE"
""", capture=True)
    out = (r.stdout or "").splitlines()
    get = lambda k: next((l.split("=", 1)[1].strip() for l in out if l.startswith(k + "=")), "")
    if get("DOCKER") == "no":
        fail("Docker isn't reachable on the server (docker info failed, also with sudo).")
    t.docker = "docker" if get("DOCKER") == "direct" else f"{S}docker"
    if "MISSING_ENV" in out:
        fail(f"No .env in {t.path} - create it on the server first (it is never uploaded).")
    t.server_env = parse_env("\n".join(l[4:] for l in out if l.startswith("ENV:")))
    env = t.server_env

    server_theme = env.get("WORDPRESS_THEMENAME", "")
    local_theme = meta["env"].get("WORDPRESS_THEMENAME", "")
    if server_theme and server_theme != local_theme:
        fail(f"The server's .env has WORDPRESS_THEMENAME={server_theme}, locally it's {local_theme}.")
    if "dev" in split_list(env.get("COMPOSE_PROFILES", "").replace(" ", ",")):
        warn("COMPOSE_PROFILES on the server includes 'dev': Caddy and Node would start there.")

    # Use the same compose files as the running stack, so nothing gets recreated by mistake
    config_files = [f for f in get("CONFIG_FILES").split(",") if f]
    if env.get("COMPOSE_FILE"):
        t.compose_args = ""
        how = f"COMPOSE_FILE={env['COMPOSE_FILE']} (server .env)"
    elif config_files:
        t.compose_args = " ".join("-f " + shlex.quote(os.path.basename(f) if os.path.dirname(f) == t.path else f)
                                  for f in config_files)
        how = f"as running: {t.compose_args}"
    else:
        t.compose_args = " ".join(f"-f {f}" for f in COMPOSE_FILES)
        how = f"stack not running, using {t.compose_args}"
        warn("The wordpress container isn't running on the server.")
    ok(f"Docker: {t.compose}  ({how})")
    if "docker-compose.remote.yml" not in (env.get("COMPOSE_FILE", "") + t.compose_args):
        warn("docker-compose.remote.yml isn't used on the server: the proxy may not reach WordPress.")
    if "MISSING_CORE" in out:
        warn(f"WordPress core isn't in {t.path}/{WP} yet (the wordpress image installs it on first start).")

    # WP-CLI through the wpcli service; --no-deps so it never starts or recreates other containers.
    # It runs as the owner of wp-content: wordpress:cli is Alpine (www-data = 82), the Apache
    # image is Debian (www-data = 33), so its own "www-data" can't write Apache's cache files.
    r = remote(t, f"{S}stat -c '%u:%g' {p}/{WP}/wp-content", capture=True, check=False)
    owner = (r.stdout or "").strip().splitlines()[-1:] or [""]
    t.wp_user = owner[0] if re.match(r"^\d+:\d+$", owner[0]) and owner[0] != "0:0" else "33:33"
    wp = f"{t.compose} run --rm --no-deps -T --user {t.wp_user} wpcli"
    r = remote(t, f"""cd {p}
if ! {t.compose} config --services 2>/dev/null | grep -qx wpcli; then echo "NO_WPCLI"; exit 0; fi
{wp} core is-installed >/dev/null 2>&1 && echo "WP_INSTALLED" || echo "WP_NOT_INSTALLED"
{wp} theme list --status=active --field=name 2>/dev/null | sed 's/^/ACTIVE_THEME=/' || true
{wp} plugin list --status=active --field=name 2>/dev/null | sed 's/^/PLUGIN=/' || true
""", capture=True, check=False)
    out = (r.stdout or "").splitlines()
    if "NO_WPCLI" in out:
        warn("No wpcli service in the server's compose setup: the WP-CLI steps will be skipped.")
    elif "WP_INSTALLED" in out:
        t.wp = wp
        active = next((l.split("=", 1)[1] for l in out if l.startswith("ACTIVE_THEME=")), "")
        t.server_plugins = [l.split("=", 1)[1] for l in out if l.startswith("PLUGIN=")]
        ok(f"WP-CLI works (as {t.wp_user}). Active theme: {active or '?'}; {len(t.server_plugins)} active plugin(s)")
        if active and active != local_theme:
            warn(f"The active theme on the server is '{active}', not '{local_theme}'.")
    else:
        warn("WP-CLI couldn't reach an installed WordPress (database?): the WP-CLI steps will be skipped.")
        if r.stdout:
            info(r.stdout.strip().splitlines()[-1])
    info(f"Site URL: {t.home or '(unknown)'}")


# --------------------------------------------------------------------------- rsync (code)
#
# Two hops, so the transfer itself never needs sudo (rsync's remote side can't be
# given a password):
#   1. .deploy/build  → upload copy on the server (~/deploy-cache/...), as the SSH user
#   2. upload copy    → live folder, with sudo rsync on the server, limited to the managed paths

def filter_args(paths):
    """rsync filters for hop 2: protected files, then the managed paths, then nothing else.

    Everything outside the managed paths is excluded, so it's never written or deleted
    (WordPress core, plugins, uploads, logs, .env...)."""
    args = []
    for pattern in PROTECTED:
        args += ["--exclude", pattern]
    parents = []
    for p in paths:
        parts = p.strip("/").split("/")
        for i in range(1, len(parts)):
            parent = "/" + "/".join(parts[:i]) + "/"
            if parent not in parents:
                parents.append(parent)
    for parent in parents:
        args += ["--include", parent]
    for p in paths:
        args += ["--include", f"/{p.strip('/')}/***" if p.endswith("/") else f"/{p}"]
    args += ["--exclude", "*"]
    return args

def upload_code(t):
    """Hop 1: mirror the deploy copy into the upload copy. The live site isn't touched."""
    step(f"Uploading to the server's upload copy (~/{t.upload}) - the site isn't touched yet")
    remote(t, f"mkdir -p {home_expr(t.upload)}")
    # --checksum: compare contents, not size+mtime (a fresh build gives every file a new mtime)
    cmd = ["rsync", "-rltz", "--checksum", "--delete", "--stats", "-e", rsync_ssh(t),
           f"{BUILD_DIR}/", f"{t.target}:{t.upload}/"]
    r = local(cmd, capture=True)
    if r.returncode != 0:
        print(r.stderr)
        fail("Upload failed. The live site wasn't changed.")
    for line in r.stdout.splitlines():
        if line.startswith(("Number of regular files transferred", "Total transferred file size")):
            info(line.strip())
    ok("Uploaded")

def server_rsync(t, paths, src, dry_run, delete):
    """Hop 2 as a shell command: src (upload copy) → live folder, as root."""
    cmd = ["rsync", "-rlt", "--checksum", "--itemize-changes"]
    cmd.append("--dry-run" if dry_run else "--stats")
    if delete:
        cmd.append("--delete")   # only inside the managed paths
    cmd += filter_args(paths)
    return t.sudo + " ".join(shlex.quote(x) for x in cmd) + f" {src}/ {shlex.quote(t.path)}/"

def preview(t, paths, delete):
    """Returns (number of changes, changed paths)."""
    step("Changes to the live folder (rsync --dry-run)")
    r = remote(t, server_rsync(t, paths, home_expr(t.upload), dry_run=True, delete=delete), capture=True)
    changes = [l for l in (r.stdout or "").splitlines()
               if l.startswith((">f", "cd", "*deleting", "cL"))]
    files = [l for l in changes if l.startswith((">f", "cL"))]
    deletes = [l for l in changes if l.startswith("*deleting")]
    changed = [l.split(None, 1)[1] for l in files + deletes if len(l.split(None, 1)) == 2]
    for line in changes[:300]:
        print("    " + line)
    if len(changes) > 300:
        info(f"... and {len(changes) - 300} more")
    info(f"{len(files)} file(s) to update, {len(deletes)} to delete")
    if deletes:
        warn("Files will be DELETED on the server (lines marked *deleting) - only inside the deployed paths.")
    if any(p in COMPOSE_FILES for p in changed):
        warn("A compose file changes: the stack will be updated (docker compose up -d).")
    elif any(p in MOUNTED_FILES for p in changed):
        warn("wp-config.php or uploads.ini changes: the wordpress container will be restarted.")
    return len(files) + len(deletes), changed

def sync_code(t, paths, delete):
    step("Copying into the live folder")
    r = remote(t, server_rsync(t, paths, home_expr(t.upload), dry_run=False, delete=delete),
               capture=True, check=False)
    if r.returncode != 0:
        print(r.stdout)
        fail("rsync failed. The backup is untouched - run --rollback if the site is broken.")
    for line in (r.stdout or "").splitlines():
        if line.startswith(("Number of regular files transferred", "Total transferred file size")):
            info(line.strip())
    ok("Live folder updated")


# --------------------------------------------------------------------------- server steps

def backup(t, paths, meta):
    step("Backing up the current code on the server")
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"{Path(t.path).name}-{t.env}-{stamp}-{meta['rev']}.tar.gz"
    bdir = home_expr(t.backup_dir)
    items = " ".join(shlex.quote(p.rstrip("/")) for p in paths)
    r = remote(t, f"""
mkdir -p {bdir}
cd {shlex.quote(t.path)}
items=""
for x in {items}; do [ -e "$x" ] && items="$items $x"; done
if [ -z "$items" ]; then echo "NOTHING"; exit 0; fi
{t.sudo}tar -czf - $items > {bdir}/{shlex.quote(name)}
ls -1t {bdir}/*.tar.gz | tail -n +{t.keep_backups + 1} | xargs -r rm -f
du -h {bdir}/{shlex.quote(name)} | cut -f1
""", capture=True)
    if "NOTHING" in (r.stdout or ""):
        info("Nothing to back up yet (first deploy).")
        return None
    size = (r.stdout or "").strip().splitlines()[-1:] or ["?"]
    ok(f"{t.backup_dir}/{name} ({size[0]}, keeping the last {t.keep_backups})")
    return name

def post_deploy(t, meta, opts, changed):
    step("Permissions, containers and caches on the server")
    p = shlex.quote(t.path)
    S, C = t.sudo, t.compose
    user, _, group = t.owner.partition(":")
    group = group or user
    theme = shlex.quote(meta["theme"])

    lines = [f"cd {p}"]
    if any(x in COMPOSE_FILES for x in changed):
        lines.append(f"{C} up -d")
    elif any(x in MOUNTED_FILES for x in changed) or opts.restart:
        # rsync replaces files (new inode): a single-file bind mount keeps the old one until restart
        lines.append(f"{C} restart wordpress")
    lines += [
        f"{S}rm -f {theme}/public/hot",   # Vite dev-server marker: would load assets from localhost
        f"{S}find {theme} \\( ! -user {shlex.quote(user)} -o ! -group {shlex.quote(group)} \\) "
        f"-exec chown -h {shlex.quote(user)}:{shlex.quote(group)} {{}} +",
        f"{S}find {theme} -type d ! -perm 755 -exec chmod 755 {{}} +",
        f"{S}find {theme} -type f ! -name '.env*' ! -perm 644 -exec chmod 644 {{}} +",
    ]
    if t.wp:
        cache = f"{WP}/wp-content/cache"
        acorn_warn = "|| echo '    ! acorn reported a problem (see above) - continuing'"
        lines += [
            # Acorn's cache/logs must belong to the user PHP and WP-CLI run as
            f"{S}mkdir -p {cache}",
            f"{S}chown -R {t.wp_user} {cache}",
            f"{t.wp} acorn optimize:clear {acorn_warn}",
            f"{t.wp} acorn optimize {acorn_warn}",
            f"{t.wp} rewrite flush",
            f"{t.wp} cache flush",
        ]
    else:
        warn("WP-CLI not available: run `wp acorn optimize` and flush permalinks by hand.")

    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    record = [f"environment={t.env}", f"revision={meta['rev']}", f"branch={meta['branch']}",
              f"deployed_at={stamp}", f"deployed_by={getpass.getuser()}"]
    script = []
    for l in lines:
        if not l.startswith("cd "):
            script.append("printf '    $ %s\\n' " + shlex.quote(l))  # echo each command before running it
        script.append(l)
    script.append("printf '%s\\n' " + " ".join(shlex.quote(x) for x in record)
                  + f" | {S}tee {p}/.deployed >/dev/null")
    result = remote(t, "\n".join(script), check=False)
    if result.returncode != 0:
        fail(f"A server command failed (exit {result.returncode}), see above. The code is already uploaded:\n"
             f"  fix the cause and run deploy.py again, or roll back with --rollback.")
    ok("Server steps finished")


# --------------------------------------------------------------------------- content (optional)

def push_uploads(t, assume_yes):
    """Local media → server. Additive: files on the server are never deleted."""
    src = PROJECT_DIR / WP / "wp-content" / "uploads"
    if not src.is_dir():
        warn(f"No local {WP}/wp-content/uploads: nothing to push.")
        return
    step("Media: local uploads → server (nothing on the server is deleted)")
    cache = t.upload + "-uploads"
    remote(t, f"mkdir -p {home_expr(cache)}")
    r = local(["rsync", "-rltz", "--delete", "--stats", "--exclude", ".DS_Store", "-e", rsync_ssh(t),
               f"{src}/", f"{t.target}:{cache}/"], capture=True)
    if r.returncode != 0:
        print(r.stderr)
        fail("Media upload failed.")
    live = shlex.quote(f"{t.path}/{WP}/wp-content/uploads")
    base = ["rsync", "-rlt", "--itemize-changes", "--exclude", ".DS_Store"]
    dry = t.sudo + " ".join(shlex.quote(x) for x in base + ["--dry-run"]) + f" {home_expr(cache)}/ {live}/"
    out = remote(t, f"{t.sudo}mkdir -p {live}\n{dry}", capture=True).stdout or ""
    new = [l for l in out.splitlines() if l.startswith(">f")]
    info(f"{len(new)} media file(s) new or changed on the server")
    if not new:
        return
    for l in new[:20]:
        print("    " + l)
    if len(new) > 20:
        info(f"... and {len(new) - 20} more")
    if not confirm(f"Copy these media files to {t.env.upper()}?", assume_yes, default=True):
        warn("Media skipped.")
        return
    user, _, group = t.owner.partition(":")
    group = group or user
    remote(t, t.sudo + " ".join(shlex.quote(x) for x in base) + f" {home_expr(cache)}/ {live}/ >/dev/null\n"
           f"{t.sudo}chown -R {shlex.quote(user)}:{shlex.quote(group)} {live}")
    ok("Media copied")

def url_pairs(old, new):
    """search-replace pairs for a site URL: https/http, JSON-escaped slashes, protocol-relative."""
    o, n = urllib.parse.urlsplit(old), urllib.parse.urlsplit(new)
    pairs = [(old, new)]
    if o.scheme == "https":
        pairs.append((f"http://{o.netloc}", new))
    pairs.append((old.replace("/", "\\/"), new.replace("/", "\\/")))
    pairs.append((f"//{o.netloc}", f"//{n.netloc}"))
    return [(a, b) for a, b in pairs if a != b]

def push_db(t, meta, assume_yes):
    step("Database: local → server (REPLACES the server's database)")
    if not t.wp:
        fail("WP-CLI isn't available on the server, so the database can't be imported.")
    lenv = meta["env"]
    old = lenv.get("WORDPRESS_HOME", "").rstrip("/")
    new = (t.server_env.get("WORDPRESS_HOME") or t.site_url).rstrip("/")
    if not old or not new:
        fail("WORDPRESS_HOME is missing locally or on the server (or set site_url in deploy.ini).")
    lp, sp = lenv.get("WORDPRESS_TABLE_PREFIX", "wp_"), t.server_env.get("WORDPRESS_TABLE_PREFIX", "wp_")
    if lp != sp:
        fail(f"Table prefixes differ: {lp} locally, {sp} on the server.")
    missing = [p for p in local_active_plugins() if p not in t.server_plugins]
    if missing:
        warn("Active locally but not active on the server (install them there, or they stay off): "
             + ", ".join(missing))
    warn(f"Every post, page, setting and USER on {t.env} will be replaced by your local ones\n"
         f"      (log in with your local accounts afterwards). URLs: {old} → {new}")
    if t.env == "production" and assume_yes:
        fail("--push-db to production can't run with --yes: run it interactively.")
    if not assume_yes and ask(f"Type '{t.env}' to replace the {t.env} database") != t.env:
        fail("Database push cancelled - the code deploy (if any) is done, the database wasn't touched.", 0)

    DEPLOY_DIR.mkdir(exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dump = DEPLOY_DIR / f"db-local-{stamp}.sql.gz"
    info("Exporting the local database (docker compose run wpcli db export)")
    with gzip.open(dump, "wb") as out:
        proc = subprocess.Popen(["docker", "compose", "run", "--rm", "-T", "wpcli", "db", "export", "-",
                                 "--add-drop-table"], cwd=PROJECT_DIR, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE)
        size = 0
        for chunk in iter(lambda: proc.stdout.read(1 << 20), b""):
            out.write(chunk)
            size += len(chunk)
        if proc.wait() != 0:
            fail("Local database export failed (is the local mysql container OK?).")
    if size < 1000:
        fail(f"The local dump looks empty ({dump}, {size} bytes).")
    ok(f"Local dump: {dump.relative_to(PROJECT_DIR)} ({dump.stat().st_size // 1024} KB)")

    remote_dump = f"{t.upload}-db.sql.gz"
    r = local(["rsync", "-tz", "-e", rsync_ssh(t), str(dump), f"{t.target}:{remote_dump}"], capture=True)
    if r.returncode != 0:
        print(r.stderr)
        fail("Uploading the dump failed. The server database wasn't touched.")
    bdir = home_expr(t.backup_dir)
    bname = f"{Path(t.path).name}-{t.env}-{stamp}-db.sql.gz"
    sr = "\n".join(f"{t.wp} search-replace {shlex.quote(a)} {shlex.quote(b)} --all-tables-with-prefix "
                   f"--skip-columns=guid --report-changed-only" for a, b in url_pairs(old, new))
    script = f"""cd {shlex.quote(t.path)}
mkdir -p {bdir}
echo "    Backing up the server database → {t.backup_dir}/{bname}"
{t.wp} db export - --add-drop-table | gzip > {bdir}/{shlex.quote(bname)}
test -s {bdir}/{shlex.quote(bname)}
ls -1t {bdir}/*-db.sql.gz | tail -n +{t.keep_backups + 1} | xargs -r rm -f
echo "    Importing"
gunzip -c {home_expr(remote_dump)} | {t.wp} db import -
{sr}
{t.wp} cache flush
{t.wp} rewrite flush
{t.wp} acorn optimize:clear >/dev/null 2>&1 || true
{t.wp} acorn optimize >/dev/null 2>&1 || true
rm -f {home_expr(remote_dump)}
"""
    if remote(t, script, check=False).returncode != 0:
        fail(f"The database import failed (see above). The server's previous database is in\n"
             f"  {t.backup_dir}/{bname} on the server: restore it with\n"
             f"  gunzip -c {t.backup_dir}/{bname} | {t.wp} db import -")
    ok(f"Database replaced. Previous one: {t.backup_dir}/{bname}")

def local_active_plugins():
    r = local(["docker", "compose", "run", "--rm", "-T", "wpcli", "plugin", "list", "--status=active",
               "--field=name"], cwd=PROJECT_DIR, capture=True)
    return [l.strip() for l in (r.stdout or "").splitlines() if l.strip()] if r.returncode == 0 else []


# --------------------------------------------------------------------------- health check

def health_check(t, meta):
    base = t.home
    if not base:
        info("No site URL (site_url in deploy.ini or WORDPRESS_HOME on the server): skipping the health check.")
        return True
    handlers = []
    if t.site_user:
        # Credentials go only to this site (http and https, for a redirect to https),
        # and only when it asks for them: never to another host after a redirect.
        parts = urllib.parse.urlsplit(base)
        uris = [urllib.parse.urlunsplit((scheme, parts.netloc, "/", "", "")) for scheme in ("http", "https")]
        manager = urllib.request.HTTPPasswordMgrWithDefaultRealm()
        manager.add_password(None, uris, t.site_user, t.site_password)
        handlers.append(urllib.request.HTTPBasicAuthHandler(manager))
    opener = urllib.request.build_opener(*handlers)
    local_host = urllib.parse.urlsplit(meta["env"].get("WORDPRESS_HOME", "")).netloc
    healthy = True
    step("Health check" + (f" (as {t.site_user})" if t.site_user else ""))
    for path in t.health_paths:
        url = base.rstrip("/") + "/" + path.lstrip("/")
        req = urllib.request.Request(url, headers={"User-Agent": "deploy.py health check"})
        try:
            with opener.open(req, timeout=20) as resp:
                html = resp.read(2_000_000).decode("utf-8", "replace")
                ok(f"{url} → HTTP {resp.status}")
                if "@vite/client" in html:
                    warn("  The page loads assets from the Vite dev server (a public/hot file?).")
                    healthy = False
                if local_host and local_host in html:
                    warn(f"  The page still mentions {local_host} (content from the local database?).")
        except urllib.error.HTTPError as e:
            if e.code == 401 and t.site_user:
                warn(f"{url} → HTTP 401: site_user/site_password were rejected.")
            elif e.code == 401:
                ok(f"{url} → HTTP 401: the server responds, but behind a password this doesn't prove the site works.")
                info("Add site_user and site_password to deploy.ini for a real check.")
                continue
            else:
                warn(f"{url} → HTTP {e.code}: the site is responding with an error.")
            healthy = False
        except Exception as e:  # noqa: BLE001
            warn(f"{url} → request failed: {e}")
            healthy = False
    return healthy


# --------------------------------------------------------------------------- backups

def list_backups(t):
    r = remote(t, f"ls -1t {home_expr(t.backup_dir)}/*.tar.gz 2>/dev/null | xargs -r -n1 basename || true",
               capture=True)
    return [l for l in (r.stdout or "").splitlines() if l.endswith(".tar.gz")]

def rollback(t, paths, name, opts, meta):
    backups = list_backups(t)
    if not backups:
        fail(f"No code backups found in {t.backup_dir} on the server.")
    name = name or backups[0]
    if name not in backups:
        fail(f"Backup '{name}' not found. Use --list-backups.")
    step(f"Rollback to {name}")
    info("Restores the deployed code (theme, compose files, wp-config.php...) exactly as it was.")
    info("The database and media aren't touched.")
    if not confirm(f"Restore {name} on {t.target}:{t.path}?", opts.yes):
        fail("Cancelled.", 0)
    tmp = t.upload + "-rollback"
    remote(t, f"rm -rf {home_expr(tmp)} && mkdir -p {home_expr(tmp)}\n"
              f"tar -xzf {home_expr(t.backup_dir)}/{shlex.quote(name)} -C {home_expr(tmp)}\n"
              + server_rsync(t, paths, home_expr(tmp), dry_run=False, delete=True) + " >/dev/null\n"
              f"rm -rf {home_expr(tmp)}")
    ok("Files restored")
    post_deploy(t, {**meta, "rev": f"rollback:{name}", "branch": "-"}, opts, changed=list(COMPOSE_FILES))
    health_check(t, meta)


# --------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description="Deploy the Dockerised WordPress + Sage project to staging or production.")
    ap.add_argument("--env", choices=ENVIRONMENTS, help="staging or production (asked if omitted)")
    ap.add_argument("--host", help="SSH host or ~/.ssh/config alias (default: from deploy.ini)")
    ap.add_argument("--path", help="project folder on the server, e.g. /data/webs/skelly-couch")
    ap.add_argument("--dry-run", action="store_true",
                    help="local build + preview of the changes; the live site isn't touched (the upload copy is refreshed)")
    ap.add_argument("-y", "--yes", action="store_true",
                    help=f"no questions: needs --env, uses deploy.ini (and ${PASSWORD_ENV} or sudo_password)")
    ap.add_argument("--skip-build", action="store_true", help="use the existing public/build instead of running npm run build")
    ap.add_argument("--skip-backup", action="store_true", help="don't back up the server's code before syncing")
    ap.add_argument("--no-delete", action="store_true",
                    help="keep server files that no longer exist locally (by default they're deleted, "
                         "but only inside the deployed paths)")
    ap.add_argument("--skip-code", action="store_true", help="don't deploy code: only --push-uploads / --push-db")
    ap.add_argument("--push-uploads", action="store_true", help="also copy local media to the server (never deletes)")
    ap.add_argument("--push-db", action="store_true",
                    help="also REPLACE the server database with the local one (server DB backed up first)")
    ap.add_argument("--restart", action="store_true", help="restart the wordpress container after deploying")
    ap.add_argument("--allow-dirty", action="store_true", help="deploy even with uncommitted changes")
    ap.add_argument("--allow-branch", action="store_true", help="deploy from a branch other than deploy.ini's branch")
    ap.add_argument("--list-backups", action="store_true", help="list the code backups on the server")
    ap.add_argument("--rollback", nargs="?", const="", metavar="BACKUP",
                    help="restore a code backup (the latest if no name given)")
    args = ap.parse_args()

    print(_c("1", f"WordPress deploy: {PROJECT_DIR.name}"))
    deploying = not (args.list_backups or args.rollback is not None)
    if deploying and not args.skip_code:
        meta = preflight_local(args.allow_dirty)
    else:
        env = local_env()
        meta = {"rev": "-", "branch": "-", "env": env, "theme": theme_rel(env)}

    t = resolve_target(args)
    t.theme = meta["theme"]
    color = "1;31" if t.env == "production" else "1;36"
    print("\n" + _c(color, f"Target: [{t.env.upper()}] {t.target}:{t.path}"))

    if args.list_backups:
        step(f"Code backups in {t.backup_dir}")
        for b in list_backups(t) or ["(none)"]:
            info(b)
        return

    if deploying and not args.skip_code:
        check_branch(t, meta, args.allow_branch)
    preflight_remote(t, meta, args.yes)
    paths = managed_paths(t, meta)

    if args.rollback is not None:
        rollback(t, paths, args.rollback or None, args, meta)
        return

    if not args.skip_code:
        build_assets(t, args.skip_build)
        assemble(t, meta)
        upload_code(t)
        changes, changed = preview(t, paths, not args.no_delete)
        if args.dry_run:
            print(_c("1", "\nDry run finished - the live site wasn't changed."))
            return
        if changes == 0:
            info("No file changes. The server steps (permissions, caches) still run.")
        if not confirm(_c(color, f"Deploy {meta['rev']} to {t.env.upper()}?"), args.yes):
            fail("Cancelled - the live site wasn't changed.", 0)
        backup_name = None if args.skip_backup else backup(t, paths, meta)
        sync_code(t, paths, not args.no_delete)
        post_deploy(t, meta, args, changed)
    else:
        backup_name = None
        if args.dry_run:
            fail("--dry-run with --skip-code does nothing.")

    if args.push_uploads:
        push_uploads(t, args.yes)
    if args.push_db:
        push_db(t, meta, args.yes)

    healthy = health_check(t, meta)
    print()
    what = "content" if args.skip_code else meta["rev"]
    if healthy:
        print(_c("1;32", f"✔ Deployed {what} to {t.env}"))
    else:
        print(_c("1;33", f"! Deployed {what} to {t.env}, but the health check found problems"))
    if backup_name:
        info(f"Roll back the code with: python3 deploy.py --env {t.env} --rollback {backup_name}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        fail("Interrupted.", 130)
    except EOFError:
        fail("No answer (stdin closed). Use --yes with --env for non-interactive runs.")
