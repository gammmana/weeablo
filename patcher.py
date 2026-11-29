#!/usr/bin/env python3
"""Install Weeablo into a new directory. Requires Python 3.11+ and xdelta3."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import retail

ROOT = Path(__file__).resolve().parent
CUE = 'FILE "Weeablo.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def xdelta(*args):
    executable = shutil.which('xdelta3')
    if not executable:
        raise ValueError('Install xdelta3 and add it to PATH. See the installation section in README.md.')
    env = os.environ.copy()
    env.pop('XDELTA', None)
    subprocess.run([executable, *args], check=True, env=env)


def install(source, output, root=ROOT):
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    if manifest['schema'] != 1:
        raise ValueError('This manifest needs a different patcher version.')
    target = manifest['target']
    if not source.is_file():
        raise ValueError(f'Cannot find the input BIN: {source}')
    actual = digest(source)
    if actual == target['sha256']:
        print(f"This BIN is already Weeablo {manifest['version']}.")
        return
    route = next((r for r in manifest['patches'] if r['source_sha256'] == actual), None)
    if route is None:
        raise ValueError(f'Unsupported disc (SHA-256 {actual}). Supply an unmodified Japanese '
                         'SLPS-01416 raw BIN. A CUE, CHD or another region will not match.')
    if not re.fullmatch(r'[a-zA-Z0-9_-][a-zA-Z0-9._-]*\.vcdiff', route['filename']):
        raise ValueError('Invalid patch filename in manifest.')
    patch = root / 'patches' / route['filename']
    if not patch.is_file() or digest(patch) != route['sha256']:
        raise ValueError('Release patch missing or damaged. Restore the matching patches folder and manifest.')
    if output.exists() or output.is_symlink():
        raise ValueError(f'Output already exists: {output}. Choose a new folder with --output.')
    if route['basis'] not in ('slps-01416-v1', 'raw'):
        raise ValueError('Unknown source preparation recipe. Use the patcher supplied with this release.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.weeablo-', dir=output.parent) as work:
        work = Path(work)
        basis = source.resolve()
        if route['basis'] == 'slps-01416-v1':
            print('Verified Japanese disc. Preparing text, graphics and sound from your BIN…', flush=True)
            basis = work / 'basis.bin'
            retail.prepare(source, basis)
        if digest(basis) != route['basis_sha256']:
            raise ValueError('Prepared source checksum mismatch. Use the files from one release together.')
        ready = work / 'ready'
        ready.mkdir()
        result = ready / 'Weeablo.bin'
        xdelta('-d', '-D', '-R', '-s', basis, patch.resolve(), result)
        if result.stat().st_size != target['bytes'] or digest(result) != target['sha256']:
            raise ValueError('Patched BIN failed its release checksum. No installation was created.')
        (ready / 'Weeablo.cue').write_text(CUE, encoding='ascii', newline='\n')
        # Publish the pair with one same-volume rename. Windows rename refuses
        # an existing destination. POSIX needs an exclusive empty reservation.
        if os.name == 'nt':
            ready.rename(output)
        else:
            output.mkdir()
            try:
                ready.replace(output)
            except OSError:
                output.rmdir()
                raise
    print(f"Verified Weeablo {manifest['version']}. Open {output / 'Weeablo.cue'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path, help='original Japanese retail BIN')
    parser.add_argument('--output', type=Path, help='new folder (default: Weeablo beside the input BIN)')
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        parser.exit(1, 'Weeablo requires Python 3.11 or later.\n')
    try:
        install(args.image, args.output or args.image.parent / 'Weeablo')
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'Weeablo: {error}\n')


if __name__ == '__main__':
    main()
