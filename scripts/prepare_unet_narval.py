#!/usr/bin/env python3
"""Explicit fetch (workstation) or offline build (Slurm). Never runs inference."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DIGEST = 'sha256:f356f3848ffb51d7ccaac6eb65d7df87bbbcdd3c0559595b29fe9f06f368e5f6'
SOURCE = 'docker://docker.io/dsistudio/unetstudio@' + DIGEST
INNER = '/opt/unet-studio/unet_studio'
INNER_SHA = 'edc349aaab22402905090b5ccb5a5f173e296edc4bc40bda15b68c1bcd14a2a7'
T1_SHA = '4b89599f9c12626e2b6a5d55d7711cf94ec589374cfa8d861f8fe829b178e602'
MODEL_SHA = '63cb5871b34c5e0e21f7991ad4abce7be8245ad0cfcc3eea1da1ed0007b6bd86'
RUNTIME = ROOT / 'tools/unet-studio-2025-09-05'
ARCHIVE = RUNTIME / 'source.oci.tar'


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def publish_exact(path, content, mode=0o600):
    """Atomic, no-clobber publication; accept an existing identical regular file."""
    if path.is_symlink():
        raise ValueError(f'Refusing symlink artifact: {path}')
    if path.exists():
        if not path.is_file() or path.read_bytes() != content:
            raise ValueError(f'Existing artifact differs; inspect without overwriting: {path}')
        if mode & 0o111 and not os.access(path, os.X_OK):
            raise ValueError(f'Existing launcher is not executable: {path}')
        return
    fd, name = tempfile.mkstemp(prefix='.' + path.name + '-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        os.link(name, path)  # Unlike replace/rename, cannot overwrite a competing writer.
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(name).unlink(missing_ok=True)


def write_json(path, value):
    publish_exact(path, (json.dumps(value, indent=2) + '\n').encode())


def config_settings(text):
    settings = {}
    for line in text.splitlines():
        line = line.split('#', 1)[0].strip()
        if '=' in line:
            key, value = map(str.strip, line.split('=', 1))
            key = ' '.join(key.split())
            if key in settings:
                # These two directives are scalars; reject ambiguity before conversion.
                if key in ('mksquashfs mem', 'mksquashfs procs'):
                    raise ValueError('Duplicate setting: ' + key)
            settings[key] = value
    return settings


def inspect_conversion():
    """Read installed settings only; never converts an image or starts a container."""
    version = subprocess.check_output(['apptainer', '--version'], text=True).strip()
    if version != 'apptainer version 1.3.5':
        raise RuntimeError('Expected Apptainer 1.3.5, got ' + version)
    buildcfg = dict(line.split('=', 1) for line in subprocess.check_output(
        ['apptainer', 'buildcfg'], text=True).splitlines() if '=' in line)
    for key in ('APPTAINER_CONF_FILE', 'APPTAINER_SUID_INSTALL'):
        if key not in buildcfg:
            raise RuntimeError(f'Cannot establish {key}; obtain the effective configuration from support')
    conf = Path(buildcfg['APPTAINER_CONF_FILE'])
    text = conf.read_text()
    settings = config_settings(text)
    suid = buildcfg['APPTAINER_SUID_INSTALL']
    if suid not in ('0', '1'):
        raise ValueError('Unknown APPTAINER_SUID_INSTALL value')
    result = {'config_path': str(conf), 'config_sha256': sha256(conf), 'suid_install': suid == '1',
              'site_mksquashfs_mem': settings.get('mksquashfs mem', 'unset'),
              'site_mksquashfs_procs': settings.get('mksquashfs procs', '0'),
              'conversion_cache_limit': '8G', 'conversion_cpu_limit': 4}
    # --config is rejected for non-root users of a setuid installation in 1.3.5.
    if result['suid_install']:
        result['method'] = 'existing bounded site configuration'
    else:
        result['method'] = 'job-local configuration copy with 8G / 4 processors'
    print(json.dumps(result), flush=True)
    if result['suid_install']:
        require_site_limits(settings)
    return result, text


def require_site_limits(settings):
    mem = settings.get('mksquashfs mem', '')
    match = re.fullmatch(r'([1-9][0-9]*)([KMG])', mem, re.IGNORECASE)
    units = {'K': 1024, 'M': 1024**2, 'G': 1024**3}
    procs = settings.get('mksquashfs procs', '0')
    if not match or int(match[1]) * units[match[2].upper()] > 8 * 1024**3 or not procs.isdigit() or not 1 <= int(procs) <= 4:
        raise RuntimeError('Setuid installation needs support-approved site settings: '
                           'mksquashfs mem <= 8G and 1 <= mksquashfs procs <= 4. '
                           'Unset/default limits are not accepted; no conversion started.')


def conversion_command(work, local_sif, archive, info, text):
    args = ['apptainer']
    if not info['suid_install']:
        # Preserve all site directives except the two supported compressor limits.
        lines = [line for line in text.splitlines()
                 if ' '.join(line.split('#', 1)[0].split('=', 1)[0].split()) not in ('mksquashfs mem', 'mksquashfs procs')]
        conf = work / 'apptainer.conf'
        conf.write_text('\n'.join(lines) + '\nmksquashfs mem = 8G\nmksquashfs procs = 4\n')
        args += ['--config', str(conf)]
    return args + ['build', '--disable-cache', str(local_sif), 'oci-archive://' + str(archive.resolve())]


@contextmanager
def preparation_lock():
    import fcntl
    RUNTIME.mkdir(parents=True, exist_ok=True)
    with (RUNTIME / '.prepare.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def archive_manifest(path):
    """Check the single OCI image's identity/platform without extracting layers."""
    with tarfile.open(path, 'r:') as archive:
        def read(name):
            member = archive.getmember(name)
            if not member.isfile() or member.size > 1024 * 1024:
                raise ValueError('Invalid OCI metadata entry: ' + name)
            return archive.extractfile(member).read()
        index = json.loads(read('index.json'))
        manifests = index['manifests']
        if len(manifests) != 1 or manifests[0]['digest'] != DIGEST:
            raise ValueError('Archive does not reference exactly the pinned image')
        raw = read('blobs/sha256/' + DIGEST.split(':')[1])
        if 'sha256:' + hashlib.sha256(raw).hexdigest() != DIGEST:
            raise ValueError('Manifest content differs from the registry digest')
        manifest = json.loads(raw)
        config_digest = manifest['config']['digest']
        if not config_digest.startswith('sha256:'):
            raise ValueError('Unexpected OCI config digest algorithm')
        config_raw = read('blobs/sha256/' + config_digest.split(':')[1])
        if 'sha256:' + hashlib.sha256(config_raw).hexdigest() != config_digest:
            raise ValueError('OCI configuration checksum differs')
        config = json.loads(config_raw)
        if (config['os'], config['architecture']) != ('linux', 'amd64'):
            raise ValueError('Expected a Linux/AMD64 image')
        return manifest


def verify_archive(path):
    sidecar = path.with_name(path.name + '.sha256')
    fields = sidecar.read_text().split()
    if not fields or not re.fullmatch(r'[0-9a-fA-F]{64}', fields[0]):
        raise ValueError(f'Invalid OCI archive SHA256 sidecar: {sidecar}; expected 64 hexadecimal characters')
    checksum = fields[0].lower()
    actual = sha256(path)
    if checksum != actual:
        raise ValueError('OCI archive transfer checksum differs')
    manifest = archive_manifest(path)
    print(json.dumps({'source': SOURCE, 'archive_sha256': actual,
                      'compressed_layer_gib': round(sum(x['size'] for x in manifest['layers']) / 2**30, 3)}))
    return actual


def fetch(path):
    # skopeo copies compressed OCI blobs; it does not execute or unpack the image.
    if os.environ.get('SLURMD_NODENAME'):
        raise RuntimeError('Fetch on an internet-connected workstation, not a Narval compute node')
    if not shutil.which('skopeo'):
        raise RuntimeError('Install skopeo on the transfer workstation first; see NARVAL_APPTAINER.md')
    if path.exists() or path.with_name(path.name + '.sha256').exists():
        raise FileExistsError('Archive/checksum already exists; choose a new path instead of overwriting')
    path.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(path.parent).free < 30 * 2**30:
        raise RuntimeError('Allow at least 30 GiB free for archive and temporary transfer files')
    with tempfile.TemporaryDirectory(prefix='oci-fetch-', dir=path.parent) as work:
        env = dict(os.environ, TMPDIR=work)
        subprocess.run(['skopeo', '--override-os', 'linux', '--override-arch', 'amd64',
                        'copy', '--preserve-digests', SOURCE, 'oci-archive:' + str(path)], env=env, check=True)
    archive_manifest(path)
    with path.with_name(path.name + '.sha256').open('x') as stream:
        stream.write(sha256(path) + '  ' + path.name + '\n')
    print('Downloaded OCI archive only; no conversion or inference performed.')


def require_compute():
    if platform.system() != 'Linux' or not all(os.environ.get(k) for k in ('SLURM_JOB_ID', 'SLURMD_NODENAME', 'SLURM_TMPDIR')):
        raise RuntimeError('Preparation requires an allocated Linux Slurm compute job')
    if platform.machine() != 'x86_64':
        raise RuntimeError('The pinned image requires an x86_64 compute node')


def input_config():
    cfg = json.loads((ROOT / 'configs/segmentation/narval.example.json').read_text())
    cfg.update(t1=str(ROOT / 'inputs/Mono20221220_Dec_78dir/Mono20221220_gslider_78dir_t1.nii.gz'),
               model=str(ROOT / 'inputs/models/unet_studio/rhesus.t1w.seg5.net.gz'),
               executable=str(RUNTIME / 'unet-apptainer'),
               output_root=str(ROOT / 'outputs/segmentation'))
    for key, expected in (('t1', T1_SHA), ('model', MODEL_SHA)):
        if sha256(cfg[key]) != expected:
            raise ValueError(key + ' checksum differs from the verified input')
    return cfg


def clean_environment(work):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(('APPTAINER_', 'APPTAINERENV_', 'SINGULARITY_', 'SINGULARITYENV_'))}
    for variable, directory in [('APPTAINER_CACHEDIR', 'cache'), ('APPTAINER_TMPDIR', 'tmp'),
                                ('TMPDIR', 'tmp'), ('XDG_CACHE_HOME', 'xdg-cache')]:
        (work / directory).mkdir(exist_ok=True)
        env[variable] = str(work / directory)
    return env


def check_sif(sif, work, env):
    base = ['apptainer', 'exec', '--cleanenv', '--contain', '--no-mount', 'hostfs,bind-paths',
            '--workdir', str(work), '--pwd', '/tmp', '--env', 'QT_QPA_PLATFORM=offscreen', str(sif)]
    actual = subprocess.check_output(base + ['sha256sum', INNER], env=env, text=True, timeout=30).split()[0]
    if actual != INNER_SHA:
        raise ValueError('Inner UNet-Studio executable checksum differs from the historical pin')
    libraries = subprocess.check_output(base + ['ldd', INNER], env=env, text=True,
                                        stderr=subprocess.STDOUT, timeout=30)
    print(libraries, flush=True)
    if 'not found' in libraries:
        raise RuntimeError('Unresolved shared libraries; stop before model loading')
    # argc > 2 selects CLI mode. --help alone can open a GUI in this historical build.
    probe = subprocess.run(base + [INNER, '--action=evaluate', '--device=cpu'],
                           env=env, text=True, capture_output=True, timeout=30)
    print(probe.stdout + probe.stderr, flush=True)
    if probe.returncode != 1 or 'please specify --network' not in probe.stdout + probe.stderr:
        raise RuntimeError('Unexpected CLI startup result; no model or image was supplied')


def read_receipt(path):
    if path.is_symlink():
        raise ValueError('Refusing a symlink conversion receipt')
    receipt = json.loads(path.read_text())
    if receipt.get('registry_digest') != DIGEST or receipt.get('registry_source') != SOURCE or receipt.get('inner_executable_sha256') != INNER_SHA:
        raise ValueError('Conversion receipt has an unexpected image or executable pin')
    for key in ('sif_sha256', 'oci_archive_sha256', 'preparation_script_sha256'):
        if not re.fullmatch(r'[0-9a-f]{64}', receipt.get(key, '')):
            raise ValueError('Invalid conversion receipt checksum: ' + key)
    if receipt.get('apptainer') != 'apptainer version 1.3.5':
        raise ValueError('Unexpected conversion receipt Apptainer version')
    return receipt


def finish_metadata(sif, receipt):
    if sha256(sif) != receipt['sif_sha256']:
        raise ValueError('SIF checksum differs from the durable conversion receipt')
    template = (ROOT / 'scripts/unet-apptainer').read_text()
    for sentinel in ('PROJECT_ROOT = None\n', 'PINNED_SIF_SHA256 = None\n'):
        if template.count(sentinel) != 1:
            raise ValueError('Launcher template marker missing or ambiguous: ' + sentinel.strip())
    generated = template.replace('PROJECT_ROOT = None\n', f'PROJECT_ROOT = {str(ROOT)!r}\n')
    generated = generated.replace('PINNED_SIF_SHA256 = None\n', f"PINNED_SIF_SHA256 = {receipt['sif_sha256']!r}\n")
    cfg = input_config()
    launcher = Path(cfg['executable'])
    publish_exact(launcher, generated.encode(), 0o755)
    identity = dict(receipt, launcher_sha256=sha256(launcher),
                    launcher_template_sha256=sha256(ROOT / 'scripts/unet-apptainer'))
    write_json(RUNTIME / 'identity.json', identity)
    cfg.update(executable_sha256=identity['launcher_sha256'], container=identity,
               status='Container startup checked; model loading, inference and anatomical QC pending.')
    config_path = ROOT / 'configs/segmentation/narval.local.json'
    write_json(config_path, cfg)
    Path(cfg['output_root']).mkdir(parents=True, exist_ok=True)
    print(f'Prepared {sif}\nConfig: {config_path}', flush=True)
    subprocess.run([os.sys.executable, '-m', 'capstone_mri.segmentation.unet_studio',
                    '--config', str(config_path)], check=True)


def local_disk():
    local = Path(os.environ['SLURM_TMPDIR']).resolve()
    fs_type = subprocess.check_output(['stat', '-f', '-c', '%T', str(local)], text=True).strip().lower()
    if any(x in fs_type for x in ('lustre', 'gpfs', 'nfs', 'tmpfs')):
        raise RuntimeError('SLURM_TMPDIR must be node-local disk, not ' + fs_type)
    return local


def build(path):
    require_compute()
    if int(os.environ.get('SLURM_CPUS_PER_TASK', '0')) < 4 or int(os.environ.get('SLURM_MEM_PER_NODE', '0')) < 32768:
        raise RuntimeError('Conversion requires at least 4 allocated CPUs and --mem=32G')
    info, text = inspect_conversion()  # Refuse unsafe/unknown settings before unpacking anything.
    input_config()
    with preparation_lock():
        sif = RUNTIME / 'unet-studio.sif'
        receipt_path = RUNTIME / 'conversion.json'
        if any(p.exists() or p.is_symlink() for p in (sif, receipt_path, RUNTIME / 'unet-studio.sif.partial')):
            raise FileExistsError('Preparation artifacts exist; use recover with the original archive, not build')
        archive_sha = verify_archive(path)
        local = local_disk()
        if shutil.disk_usage(local).free < 150 * 2**30:
            raise RuntimeError('Less than 150 GiB free on node-local disk; review conversion capacity')
        if shutil.disk_usage(RUNTIME).free < 30 * 2**30:
            raise RuntimeError('Less than 30 GiB filesystem free for final SIF; also check user quota')
        with tempfile.TemporaryDirectory(prefix='unet-prepare-', dir=local) as work_name:
            work = Path(work_name)
            env = clean_environment(work)
            local_sif = work / 'unet-studio.sif'
            subprocess.run(conversion_command(work, local_sif, path, info, text), env=env, check=True)
            check_sif(local_sif, work, env)
            receipt = {'registry_digest': DIGEST, 'registry_source': SOURCE,
                       'oci_archive_sha256': archive_sha, 'sif_sha256': sha256(local_sif),
                       'inner_executable_sha256': INNER_SHA,
                       'preparation_script_sha256': sha256(Path(__file__)),
                       'apptainer': 'apptainer version 1.3.5', 'conversion_limits': info,
                       'job_id': os.environ['SLURM_JOB_ID'],
                       'prepared_utc': datetime.now(timezone.utc).isoformat(),
                       'validation': 'inner hash, ldd and CLI startup only; model loading/inference pending'}
            # The durable receipt precedes SIF publication, so an interrupted copy is recoverable.
            write_json(receipt_path, receipt)
            partial = RUNTIME / 'unet-studio.sif.partial'
            with partial.open('xb') as output, local_sif.open('rb') as source:
                shutil.copyfileobj(source, output)
                output.flush()
                os.fsync(output.fileno())
            if sha256(partial) != receipt['sif_sha256']:
                raise ValueError('SIF copy checksum differs from the conversion receipt')
            os.link(partial, sif)
            partial.unlink()
        finish_metadata(sif, receipt)


def recover(path):
    require_compute()
    if subprocess.check_output(['apptainer', '--version'], text=True).strip() != 'apptainer version 1.3.5':
        raise RuntimeError('Recovery requires Apptainer 1.3.5')
    with preparation_lock():
        receipt_path = RUNTIME / 'conversion.json'
        if not receipt_path.is_file():
            raise ValueError('No durable conversion receipt; an orphan SIF cannot be silently adopted')
        receipt = read_receipt(receipt_path)
        if verify_archive(path) != receipt['oci_archive_sha256']:
            raise ValueError('Recovery archive differs from the conversion receipt')
        sif = RUNTIME / 'unet-studio.sif'
        partial = RUNTIME / 'unet-studio.sif.partial'
        if partial.exists() and (partial.is_symlink() or sha256(partial) != receipt['sif_sha256']):
            raise ValueError('Partial SIF copy is invalid; refusing to overwrite or adopt it')
        if not sif.exists():
            if not partial.is_file() or sha256(partial) != receipt['sif_sha256']:
                raise ValueError('No complete, verified SIF copy; retain artifacts and review before rebuilding')
            os.link(partial, sif)
            partial.unlink()
        if sif.is_symlink() or sha256(sif) != receipt['sif_sha256']:
            raise ValueError('Existing SIF differs from conversion receipt; refusing recovery')
        with tempfile.TemporaryDirectory(prefix='unet-recover-', dir=local_disk()) as work_name:
            work = Path(work_name)
            check_sif(sif, work, clean_environment(work))
        finish_metadata(sif, receipt)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['fetch', 'verify-archive', 'inspect-conversion', 'build', 'recover'])
    parser.add_argument('--archive', type=Path, default=ARCHIVE)
    args = parser.parse_args()
    try:
        if args.operation == 'inspect-conversion':
            inspect_conversion()
        else:
            {'fetch': fetch, 'verify-archive': verify_archive, 'build': build, 'recover': recover}[args.operation](args.archive.resolve())
    except (OSError, ValueError, KeyError, RuntimeError, tarfile.TarError, subprocess.SubprocessError) as error:
        parser.exit(1, f'UNet preparation: {error}\n')
