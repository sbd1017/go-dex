#!/usr/bin/env python3
"""Fetch the Scrapbook's actual stamp artwork into the existing private sprite directory.

Images are not committed. Sources are listed in data/stamp-art.json (PokeMiners' game asset
mirror and the official Pokémon Local Acts Poké Lid catalogue). Run this before deploying with scripts/deploy.sh --sprites. Missing images retain
an accessible stamp placeholder. This command never changes collection records.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path, PurePosixPath
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
PREFIXES = ('https://raw.githubusercontent.com/PokeMiners/pogo_assets/master/Images/StampRally/',
            'https://local.pokemon.jp/img/p/manhole/')
PNG = b'\x89PNG\r\n\x1a\n'
LIMIT = 4 * 1024 * 1024


def wanted(doc):
    files = set()
    for rally in doc['rallies']:
        if rally.get('image'):
            files.add(rally['image'])
        for group in rally['groups']:
            for stamp in group['stamps']:
                if stamp.get('image'):
                    files.add(stamp['image'])
    return sorted(files)


def fetch(file, url, dest):
    path = PurePosixPath(file)
    if path.is_absolute() or '..' in path.parts or path.suffix != '.png' or not url.startswith(PREFIXES):
        raise ValueError(f'Invalid stamp asset: {file}')
    out = dest.joinpath(*path.parts)
    if not out.resolve().is_relative_to(dest.resolve()):
        raise ValueError(f'Asset path escapes destination: {file}')
    if out.exists() and out.read_bytes().startswith(PNG):
        return 'cached', file
    request = urllib.request.Request(url, headers={'User-Agent': 'godex-stamp-art/1.0'})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = response.read(LIMIT + 1)
    if len(data) > LIMIT or not data.startswith(PNG):
        raise ValueError(f'Invalid PNG: {file}')
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_suffix('.part')
    part.write_bytes(data)
    part.replace(out)
    return 'downloaded', file


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dest', type=Path, default=ROOT / 'media/sprites/stamps')
    args = parser.parse_args()
    doc = json.loads((ROOT / 'data/rallies.json').read_text())
    manifest = json.loads((ROOT / 'data/stamp-art.json').read_text())['assets']
    files = wanted(doc)
    absent = set(files) - manifest.keys()
    if absent:
        parser.error(f'Missing asset sources: {sorted(absent)}')
    def one(file):
        try:
            return fetch(file, manifest[file]['url'], args.dest)
        except (OSError, ValueError, urllib.error.URLError) as exc:
            return 'failed', f'{file}: {exc}'
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(one, files))
    for status, file in results:
        if status == 'failed':
            print(f'{status}: {file}')
    print(', '.join(f'{sum(s == status for s, _ in results)} {status}' for status in ('downloaded', 'cached', 'failed')))
    return int(any(s == 'failed' for s, _ in results))


if __name__ == '__main__':
    raise SystemExit(main())
