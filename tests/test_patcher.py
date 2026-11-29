"""Exercise the player CLI with synthetic byte strings and the real delta codec."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]


class Installation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.package = self.work / 'standalone copy'
        self.package.mkdir()
        for path in PACKAGE.glob('*.py'):
            shutil.copyfile(path, self.package / path.name)
        (self.package / 'patches').mkdir()
        self.source = self.work / 'original file.bin'
        self.source.write_bytes(bytes(range(256)) * 80)
        self.original = self.source.read_bytes()
        self.output = self.work / 'Weeablo'
        self.result = self.original[:6000] + b'changed bytes' + self.original[6020:] + b'extension'
        target = self.work / 'expected'
        target.write_bytes(self.result)
        self.patch = self.package / 'patches' / 'example.vcdiff'
        subprocess.run(['xdelta3', '-D', '-A', '-e', '-s', self.source, target, self.patch],
                       check=True, env={k:v for k,v in os.environ.items() if k != 'XDELTA'})
        source_hash = hashlib.sha256(self.original).hexdigest()
        self.route = {'source_sha256': source_hash, 'basis': 'raw', 'basis_sha256': source_hash,
                      'filename': self.patch.name, 'sha256': hashlib.sha256(self.patch.read_bytes()).hexdigest()}
        self.manifest = {'schema': 1, 'version': '0.0.1', 'target': {
            'bytes': len(self.result), 'sha256': hashlib.sha256(self.result).hexdigest()},
            'patches': [self.route]}
        self.write_manifest()

    def write_manifest(self):
        (self.package / 'manifest.json').write_text(json.dumps(self.manifest))

    def cli(self, *args, expect=0, source=None, env=None):
        proc = subprocess.run([sys.executable, self.package / 'patcher.py', source or self.source, *args],
                              cwd=self.work, env=env, capture_output=True, text=True)
        self.assertEqual(proc.returncode, expect, proc.stderr)
        self.assertNotIn('Traceback', proc.stderr)
        self.assertEqual(self.original, self.source.read_bytes())
        self.assertFalse(list(self.work.glob('.weeablo-*')))
        return proc.stdout if expect == 0 else proc.stderr

    def test_install_with_spaces_and_reidentify_result(self):
        self.cli(env=dict(os.environ, XDELTA='-invalid-inherited-flag'))
        self.assertEqual((self.output / 'Weeablo.bin').read_bytes(), self.result)
        self.assertEqual((self.output / 'Weeablo.cue').read_bytes(),
                         b'FILE "Weeablo.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')
        self.assertEqual(len(list(self.output.iterdir())), 2)
        self.assertIn('already Weeablo', self.cli(source=self.output / 'Weeablo.bin'))

    def test_wrong_input_and_missing_input(self):
        wrong = self.work / 'other.bin'
        self.assertIn('Cannot find', self.cli(source=wrong, expect=1))
        wrong.write_bytes(b'wrong region')
        self.assertIn('SLPS-01416', self.cli(source=wrong, expect=1))
        self.assertFalse(self.output.exists())

    def test_existing_empty_directory_and_alternate_location(self):
        self.output.mkdir()
        self.assertIn('already exists', self.cli(expect=1))
        self.assertFalse(list(self.output.iterdir()))
        other = self.work / 'elsewhere' / 'installed'
        self.cli('--output', other)
        self.assertEqual((other / 'Weeablo.bin').read_bytes(), self.result)

    def test_output_aliases_input(self):
        self.assertIn('already exists', self.cli('--output', self.source, expect=1))

    def test_damaged_and_missing_patch(self):
        self.patch.write_bytes(self.patch.read_bytes()[:-1])
        self.assertIn('damaged', self.cli(expect=1))
        self.patch.unlink()
        self.assertIn('missing', self.cli(expect=1))
        self.assertFalse(self.output.exists())

    def test_bad_target_or_basis_digest_cleans_up(self):
        self.manifest['target']['sha256'] = '0' * 64
        self.write_manifest()
        self.assertIn('release checksum', self.cli(expect=1))
        self.route['basis_sha256'] = '0' * 64
        self.write_manifest()
        self.assertIn('source checksum', self.cli(expect=1))
        self.assertFalse(self.output.exists())

    def test_missing_decoder(self):
        self.assertIn('Install xdelta3', self.cli(expect=1, env=dict(os.environ, PATH='')))
        self.assertFalse(self.output.exists())

    def test_unknown_schema_and_unsafe_patch_name(self):
        self.route['filename'] = '../unexpected.vcdiff'
        self.write_manifest()
        self.assertIn('filename', self.cli(expect=1))
        self.manifest['schema'] = 2
        self.write_manifest()
        self.assertIn('different patcher', self.cli(expect=1))

    def test_packaged_release_assets(self):
        release = json.loads((PACKAGE / 'manifest.json').read_text())
        routes = release['patches']
        self.assertIn(release['original']['sha256'], [r['source_sha256'] for r in routes])
        self.assertEqual({r['filename'] for r in routes}, {p.name for p in (PACKAGE / 'patches').iterdir()})
        for r in routes:
            patch = PACKAGE / 'patches' / r['filename']
            self.assertEqual(hashlib.sha256(patch.read_bytes()).hexdigest(), r['sha256'])


if __name__ == '__main__':
    unittest.main()
