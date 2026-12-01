import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


CHECKOUT = Path(__file__).resolve().parents[1]


class MakeWorkflowTests(unittest.TestCase):
    def test_portable_check_does_not_invoke_uv_and_uv_failure_is_not_masked(self):
        make = shutil.which('make')
        if not make:
            self.skipTest('make is not available')
        with tempfile.TemporaryDirectory() as tmp:
            python = Path(tmp) / 'python'
            python.write_text('#!/bin/sh\nexit 0\n', encoding='utf-8')
            python.chmod(0o755)
            env = {**os.environ, 'PATH': tmp}
            dry_portable = subprocess.run(
                [make, '-n', 'check', f'PYTHON={python}', 'UV=uv'],
                cwd=CHECKOUT, env=env, capture_output=True, text=True,
            )
            self.assertEqual(dry_portable.returncode, 0, dry_portable.stderr)
            self.assertIn(f'{python} -m unittest', dry_portable.stdout)
            self.assertIn(f'{python} -m kos validate', dry_portable.stdout)
            self.assertNotIn('uv run', dry_portable.stdout)
            dry_uv = subprocess.run(
                [make, '-n', 'check-uv', 'UV=uv'],
                cwd=CHECKOUT, env=env, capture_output=True, text=True,
            )
            self.assertEqual(dry_uv.returncode, 0, dry_uv.stderr)
            self.assertIn('uv run', dry_uv.stdout)
            self.assertIn('-m unittest', dry_uv.stdout)
            self.assertIn('-m kos validate', dry_uv.stdout)
            portable = subprocess.run(
                [make, 'check', f'PYTHON={python}', 'UV=uv'],
                cwd=CHECKOUT, env=env, capture_output=True, text=True,
            )
            self.assertEqual(portable.returncode, 0, portable.stderr)
            self.assertIn('-m unittest discover -s tests -v', portable.stdout)
            self.assertIn('-m kos validate', portable.stdout)
            missing = subprocess.run(
                [make, 'check-uv', 'UV=uv'],
                cwd=CHECKOUT, env=env, capture_output=True, text=True,
            )
            self.assertNotEqual(missing.returncode, 0)
            uv = Path(tmp) / 'uv'
            uv.write_text('#!/bin/sh\nexit 42\n', encoding='utf-8')
            uv.chmod(0o755)
            failing = subprocess.run(
                [make, 'check-uv', f'PYTHON={python}', 'UV=uv'],
                cwd=CHECKOUT, env=env, capture_output=True, text=True,
            )
            self.assertNotEqual(failing.returncode, 0)
            self.assertNotIn('-m kos validate', failing.stdout)


if __name__ == '__main__':
    unittest.main()
