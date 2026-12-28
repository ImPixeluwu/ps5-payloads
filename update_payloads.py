"""Build the catalog from sources/: watch each repository's latest release and
link straight to its .elf. No binaries are hosted; each one is only downloaded
to compute its checksum."""
import hashlib
import html
import json
import os
import re
import shutil
import sys
import time
import tomllib
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from catalog import (CATALOG, CATALOG_NAME, CATALOG_V2, ICONS, assign_icon, atomic_json,
                     load_catalog, payload_id, prune_icons, save_catalog, validate_id)

PAYLOADS_FILE = Path('sources/payloads.toml')
LISTS_FILE = Path('sources/lists.toml')
SNAPSHOTS = Path('sources/lists')
README = Path('README.md')
SITE = Path('_site')

TEXT_FIELDS = ('id', 'name', 'description', 'category', 'icon', 'asset_pattern')
FLAG_FIELDS = ('track_prerelease', 'skip')
REPO_URL = re.compile(r'https?://([\w.-]+)/([\w.-]+)/([\w.-]+)')
NON_REPO_HOSTS = {'api.github.com', 'raw.githubusercontent.com', 'codeload.github.com'}
# Companion builds published next to the real payload.
HELPER_WORDS = {'check', 'debug', 'dev', 'diag', 'helper', 'probe', 'restore',
                'status', 'stop', 'stub', 'test', 'uninstall'}


class SourceError(Exception):
    """A payload could not be resolved; its previous entry is kept."""


def warn(message):
    # GitHub Actions shows ::warning:: lines on the run's summary page.
    print(('::warning::' if os.environ.get('GITHUB_ACTIONS') else 'warning: ') + message)


def fetch(url, headers=None, attempts=3):
    request = urllib.request.Request(url, headers={'User-Agent': 'ps5-payloads', **(headers or {})})
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code < 500 or attempt == attempts:
                raise
        except OSError:
            if attempt == attempts:
                raise
        time.sleep(2 * attempt)


# --- sources -----------------------------------------------------------------

def parse_repo(url):
    """(host, owner, repo) of a repository URL, or None."""
    match = REPO_URL.match(url)
    if not match or match.group(1) in NON_REPO_HOSTS:
        return None
    host, owner, repo = match.groups()
    return host.lower(), owner, repo.removesuffix('.git')


def repo_key(url):
    parsed = parse_repo(url)
    return '/'.join(parsed).lower() if parsed else None


def load_own():
    """sources/payloads.toml as {repo key: {'url': ..., fields}}. Mistakes stop the run."""
    result = {}
    for url, fields in tomllib.loads(PAYLOADS_FILE.read_text(encoding='utf-8')).items():
        key = repo_key(url)
        if not key or not isinstance(fields, dict):
            raise SystemExit(f'{PAYLOADS_FILE}: {url!r} is not a repository URL')
        if key in result:
            raise SystemExit(f'{PAYLOADS_FILE}: {url} is listed twice')
        for field, value in fields.items():
            expected = str if field in TEXT_FIELDS else bool if field in FLAG_FIELDS else None
            if expected is None or not isinstance(value, expected):
                raise SystemExit(f'{PAYLOADS_FILE}: {url}: invalid field {field!r}')
        try:
            if 'id' in fields:
                validate_id(fields['id'])
            re.compile(fields.get('asset_pattern', ''))
        except (ValueError, re.error) as error:
            raise SystemExit(f'{PAYLOADS_FILE}: {url}: {error}')
        result[key] = {'url': url, **fields}
    return result


def harvest(text):
    """Repositories named by a list: a Payload Manager catalog or plain text with URLs."""
    found = {}
    try:
        document = json.loads(text)
        items = document.get('payloads', []) if isinstance(document, dict) else document
        entries = [(str(item.get('source') or item.get('url') or ''), item)
                   for item in items if isinstance(item, dict)]
    except json.JSONDecodeError:
        entries = [(match.group(0), {}) for match in REPO_URL.finditer(text)]
        entries += [(f'https://github.com/{name}', {})
                    for name in re.findall(r'\bgithub:([\w.-]+/[\w.-]+)', text)]
    for url, item in entries:
        parsed = parse_repo(url)
        if not parsed or parsed[2].endswith(('.json', '.txt', '.md', '.rs')):
            continue
        fields = {f: item[f] for f in ('name', 'description', 'category', 'asset_pattern')
                  if isinstance(item.get(f), str) and item[f]}
        found.setdefault('/'.join(parsed).lower(), {'url': 'https://' + '/'.join(parsed), **fields})
    return found


def load_lists():
    """Merge the enabled external lists. A failed fetch falls back to the last snapshot."""
    merged = {}
    lists = tomllib.loads(LISTS_FILE.read_text(encoding='utf-8')) if LISTS_FILE.exists() else {}
    for name, fields in lists.items():
        if payload_id(name) != name or not isinstance(fields, dict) or set(fields) != {'url'}:
            raise SystemExit(f'{LISTS_FILE}: [{name}] needs a lowercase name and only a url')
        snapshot = SNAPSHOTS / f'{name}.json'
        try:
            found = harvest(fetch(fields['url']).decode('utf-8'))
            if not found:
                raise ValueError('no repositories found')
            SNAPSHOTS.mkdir(parents=True, exist_ok=True)
            atomic_json(snapshot, found)
        except (OSError, ValueError) as error:
            warn(f'list {name}: {error}; using the last copy')
            found = json.loads(snapshot.read_text(encoding='utf-8')) if snapshot.exists() else {}
        for key, entry in found.items():
            merged.setdefault(key, entry)
    if SNAPSHOTS.exists():
        for path in SNAPSHOTS.glob('*.json'):
            if path.stem not in lists:
                path.unlink()
    return merged


def load_sources():
    own, listed = load_own(), load_lists()
    merged = {key: {**listed.get(key, {}), **entry} for key, entry in own.items()}
    for key, entry in listed.items():
        merged.setdefault(key, entry)
    return {key: entry for key, entry in merged.items() if not entry.get('skip')}


# --- releases ----------------------------------------------------------------

def api(host, path):
    if host == 'github.com':
        token = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
        headers = {'Authorization': f'Bearer {token}'} if token else {}
        return json.loads(fetch(f'https://api.github.com/{path}', headers))
    return json.loads(fetch(f'https://{host}/api/v1/{path}'))


def get_release(source):
    host, owner, repo = parse_repo(source['url'])
    if not source.get('track_prerelease'):
        return api(host, f'repos/{owner}/{repo}/releases/latest')
    releases = [r for r in api(host, f'repos/{owner}/{repo}/releases')
                if not r.get('draft') and r.get('published_at')]
    if not releases:
        raise SourceError('no releases')
    # The API's own order is unreliable: same-day tags can come back sorted as
    # text, which puts beta.9 before beta.11.
    return max(releases, key=lambda r: datetime.fromisoformat(r['published_at']))


def get_description(source):
    return api(parse_repo(source['url'])[0],
               'repos/' + '/'.join(parse_repo(source['url'])[1:])).get('description') or ''


def pick_asset(assets, pattern=None):
    """The PS5 payload among a release's assets. Only .elf files qualify."""
    names = [a for a in assets if a['name'].lower().endswith('.elf')]
    if pattern:
        names = [a for a in names if re.search(pattern, a['name'], re.IGNORECASE)]
    if not names:
        raise SourceError('no .elf matching asset_pattern' if pattern else 'no .elf in the release')

    def penalty(asset):
        name = asset['name'].lower()
        return ('ps4' in name or 'orbis' in name,
                bool(HELPER_WORDS & set(re.split(r'[^a-z0-9]+', name))), len(name), name)
    return min(names, key=penalty)


def checksum_for(asset, previous):
    """SHA-256 of the linked file, computed from its bytes. The download is
    skipped only when GitHub's digest proves the file is the one hashed before."""
    url, digest = asset['browser_download_url'], asset.get('digest') or ''
    if previous.get('url') == url and digest and digest == f"sha256:{previous.get('checksum')}":
        return previous['checksum']
    data = fetch(url)
    if not data.startswith(b'\x7fELF'):
        raise SourceError(f"{asset['name']} is not an ELF file")
    checksum = hashlib.sha256(data).hexdigest()
    if digest.startswith('sha256:') and digest != f'sha256:{checksum}':
        raise SourceError(f"{asset['name']} does not match GitHub's digest")
    return checksum


def build_entry(source, entry_id, previous):
    _, owner, repo = parse_repo(source['url'])
    release = get_release(source)
    asset = pick_asset(release.get('assets') or [], source.get('asset_pattern'))
    if not asset['browser_download_url'].startswith('https://'):
        raise SourceError('download URL is not HTTPS')
    version = release['tag_name']
    description = source.get('description')
    if description is None:
        description = get_description(source)
    return {
        'id': entry_id,
        'name': source.get('name') or repo,
        'filename': f"{entry_id}_{re.sub(r'[^A-Za-z0-9._+-]', '-', version)}.elf",
        'url': asset['browser_download_url'],
        'source': source['url'],
        'author': owner,
        'description': description,
        'last_update': release['published_at'][:10],
        'version': version,
        'category': source.get('category') or 'Uncategorized',
        'checksum': checksum_for(asset, previous),
    }


def set_icon(entry, source, previous):
    """Refresh the icon, keeping the previous one if it cannot be fetched."""
    if previous.get('icon_key'):
        entry['icon_key'] = previous['icon_key']
    host, owner, _ = parse_repo(source['url'])
    origin = source.get('icon') or (f'@{owner}' if host == 'github.com' else None)
    if not origin:
        return
    try:
        from icon_utils import convert_image_to_data_uri
        assign_icon(entry, convert_image_to_data_uri(origin))
    except Exception as error:  # an icon must never block a payload update
        warn(f"{entry['name']}: icon not updated ({error})")


def assign_ids(sources, previous):
    """Explicit id, else the one already published, else derived from the repo name."""
    ids = {key: s.get('id') or previous.get(key, {}).get('id') for key, s in sources.items()}
    used = {value for value in ids.values() if value}
    for key, source in sources.items():
        if not ids[key]:
            _, owner, repo = parse_repo(source['url'])
            candidate = payload_id(repo)
            if candidate in used:
                candidate = payload_id(f'{repo}-{owner}')
            ids[key] = candidate
            used.add(candidate)
    return ids


def update():
    sources = load_sources()
    previous = {repo_key(p.get('source', '')): p for p in load_catalog()}
    ids = assign_ids(sources, previous)

    def resolve(key):
        try:
            return build_entry(sources[key], ids[key], previous.get(key, {})), None
        except (SourceError, OSError, KeyError, TypeError, ValueError) as error:
            return None, error

    with ThreadPoolExecutor(8) as pool:
        results = dict(zip(sources, pool.map(resolve, sources)))

    payloads = []
    for key, (entry, error) in results.items():
        old = previous.get(key, {})
        if entry:
            print(f"{entry['name']}: {old.get('version', 'new')} -> {entry['version']}")
            set_icon(entry, sources[key], old)
        elif old:
            warn(f"{sources[key]['url']}: {error}; keeping {old.get('version')}")
            entry = old
        else:
            warn(f"{sources[key]['url']}: {error}; not published")
            continue
        payloads.append(entry)
    payloads.sort(key=lambda p: p['name'].lower())
    payloads.sort(key=lambda p: p['last_update'], reverse=True)
    save_catalog(payloads)
    prune_icons(payloads)
    update_readme(payloads)
    build_site(payloads)
    print(f'{len(payloads)} payloads published')


# --- README and web page -----------------------------------------------------

def update_readme(payloads):
    def cell(text):
        return ' '.join(str(text).split()).replace('|', '\\|')
    rows = ['| Payload | Versión | Descripción | Actualizado | Enlaces |', '| --- | --- | --- | --- | --- |']
    rows += [f"| **{cell(p['name'])}** | `{cell(p['version'])}` | {cell(p['description'])} | "
             f"`{p['last_update']}` | [Repositorio]({p['source']}) · [Descargar]({p['url']}) |"
             for p in payloads]
    start, end = '<!-- PAYLOADS_START -->', '<!-- PAYLOADS_END -->'
    head, rest = README.read_text(encoding='utf-8').split(start, 1)
    tail = rest.split(end, 1)[1]
    README.write_text(head + start + '\n' + '\n'.join(rows) + '\n' + end + tail, encoding='utf-8')


# Colors come first as plain values: old PS5 WebKit ignores color-scheme.
PAGE = '''<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark light">
<title>{title}</title>
<style>
:root {{ color-scheme: dark light; }}
body {{ margin: 0 auto; max-width: 860px; padding: 24px 16px; background: #10131a; color: #e8ebf2; font: 16px/1.5 system-ui, -apple-system, sans-serif; }}
a {{ color: #8ab4ff; }}
code {{ display: block; padding: 12px; border-radius: 8px; background: #1b202b; overflow-wrap: anywhere; word-break: break-word; }}
ul {{ list-style: none; margin: 0; padding: 0; }}
li {{ display: flex; margin: 16px 0; padding: 16px; border-radius: 12px; background: #1b202b; }}
img {{ flex: none; width: 64px; height: 64px; margin-right: 16px; border-radius: 12px; }}
h2 {{ margin-top: 32px; }}
h3, p {{ margin: 0 0 6px; overflow-wrap: anywhere; }}
.meta {{ color: #a9b1c2; font-size: 14px; }}
.links a {{ display: inline-block; margin-right: 16px; padding: 4px 0; }}
@media (prefers-color-scheme: light) {{
  body {{ background: #f5f6fa; color: #1a1d24; }}
  code, li {{ background: #fff; }}
  a {{ color: #1a56c4; }}
  .meta {{ color: #596073; }}
}}
</style>
</head>
<body>
<h1>{title}</h1>
<p>En Payload Manager: <strong>Settings → Manage Sources → Add Source</strong>, y pega esta dirección:</p>
<code>{url}</code>
<h2>Payloads ({count})</h2>
<ul>
{items}
</ul>
</body>
</html>
'''


def catalog_url():
    owner, _, repo = os.environ.get('GITHUB_REPOSITORY', 'ImPixeluwu/ps5-payloads').partition('/')
    return f'https://{owner.lower()}.github.io/{repo}/{CATALOG_V2}'


def build_site(payloads):
    icons = json.loads(ICONS.read_text(encoding='utf-8'))['icons'] if ICONS.exists() else {}
    items = []
    for p in payloads:
        e = {k: html.escape(str(v), quote=True) for k, v in p.items()}
        icon = icons.get(p.get('icon_key'))
        image = f'<img src="{html.escape(icon, quote=True)}" alt="">' if icon else ''
        items.append(
            f'<li>{image}<div><h3>{e["name"]}</h3><p>{e["description"]}</p>'
            f'<p class="meta">{e["version"]} · {e["last_update"]} · {e["category"]} · {e["author"]}</p>'
            f'<p class="links"><a href="{e["url"]}">Descargar</a><a href="{e["source"]}">Repositorio</a></p>'
            '</div></li>')
    shutil.rmtree(SITE, ignore_errors=True)
    SITE.mkdir()
    (SITE / 'index.html').write_text(PAGE.format(
        title=html.escape(CATALOG_NAME), url=html.escape(catalog_url()),
        count=len(payloads), items='\n'.join(items)), encoding='utf-8')
    for path in (CATALOG, CATALOG_V2, ICONS):
        shutil.copyfile(path, SITE / path)


if __name__ == '__main__':
    sys.exit(update())
