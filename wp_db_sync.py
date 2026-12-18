#!/usr/bin/env python3
import argparse
import configparser
import gzip
import os
from pathlib import Path
import shlex
import subprocess
import sys
from datetime import datetime
from urllib.parse import urlsplit


def ask(question, default=False):
    while True:
        answer = input(f'{question} [{"Y/n" if default else "y/N"}]: ').strip().lower()
        if not answer:
            return default
        if answer in ('y', 'yes', 'n', 'no'):
            return answer in ('y', 'yes')


def run(cmd, **kwargs):
    return subprocess.run(cmd, check=True, **kwargs)


def export(cmd, destination, cwd=None):
    partial = destination.with_suffix('.partial')
    try:
        with partial.open('xb') as raw:
            with gzip.GzipFile(fileobj=raw, mode='wb') as out:
                with subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE) as proc:
                    import shutil
                    shutil.copyfileobj(proc.stdout, out)
                    if proc.wait():
                        raise RuntimeError('Database export failed')
        with gzip.open(partial, 'rb') as f:
            if not f.read(1):
                raise RuntimeError('Empty database export')
        partial.rename(destination)
    finally:
        partial.unlink(missing_ok=True)


def get_db_args(config, section, command):
    """Command-specific arguments override general arguments, even if empty."""
    return shlex.split(config.get(section, f'db_{command}_args',
                                  fallback=config.get(section, 'db_args', fallback='')))


def build_db_command(config, section, wp, command, *args):
    return [*wp, 'db', command, *args, *get_db_args(config, section, command)]


def restore(config, wp, folder, backup):
    # Reset is necessary to remove local-only tables as well.
    run(build_db_command(config, 'local', wp, 'reset', '--yes'), cwd=folder)
    with gzip.open(backup, 'rb') as sql:
        with subprocess.Popen(build_db_command(config, 'local', wp, 'import', '-'), cwd=folder, stdin=subprocess.PIPE) as proc:
            import shutil
            shutil.copyfileobj(sql, proc.stdin)
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError('Database import failed')
    run(build_db_command(config, 'local', wp, 'check'), cwd=folder)


def main():
    parser = argparse.ArgumentParser(description='Copy production WordPress DB to local Docker')
    parser.add_argument('config', type=Path)
    args = parser.parse_args()
    cfg = configparser.ConfigParser(interpolation=None)
    with args.config.open() as f:
        cfg.read_file(f)
    prod, local = cfg['production'], cfg['local']
    source = prod['url'].rstrip('/')
    target = local['url'].rstrip('/')
    a, b = urlsplit(source), urlsplit(target)
    if not a.hostname or not b.hostname or a.hostname == b.hostname or a.scheme not in ('http','https') or b.scheme not in ('http','https') or any((a.path,b.path,a.query,b.query,a.fragment,b.fragment,a.username,b.username,b.port)):
        raise ValueError('Use distinct HTTP(S) production and local origins; local URL must omit port')
    folder = Path(local['project_dir']).expanduser().resolve(strict=True)
    wp = shlex.split(local['wp_command'])
    if wp[:2] != ['docker','compose']:
        raise ValueError('Local WP command must start with docker compose')
    docker = ask('Is production running in Docker?', prod.getboolean('docker'))
    replace = ask('Replace production URLs with local URLs?')
    if replace and ask('Include local port?', True):
        port = local.getint('port')
        if not 1 <= port <= 65535:
            raise ValueError('Invalid port')
        target += f':{port}'
    remote_wp = shlex.split(prod['docker_wp_command'] if docker else prod['wp_command'])
    remote = 'cd ' + shlex.quote(prod['project_dir']) + ' && ' + shlex.join(build_db_command(cfg, 'production', remote_wp, 'export', '-', '--quiet', '--add-drop-table'))
    host = prod['ssh_host']
    if not host or host.startswith('-') or any(c.isspace() for c in host):
        raise ValueError('Use an SSH host alias, not a full command')
    for command in ('check', 'export', 'import', 'reset', 'query'):
        get_db_args(cfg, 'local', command)
    print(f'Production: {source} ({host})\nLocal: {folder}\nURL replacement: {target if replace else "disabled"}')
    run(build_db_command(cfg, 'local', wp, 'check'), cwd=folder)
    run(wp + ['config','get','DB_HOST'], cwd=folder)
    run(wp + ['config','get','DB_NAME'], cwd=folder)
    print('Verify the displayed database host/name belong to your LOCAL database, not production.')
    if not ask('Download production and overwrite this local database?'):
        return
    os.umask(0o077)
    backups = Path(__file__).resolve().parent / 'backups' / args.config.stem
    backups.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    production = backups / f'{stamp}-production.sql.gz'
    previous = backups / f'{stamp}-local-before.sql.gz'
    print('Exporting production over SSH...')
    export(['ssh','-T',host,remote], production)
    print('Backing up local database...')
    export(build_db_command(cfg, 'local', wp, 'export', '-', '--quiet', '--add-drop-table'), previous, folder)
    print(f'Local recovery backup: {previous}')
    try:
        restore(cfg, wp, folder, production)
        if replace:
            # Replace origins without trailing slash to cover both URL forms.
            run(wp + ['search-replace',source,target,'--all-tables-with-prefix','--precise','--skip-columns=guid','--report-changed-only','--skip-plugins','--skip-themes'], cwd=folder)
        run(build_db_command(cfg, 'local', wp, 'check'), cwd=folder)
    except (Exception, KeyboardInterrupt):
        print(f'Import/replacement interrupted or failed. Recovery backup: {previous}', file=sys.stderr)
        if ask('Restore previous local database?', True):
            restore(cfg, wp, folder, previous)
        raise
    print(f'Sync complete.\nProduction backup: {production}\nPrevious local backup: {previous}')
    print('WP_HOME / WP_SITEURL constants are not modified. Check effective URLs and local integrations before browsing.')


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        print(f'Sync stopped: {exc}', file=sys.stderr)
        sys.exit(1)
