# SnowLuma Node.js security patch (2026-10-21)

The deployed `motricseven7/snowluma:latest` container used Node 22.23.2.
Node 22.23.4 fixes the October 21 security issues, including CVE-2026-111497.
See https://nodejs.org/en/blog/vulnerability/october-2026-security-releases.

The patch image retains the existing SnowLuma/QQ installation and changes the
Node runtime within the same major version. It restores `cap_sys_ptrace=ep`,
which SnowLuma needs for QQ injection. The image snapshot and account data stay
on the server; do not publish them or commit inspect output to Git.

## Build

Use a private maintenance directory outside the bot checkout. Copy `Dockerfile`,
`.dockerignore`, `probe.py`, and `switch-runtime.py` into it.

Download the official archive:

```sh
curl --fail --location --retry 2 \
  https://nodejs.org/dist/v22.23.4/node-v22.23.4-linux-x64.tar.xz \
  -o node-v22.23.4-linux-x64.tar.xz
echo '1805bcd35e6815559bd2eb97db438d3fdb0eb3a5e6a977b7c1badca76337e9ce  node-v22.23.4-linux-x64.tar.xz' | sha256sum -c -
```

After successful verification, decompress with host Python (the image has no xz):

```sh
python3 -c 'import lzma,pathlib; pathlib.Path("node-runtime.tar").write_bytes(lzma.decompress(pathlib.Path("node-v22.23.4-linux-x64.tar.xz").read_bytes()))'
docker commit snowluma local/snowluma:pre-node-22.23.4-20261021
docker build --network=none -t local/snowluma:node-22.23.4-20261021 .
docker run --rm --network none --cap-add SYS_PTRACE \
  --security-opt seccomp=unconfined --entrypoint node \
  local/snowluma:node-22.23.4-20261021 --version
```

The Dockerfile verifies the decompressed archive hash too. This definition is
for Linux x64. For another release/architecture, verify its official checksum
and update the archive, checksum, version assertions and tags together.

## Switch and rollback

Run in the private maintenance directory after checking the candidate image:

```sh
python3 -u switch-runtime.py \
  --image local/snowluma:node-22.23.4-20261021 \
  --snapshot-image local/snowluma:pre-node-22.23.4-20261021 \
  --work-dir "$PWD" --rollback-name snowluma-rollback-20261021
```

The script supports the existing host-network container and its three named
volumes. It clones the original Docker settings, stops SnowLuma, archives all
three data volumes, then switches containers. It requires the previously online
OneBot account to recover, verifies the Node version, native capability and
supervisor processes, and automatically restores the original container on
failure. Allow roughly 4 GB for this server's uncompressed data backup, plus
space for the snapshot and patch image. Health probes use local configuration
tokens without printing them or sending any messages.

If QQ reports that its saved login expired, a phone QR login is required even
after restoring the old container. After confirming this in QQ, retry with
`--login-required --reuse-volume-backup`. The latter option only reuses a
backup associated with the same original container. This mode keeps the
patched service running and reports `login_required: true`; it does not claim
the account is online. Complete the QR login through the existing noVNC page
and run `python3 probe.py` again. Do not enable this mode for unexplained
startup failures.

For a later manual rollback, stop the new container before starting the old one
(both share the same account volumes):

```sh
docker stop snowluma
docker rename snowluma snowluma-node-22.23.4-stopped
docker rename snowluma-rollback-20261021 snowluma
docker start snowluma
python3 probe.py
```

The server's backups and deployment summary are in
`/home/admin/snowluma-maintenance/2026-10-21-node-22.23.4/`.
Keep `original-inspect.json`, `volumes.tar`, and the rollback container private.
Future maintenance should keep this patched image (or a confirmed newer fixed
upstream image), rather than recreating the service from an older cached tag.

To change the existing VNC password without restarting QQ, run
`python3 set-vnc-password.py` on the server. The helper prompts without echo,
stores the credential privately in the existing data volume, and updates the
current VNC password file. The patch image's startup script reads this private
file on future restarts. Never put the credential in Git or command arguments.
