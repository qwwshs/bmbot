"""Switch a host-network SnowLuma container, retaining its settings and volumes.

Build and smoke-check the patched image before invoking this script. Run from
the private server maintenance directory with probe.py alongside this file.
"""
import argparse
import fcntl
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import time
from urllib.parse import quote

from probe import probe


class DockerConnection(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect('/var/run/docker.sock')


def docker(*args):
    return subprocess.check_output(['docker', *args], text=True).strip()


def create_container(name, spec):
    connection = DockerConnection('localhost', timeout=60)
    try:
        connection.request('POST', '/v1.41/containers/create?name=' + quote(name),
                           json.dumps(spec), {'Content-Type': 'application/json'})
        response = connection.getresponse()
        result = json.loads(response.read())
        if response.status != 201:
            raise RuntimeError('Container creation failed: ' + str(result.get('message')))
        return result['Id']
    finally:
        connection.close()


def healthy_slots(results):
    return {i for i, status in enumerate(results)
            if status.get('online') and status.get('good') and status.get('account_present')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True)
    parser.add_argument('--snapshot-image', required=True)
    parser.add_argument('--work-dir', type=Path, required=True)
    parser.add_argument('--rollback-name', required=True)
    parser.add_argument('--login-required', action='store_true',
                        help='Keep the patched service awaiting a fresh QQ QR login')
    parser.add_argument('--reuse-volume-backup', action='store_true',
                        help='Reuse this directory backup after an automatic rollback')
    args = parser.parse_args()
    work = args.work_dir.resolve()
    work.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = (work / 'switch.lock').open('w')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    original = json.loads(docker('inspect', 'snowluma'))[0]
    assert original['State']['Running'], 'Original container must be running'
    assert original['HostConfig']['NetworkMode'] == 'host', 'Only host network is supported'
    expected_mounts = {'/app/data', '/app/.config', '/app/.local/share'}
    assert {mount['Destination'] for mount in original['Mounts']} == expected_mounts
    assert all(mount['Type'] == 'volume' and mount.get('Name') for mount in original['Mounts'])
    assert args.image != original['Config']['Image'], 'Already using this image'
    assert docker('run', '--rm', '--network', 'none', '--cap-add', 'SYS_PTRACE',
                  '--security-opt', 'seccomp=unconfined', '--entrypoint', 'node',
                  args.image, '--version') == 'v22.23.4'
    baseline = probe()
    expected = healthy_slots(baseline)
    assert expected or args.login_required, 'No online account in the baseline'
    if args.reuse_volume_backup:
        saved = json.loads((work / 'original-inspect.json').read_text())[0]
        assert saved['Id'] == original['Id'], 'Backup belongs to another container'
        assert (work / 'volumes.tar').is_file() and (work / 'volumes.tar').stat().st_size > 0
    (work / 'baseline-health.json').write_text(json.dumps(baseline, indent=2))
    (work / 'original-inspect.json').write_text(json.dumps([original], indent=2))
    (work / 'original-inspect.json').chmod(0o600)
    config = dict(original['Config'])
    config.pop('OnBuild', None)
    config['Image'] = args.image
    config['Env'] = [item for item in config.get('Env', [])
                     if not item.startswith('NODE_VERSION=')] + ['NODE_VERSION=22.23.4']
    config['HostConfig'] = original['HostConfig']
    next_name = 'snowluma-node-next'
    candidate = create_container(next_name, config)
    stopped = False
    try:
        print('Stopping original container for consistent volume backup', flush=True)
        docker('stop', '--time', '30', original['Id'])
        stopped = True
        archive = work / 'volumes.tar'
        if not args.reuse_volume_backup:
            assert not archive.exists(), 'Refusing to overwrite a previous volume backup'
            with (work / 'volume-backup.log').open('w') as log:
                subprocess.run([
                    'docker', 'run', '--rm', '--network', 'none',
                    '--volumes-from', original['Id'] + ':ro',
                    '--mount', f'type=bind,src={work},dst=/backup',
                    '--entrypoint', 'sh', args.snapshot_image, '-c',
                    'tar -cpf /backup/volumes.tar -C /app data .config .local/share'
                    ' && chmod 600 /backup/volumes.tar'
                    f' && chown {os.getuid()}:{os.getgid()} /backup/volumes.tar',
                ], stdout=log, stderr=log, check=True)
        archive.chmod(0o600)
        assert archive.stat().st_size > 0
        print('Volume backup completed; switching container', flush=True)
        docker('rename', original['Id'], args.rollback_name)
        docker('rename', candidate, 'snowluma')
        docker('start', candidate)
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            try:
                status = probe()
                print('OneBot:', json.dumps(status), flush=True)
                if (expected and expected <= healthy_slots(status)) or args.login_required:
                    version = docker('exec', candidate, 'node', '--version')
                    assert version == 'v22.23.4'
                    caps = docker('exec', candidate, 'getcap', '/usr/local/bin/node')
                    assert 'cap_sys_ptrace=ep' in caps
                    processes = docker('exec', candidate, 'supervisorctl', 'status')
                    assert all(any(line.startswith(name + ' ') and 'RUNNING' in line
                                   for line in processes.splitlines())
                               for name in ('qq', 'snowluma'))
                    summary = {'version': version, 'image': args.image,
                               'rollback_container': args.rollback_name,
                               'volume_backup': str(archive), 'health': status,
                               'login_required': not bool(healthy_slots(status))}
                    (work / 'deployment-summary.json').write_text(json.dumps(summary, indent=2))
                    print(json.dumps(summary), flush=True)
                    return
            except Exception as error:
                print('Waiting for startup:', type(error).__name__, flush=True)
            time.sleep(10)
        raise RuntimeError('Online account did not recover within 180 seconds')
    except BaseException:
        print('Switch failed; restoring original container', flush=True)
        subprocess.run(['docker', 'stop', '--time', '15', candidate], check=False)
        subprocess.run(['docker', 'rm', candidate], check=False)  # Keep named volumes.
        if stopped:
            current = json.loads(docker('inspect', original['Id']))[0]
            if current['Name'] != '/snowluma':
                docker('rename', original['Id'], 'snowluma')
            docker('start', original['Id'])
        raise


if __name__ == '__main__':
    main()
