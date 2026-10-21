"""Read OneBot health without logging account identifiers or access tokens."""
import json
import subprocess
import urllib.request


def probe(container='snowluma'):
    paths = subprocess.check_output([
        'docker', 'exec', container, 'find', '/app/data/config',
        '-maxdepth', '1', '-name', 'onebot_*.json',
    ], text=True).splitlines()
    results = []
    for path in sorted(paths):
        config = json.loads(subprocess.check_output(['docker', 'exec', container, 'cat', path]))
        for server in config.get('networks', {}).get('httpServers', []):
            port = int(server['port'])
            result = {'port': port, 'online': False, 'good': False}
            try:
                prefix = server.get('path', '').rstrip('/')
                headers = {'Authorization': 'Bearer ' + server.get('accessToken', '')}
                for action in ('get_status', 'get_login_info'):
                    request = urllib.request.Request(
                        f'http://127.0.0.1:{port}{prefix}/{action}', headers=headers,
                    )
                    with urllib.request.urlopen(request, timeout=5) as response:
                        payload = json.load(response)
                    if payload.get('retcode') != 0:
                        raise RuntimeError('nonzero OneBot status')
                    data = payload.get('data') or {}
                    if action == 'get_status':
                        result.update(online=data.get('online'), good=data.get('good'))
                    else:
                        result['account_present'] = bool(data.get('user_id'))
            except Exception as error:
                result['error'] = type(error).__name__
            results.append(result)
    return results


if __name__ == '__main__':
    print(json.dumps(probe(), ensure_ascii=False))
