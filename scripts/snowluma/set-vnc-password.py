"""Set the existing SnowLuma VNC password without restarting QQ.

Passwords are read from a terminal prompt (or --stdin), never command arguments.
"""
import argparse
import getpass
import json
import subprocess
import sys


SCRIPT = r'''
const fs = require('node:fs');
const cp = require('node:child_process');
const {password} = JSON.parse(fs.readFileSync(0, 'utf8'));
const file = '/app/data/config/vnc-password';
const start = '/root/start.sh';
const anchor = 'x11vnc -storepasswd "${VNC_PASSWD}"';
let text = fs.readFileSync(start, 'utf8');
if (!text.includes(anchor)) throw new Error('Unrecognized VNC startup script');
if (!text.includes('/config/vnc-password')) {
  fs.copyFileSync(start, start + '.before-vnc-password');
  text = text.replace(anchor,
    'if [ -s "${SNOWLUMA_DATA}/config/vnc-password" ]; then\n' +
    '  VNC_PASSWD="$(cat "${SNOWLUMA_DATA}/config/vnc-password")"\nfi\n' + anchor);
  fs.writeFileSync(start, text);
}
fs.writeFileSync(file, password, {mode: 0o600});
fs.chmodSync(file, 0o600);
cp.execFileSync('x11vnc', ['-storepasswd', password, '/root/.vnc/passwd'], {stdio: 'ignore'});
console.log('VNC password saved; QQ and SnowLuma remain running');
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--container', default='snowluma')
    parser.add_argument('--stdin', action='store_true')
    args = parser.parse_args()
    password = sys.stdin.readline().rstrip('\r\n') if args.stdin else getpass.getpass()
    if not password or len(password.encode('utf-8')) > 8 or '\n' in password:
        raise SystemExit('VNC password must contain 1 to 8 bytes and no newlines')
    subprocess.run(['docker', 'exec', '-i', args.container, 'node', '-e', SCRIPT],
                   input=json.dumps({'password': password}), text=True, check=True)


if __name__ == '__main__':
    main()
