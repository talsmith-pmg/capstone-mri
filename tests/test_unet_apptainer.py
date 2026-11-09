"""Small contract tests: no container, network download, MRI data or inference."""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from capstone_mri.segmentation.resources import process_group_rss

spec = importlib.util.spec_from_file_location('unet_prepare', ROOT / 'scripts/prepare_unet_narval.py')
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)
launcher = runpy.run_path(str(ROOT / 'scripts/unet-apptainer'))


class ContainerContracts(unittest.TestCase):
    def test_rss_includes_container_child_and_excludes_other_groups(self):
        table = '100 20\n100 26000000\n200 99999999\n'
        with patch('capstone_mri.segmentation.resources.subprocess.run',
                   return_value=subprocess.CompletedProcess([], 0, table)):
            self.assertEqual(process_group_rss(100), 26000020 * 1024)
            self.assertGreater(process_group_rss(100), 24576 * 1024**2)

    def test_rss_sampling_failure_is_not_silently_ignored(self):
        with patch('capstone_mri.segmentation.resources.subprocess.run',
                   side_effect=subprocess.CalledProcessError(1, 'ps')):
            with self.assertRaises(subprocess.CalledProcessError):
                process_group_rss(100)

    def test_launcher_refuses_local_execution_before_touching_image(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, 'Slurm'):
                launcher['command']([])

    def test_invalid_checksum_sidecars_fail_before_archive_is_read(self):
        invalid = ['', ' \t\n', 'a' * 63, 'a' * 65, 'g' * 64,
                   'sha256:' + 'a' * 64, 'not-a-checksum  source.oci.tar\n']
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'source.oci.tar'
            sidecar = path.with_name(path.name + '.sha256')
            for content in invalid:
                with self.subTest(content=content):
                    sidecar.write_text(content)
                    with patch.object(prepare, 'sha256') as digest, \
                         patch.object(prepare, 'archive_manifest') as manifest:
                        with self.assertRaisesRegex(ValueError, 'expected 64 hexadecimal characters'):
                            prepare.verify_archive(path)
                        digest.assert_not_called()
                        manifest.assert_not_called()

    def test_invalid_checksum_sidecar_cli_reports_controlled_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'source.oci.tar'
            sidecar = path.with_name(path.name + '.sha256')
            for content in ('', ' \t\n', 'invalid  source.oci.tar\n'):
                with self.subTest(content=content):
                    sidecar.write_text(content)
                    result = subprocess.run(
                        [sys.executable, '-B', str(ROOT / 'scripts/prepare_unet_narval.py'),
                         'verify-archive', '--archive', str(path)],
                        capture_output=True, text=True)
                    self.assertEqual(result.returncode, 1)
                    self.assertIn('UNet preparation: Invalid OCI archive SHA256 sidecar:', result.stderr)
                    self.assertIn('expected 64 hexadecimal characters', result.stderr)
                    self.assertNotIn('Traceback', result.stderr)

    def test_checksum_mismatch_still_refuses_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'source.oci.tar'
            path.write_bytes(b'tiny checksum fixture, not a container')
            path.with_name(path.name + '.sha256').write_text('0' * 64 + '  source.oci.tar\n')
            with patch.object(prepare, 'archive_manifest') as manifest:
                with self.assertRaisesRegex(ValueError, 'transfer checksum differs'):
                    prepare.verify_archive(path)
                manifest.assert_not_called()

    def test_argument_and_bind_contract_without_launching_a_process(self):
        command = launcher['command']
        with tempfile.TemporaryDirectory(prefix='unet contract ') as tmp:
            root = Path(tmp).resolve()
            (root / 'scripts').mkdir()
            fake_script = root / 'scripts/unet-apptainer'
            fake_script.write_text('test launcher')
            (root / 'inputs').mkdir()
            run = root / 'outputs/segmentation/run test'
            run.mkdir(parents=True)
            runtime = root / 'tools/unet-studio-2025-09-05'
            runtime.mkdir(parents=True)
            (runtime / 'unet-studio.sif').write_bytes(b'small test fixture')
            identity = {'registry_digest': prepare.DIGEST,
                        'sif_sha256': prepare.sha256(runtime / 'unet-studio.sif'),
                        'launcher_sha256': prepare.sha256(fake_script)}
            (runtime / 'identity.json').write_text(json.dumps(identity))
            # Mock only command construction. No program or container is executed.
            env = {'SLURM_JOB_ID': 'test', 'SLURMD_NODENAME': 'test', 'SLURM_TMPDIR': tmp,
                   'OMP_NUM_THREADS': '1', 'SLURM_CPUS_PER_TASK': '1'}
            args = ['--action=evaluate', '--image=' + str(run / 'input/T1_RAS.nii.gz'),
                    '--network=' + str(root / 'inputs/model with spaces.net.gz'), '--device=cpu']
            with patch.dict(command.__globals__, {'PROJECT_ROOT': str(root), 'PINNED_SIF_SHA256': identity['sif_sha256']}), \
                 patch.dict(os.environ, env, clear=True), patch('platform.system', return_value='Linux'), \
                 patch('pathlib.Path.cwd', return_value=run), patch('shutil.which', return_value='/usr/bin/apptainer'):
                result = command(args)
                self.assertEqual(result[-len(args):], args)
                self.assertIn(f'{root / "inputs"}:{root / "inputs"}:ro', result)
                self.assertIn(f'{root / "outputs"}:{root / "outputs"}:rw', result)
                self.assertEqual(result[result.index('--pwd') + 1], str(run))
                self.assertIn('QT_QPA_PLATFORM=offscreen', result)
                self.assertNotIn('--nv', result)
                self.assertNotIn('--containall', result)
                (runtime / 'unet-studio.sif').write_bytes(b'changed')
                identity['sif_sha256'] = prepare.sha256(runtime / 'unet-studio.sif')
                (runtime / 'identity.json').write_text(json.dumps(identity))
                with self.assertRaisesRegex(RuntimeError, 'SIF checksum'):
                    command(args)

    def test_oci_manifest_identity_and_architecture(self):
        config = json.dumps({'os': 'linux', 'architecture': 'amd64'}).encode()
        config_sha = hashlib.sha256(config).hexdigest()
        manifest = json.dumps({'config': {'digest': 'sha256:' + config_sha}, 'layers': []}).encode()
        pin = 'sha256:' + hashlib.sha256(manifest).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            archive_path = Path(tmp) / 'fixture.tar'
            def make_archive(index_digest):
                entries = {'index.json': json.dumps({'manifests': [{'digest': index_digest}]}).encode(),
                           'blobs/sha256/' + pin.split(':')[1]: manifest,
                           'blobs/sha256/' + config_sha: config}
                with tarfile.open(archive_path, 'w') as archive:
                    for name, value in entries.items():
                        member = tarfile.TarInfo(name)
                        member.size = len(value)
                        archive.addfile(member, io.BytesIO(value))
            with patch.object(prepare, 'DIGEST', pin):
                make_archive(pin)
                self.assertEqual(prepare.archive_manifest(archive_path)['layers'], [])
                archive_sha = prepare.sha256(archive_path)
                sidecar = archive_path.with_name(archive_path.name + '.sha256')
                for content in (archive_sha + '  fixture.tar\n', archive_sha + '\n',
                                archive_sha.upper() + '  fixture.tar\n'):
                    with self.subTest(sidecar=content), patch('builtins.print'):
                        sidecar.write_text(content)
                        self.assertEqual(prepare.verify_archive(archive_path), archive_sha)
                make_archive('sha256:wrong')
                with self.assertRaisesRegex(ValueError, 'pinned image'):
                    prepare.archive_manifest(archive_path)


if __name__ == '__main__':
    unittest.main()
