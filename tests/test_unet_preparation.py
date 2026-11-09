"""Regression checks using tiny artifacts and mocked commands, never real images."""
from contextlib import ExitStack
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('prepare_under_test', ROOT / 'scripts/prepare_unet_narval.py')
prep = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prep)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.runtime = self.root / 'tools/unet-studio-2025-09-05'
        self.runtime.mkdir(parents=True)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(prep, 'ROOT', self.root))
        self.stack.enter_context(patch.object(prep, 'RUNTIME', self.runtime))

    def fixture(self):
        for name in ('scripts', 'configs/segmentation'):
            (self.root / name).mkdir(parents=True, exist_ok=True)
        (self.root / 'scripts/unet-apptainer').write_bytes((ROOT / 'scripts/unet-apptainer').read_bytes())
        cfg = json.loads((ROOT / 'configs/segmentation/narval.example.json').read_text())
        (self.root / 'configs/segmentation/narval.example.json').write_text(json.dumps(cfg))
        sif = self.runtime / 'unet-studio.sif'
        sif.write_bytes(b'not an image: tiny test fixture')
        receipt = {'registry_digest': prep.DIGEST, 'registry_source': prep.SOURCE,
                   'sif_sha256': prep.sha256(sif), 'inner_executable_sha256': prep.INNER_SHA,
                   'oci_archive_sha256': 'a' * 64, 'preparation_script_sha256': 'b' * 64,
                   'apptainer': 'apptainer version 1.3.5'}
        prep.write_json(self.runtime / 'conversion.json', receipt)
        config = dict(cfg, executable=str(self.runtime / 'unet-apptainer'),
                      output_root=str(self.root / 'outputs/segmentation'))
        self.stack.enter_context(patch.object(prep, 'input_config', return_value=config))
        return sif, receipt

    def test_atomic_publication_leaves_no_destination_on_link_failure(self):
        target = self.runtime / 'identity.json'
        with patch.object(prep.os, 'link', side_effect=OSError('simulated interruption')):
            with self.assertRaises(OSError):
                prep.write_json(target, {'a': 1})
        self.assertFalse(target.exists())
        self.assertEqual(list(self.runtime.iterdir()), [])

    def test_recover_missing_identity_after_launcher_publication(self):
        sif, receipt = self.fixture()
        # Stop after launcher publication, before identity creation.
        with patch.object(prep, 'write_json', side_effect=OSError('interrupted')):
            with self.assertRaises(OSError):
                prep.finish_metadata(sif, receipt)
        self.assertTrue((self.runtime / 'unet-apptainer').is_file())
        with patch.object(prep.subprocess, 'run') as run:
            prep.finish_metadata(sif, receipt)
            cfg_path = self.root / 'configs/segmentation/narval.local.json'
            cfg = json.loads(cfg_path.read_text())
            generated = Path(cfg['executable'])
            self.assertEqual(cfg['executable_sha256'], prep.sha256(generated))
            self.assertEqual(cfg['container']['sif_sha256'], receipt['sif_sha256'])
            self.assertEqual(runpy.run_path(str(generated))['PINNED_SIF_SHA256'], receipt['sif_sha256'])
            self.assertTrue(os.access(generated, os.X_OK))
            snapshot = cfg_path.read_bytes()
            prep.finish_metadata(sif, receipt)
            self.assertEqual(cfg_path.read_bytes(), snapshot)
            self.assertNotIn('--run', run.call_args.args[0])

    def test_recover_config_generation_interruption(self):
        sif, receipt = self.fixture()
        real_write = prep.write_json
        def interrupt(path, value):
            if path.name == 'narval.local.json':
                raise OSError('interrupted before config publication')
            real_write(path, value)
        with patch.object(prep, 'write_json', side_effect=interrupt):
            with self.assertRaises(OSError):
                prep.finish_metadata(sif, receipt)
        self.assertTrue((self.runtime / 'identity.json').exists())
        with patch.object(prep.subprocess, 'run'):
            prep.finish_metadata(sif, receipt)
        self.assertTrue((self.root / 'configs/segmentation/narval.local.json').is_file())

    def test_invalid_metadata_and_changed_sif_are_not_overwritten(self):
        sif, receipt = self.fixture()
        identity = self.runtime / 'identity.json'
        identity.write_text('{partial invalid JSON')
        with self.assertRaisesRegex(ValueError, 'differs'):
            prep.finish_metadata(sif, receipt)
        self.assertEqual(identity.read_text(), '{partial invalid JSON')
        sif.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'SIF checksum'):
            prep.finish_metadata(sif, receipt)
        self.assertEqual(sif.read_bytes(), b'changed')

    def test_recover_does_not_convert_or_accept_orphan_sif(self):
        sif, receipt = self.fixture()
        # Mock the compute boundary only; no actual process/container is started.
        with patch.object(prep, 'require_compute'), patch.object(prep, 'verify_archive', return_value='a' * 64), \
             patch.object(prep, 'local_disk', return_value=self.root), patch.object(prep, 'check_sif') as check, \
             patch.object(prep.subprocess, 'check_output', return_value='apptainer version 1.3.5'), \
             patch.object(prep.subprocess, 'run') as run:
            prep.recover(Path('fixture.oci.tar'))
            check.assert_called_once()
            self.assertEqual(run.call_count, 1)  # Adapter preflight only, never build.
            (self.runtime / 'conversion.json').unlink()
            with self.assertRaisesRegex(ValueError, 'orphan SIF'):
                prep.recover(Path('fixture.oci.tar'))

    def test_recover_complete_partial_sif_and_refuse_corrupt_partial(self):
        sif, receipt = self.fixture()
        partial = self.runtime / 'unet-studio.sif.partial'
        sif.rename(partial)
        with patch.object(prep, 'require_compute'), patch.object(prep, 'verify_archive', return_value='a' * 64), \
             patch.object(prep, 'local_disk', return_value=self.root), patch.object(prep, 'check_sif'), \
             patch.object(prep.subprocess, 'check_output', return_value='apptainer version 1.3.5'), \
             patch.object(prep.subprocess, 'run'):
            prep.recover(Path('fixture.oci.tar'))
            self.assertEqual(prep.sha256(sif), receipt['sif_sha256'])
            self.assertFalse(partial.exists())
            partial.write_bytes(b'corrupt partial')
            with self.assertRaisesRegex(ValueError, 'Partial SIF copy is invalid'):
                prep.recover(Path('fixture.oci.tar'))
            self.assertEqual(partial.read_bytes(), b'corrupt partial')

    def test_invalid_existing_local_config_is_not_overwritten(self):
        sif, receipt = self.fixture()
        config = self.root / 'configs/segmentation/narval.local.json'
        config.write_text('{interrupted old non-atomic config')
        with self.assertRaisesRegex(ValueError, 'Existing artifact differs'):
            prep.finish_metadata(sif, receipt)
        self.assertEqual(config.read_text(), '{interrupted old non-atomic config')

    def test_compressor_config_preserves_site_settings_and_sets_supported_limits(self):
        text = 'allow setuid = no\nmksquashfs mem = 1G\nmksquashfs procs = 0\n'
        cmd = prep.conversion_command(self.root, self.root / 'result.sif', self.root / 'source.tar',
                                      {'suid_install': False}, text)
        self.assertEqual(cmd[:2], ['apptainer', '--config'])
        settings = prep.config_settings(Path(cmd[2]).read_text())
        self.assertEqual(settings['allow setuid'], 'no')
        self.assertEqual(settings['mksquashfs mem'], '8G')
        self.assertEqual(settings['mksquashfs procs'], '4')
        self.assertNotIn('--mksquashfs-args', cmd)  # Not a 1.3.5 option.

    def test_setuid_site_limits_fail_closed(self):
        for settings in ({}, {'mksquashfs mem': '64G', 'mksquashfs procs': '4'},
                         {'mksquashfs mem': '8G', 'mksquashfs procs': '0'}):
            with self.assertRaisesRegex(RuntimeError, 'support-approved'):
                prep.require_site_limits(settings)
        prep.require_site_limits({'mksquashfs mem': '1024M', 'mksquashfs procs': '2'})

    def test_effective_configuration_inspection_is_read_only(self):
        conf = self.root / 'site.conf'
        conf.write_text('mksquashfs mem = 2G\nmksquashfs procs = 4\n')
        before = conf.read_bytes()
        outputs = ['apptainer version 1.3.5', f'APPTAINER_CONF_FILE={conf}\nAPPTAINER_SUID_INSTALL=1\n']
        with patch.object(prep.subprocess, 'check_output', side_effect=outputs):
            info, _ = prep.inspect_conversion()
        self.assertTrue(info['suid_install'])
        self.assertEqual(conf.read_bytes(), before)


class EnvironmentSafetyTests(unittest.TestCase):
    def probe(self, failure):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / 'scripts').mkdir()
            script = tmp / 'scripts/setup-narval-env.sh'
            script.write_bytes((ROOT / 'scripts/setup-narval-env.sh').read_bytes())
            commands = tmp / 'bin'
            commands.mkdir()
            log = tmp / 'calls'
            (commands / 'uname').write_text('#!/bin/sh\necho Linux\n')
            # Fake module Python logs calls; it never invokes pip or installs anything.
            python = commands / 'python'
            python.write_text('#!/bin/bash\necho "python $*" >> "$TEST_LOG"\n'
                              'if [[ "$TEST_FAILURE" == interpreter ]]; then exit 9; fi\n'
                              'if [[ "$*" == *virtualenv* ]]; then\n'
                              ' if [[ "$TEST_FAILURE" != venv ]]; then exit 8; fi\n'
                              ' mkdir -p "$CAPSTONE_ENV/bin"\n'
                              ' printf \'#!/bin/bash\\necho "venv check" >> "$TEST_LOG"\\nexit 9\\n\' > "$CAPSTONE_ENV/bin/python"\n'
                              ' chmod +x "$CAPSTONE_ENV/bin/python"\n'
                              ' exit 0\nfi\ncat >/dev/null\n')
            for p in commands.iterdir(): p.chmod(0o755)
            init = tmp / 'bash-env'
            init.write_text('module() {\n echo "module $*" >> "$TEST_LOG"\n'
                            ' if [[ "$TEST_FAILURE" == module && "$1" == load ]]; then return 7; fi\n return 0;\n}\n')
            env = dict(os.environ, PATH=str(commands) + ':' + os.environ['PATH'],
                       BASH_ENV=str(init), CAPSTONE_PYTHON_MODULE='python/3.11.5',
                       CAPSTONE_ENV=str(tmp / 'new-env'), TEST_LOG=str(log), TEST_FAILURE=failure)
            env.pop('SLURMD_NODENAME', None)
            result = subprocess.run(['bash', str(script)], env=env, text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            calls = log.read_text()
            self.assertNotIn('-m pip', calls)
            return calls

    def test_module_load_failure_prevents_python_and_installation(self):
        self.assertNotIn('python -I', self.probe('module'))

    def test_wrong_module_interpreter_prevents_creation_and_installation(self):
        self.assertNotIn('virtualenv --no-download', self.probe('interpreter'))

    def test_virtualenv_failure_never_falls_back_to_host_pip(self):
        self.assertIn('virtualenv --no-download', self.probe('virtualenv'))

    def test_unverified_virtualenv_interpreter_prevents_installation(self):
        self.assertIn('venv check', self.probe('venv'))


if __name__ == '__main__':
    unittest.main()
