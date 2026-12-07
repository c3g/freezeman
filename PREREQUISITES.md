# FreezeMan host prerequisites

Placeholders used in this guide:

- `<user>`: the non-root account that runs the stack with rootless podman.
- `<uid>`: the numeric ID of `<user>` (`id -u`).
- `<runtime-dir>`: the value of `XDG_RUNTIME_DIR` for `<user>`.
  Rootless podman keeps the state of the running containers there.
  The usual value is `/run/user/<uid>`.
- `<domain>`: the public host name of FreezeMan.
  It is the value of `FMS_HOST` in `.env`.
- `<HOST_HTTP_PORT>`: the value of `HOST_HTTP_PORT` in `.env`.
  It is the host port where the `web` container listens, and where the reverse proxy sends the requests.

## Host requirements

These steps need root.

- A Linux host with podman 5.4 or later.
- podman-compose 1.5 or later (the package of the OS, or `pip install podman-compose`).
- A non-root `<user>` with subuid and subgid ranges, for rootless containers.
- A `<runtime-dir>` of `<user>` that stays from boot to shutdown.
- A cron daemon, to start the stack at boot and to run the daily report.
- A reverse proxy with TLS in front of the stack (see [Reverse proxy](#reverse-proxy)).
- Outbound access, as in [Network access](#network-access).

## Set up podman without systemd

Run this section as `<user>`, after [Host requirements](#host-requirements).

1. Use the `cgroupfs` cgroup manager and the `file` event logger, and make podman-compose the only compose provider.
   If `~/.config/containers/containers.conf` exists, copy it to `containers.conf.bak` and merge the three keys into its `[engine]` section.
   Replace `<podman-compose-path>` with the output of `command -v podman-compose` (`/usr/bin/podman-compose` for the OS package).

   ```bash
   mkdir -p ~/.config/containers
   cat >> ~/.config/containers/containers.conf <<'EOF'
   [engine]
   # Podman creates the cgroups (resource limits) of the containers itself.
   cgroup_manager = "cgroupfs"
   # Podman writes its events to a file.
   events_logger = "file"
   # `podman compose` (with a space) runs the first provider that it finds, and docker-compose comes
   # first. This key makes it run podman-compose, also when docker-compose is installed.
   compose_providers = ["<podman-compose-path>"]
   EOF
   ```

   The FreezeMan commands use `podman-compose` (with a dash), which never runs docker-compose.
   The key protects a person who types `podman compose`.

2. Set `XDG_RUNTIME_DIR` in `~/.bashrc`.
   The shells of `<user>` and its cron jobs read this file (see ["Start at boot" in DEPLOYMENT.md](DEPLOYMENT.md#start-at-boot)).
   Replace the placeholder with its value.

   ```bash
   cp ~/.bashrc ~/.bashrc.bak
   cat >> ~/.bashrc <<'EOF'

   # Rootless podman: a login through su or sudo does not set XDG_RUNTIME_DIR. Podman keeps the state of
   # the running containers there, so every shell of this user must use the same directory.
   # Cron reads this file through BASH_ENV (DEPLOYMENT.md "Start at boot").
   # The usual value is /run/user/<uid>.
   export XDG_RUNTIME_DIR=<runtime-dir>
   EOF
   ```

   - A login shell reads `~/.bashrc` only through `~/.bash_profile` or, if that file does not exist, `~/.profile`.
     Run `grep bashrc ~/.bash_profile ~/.profile`. If no line reads `~/.bashrc`, add `[ -f ~/.bashrc ] && . ~/.bashrc` to the file that bash reads.
   - Cron starts with `PATH=/usr/bin:/bin`.
     If the cron check below does not show the path of `podman-compose`, also add `export PATH=<podman-compose-dir>:$PATH` to the block.
     `<podman-compose-dir>` is the directory of `command -v podman-compose` (for example `~/.local/bin` after `pip install --user`).
   - If `~/.bashrc` stops early for non-interactive shells (for example `[[ $- != *i* ]] && return`), put the block above that line.
     Otherwise cron does not get the values.

   Start a new login shell and run the checks:

   ```bash
   podman info --format '{{.Host.CgroupManager}}'      # cgroupfs
   podman compose version                              # the podman-compose version, not docker-compose
   # The environment of cron: <runtime-dir>, then the path of podman-compose.
   env -i HOME="$HOME" SHELL=/bin/bash BASH_ENV="$HOME/.bashrc" PATH=/usr/bin:/bin bash -c 'echo $XDG_RUNTIME_DIR; command -v podman-compose'
   ```

3. Run `podman system migrate` once:

   ```bash
   podman system migrate
   ```

## Network access

Summary:

- Podman image pulls and builds: requires outbound ports 80 and 443 to the domains in the table below.
- Running stack: only requires outbound `FMS_EMAIL_PORT` to `FMS_EMAIL_HOST`.
  The stack opens no inbound port (the `web` port binds to `127.0.0.1`).

If the host uses a proxy or a firewall with an allow list, allow these domains for outbound traffic:

| Domain | Port | Used by |
|---|---|---|
| The package repositories of the host OS | 443 or 80 | Installation of `podman`, `podman-compose` and a cron daemon |
| `pypi.org`, `files.pythonhosted.org` | 443 | `pip install podman-compose`, only if the OS gives no `podman-compose` |
| `github.com` | 443 | `git clone --recurse-submodules` of the source and its submodules. |
| `registry-1.docker.io`, `auth.docker.io`, `production.cloudfront.docker.com` | 443 | Image pulls (`docker.io/library/python`, `docker.io/library/node`, `docker.io/library/postgres`, `docker.io/nginxinc/nginx-unprivileged`) |
| `production.cloudflare.docker.com`, `*.r2.cloudflarestorage.com` | 443 | Docker Hub can serve image layers from this CDN instead of `production.cloudfront.docker.com` |
| `deb.debian.org` | 80 | Image builds: `apt-get` in the Debian trixie stages (also `debian-security`) |
| `apt.postgresql.org` | 80 | Image build of `db`: `postgresql-server-dev` from the PostgreSQL repository of the `postgres` image |
| `pypi.org`, `files.pythonhosted.org` | 443 | Image builds: Python packages of `backend/requirements.txt` and `uwsgi` |
| `registry.npmjs.org` | 443 | Image build of `web`: `npm ci` for the frontend |
| The value of `FMS_EMAIL_HOST` | The value of `FMS_EMAIL_PORT` | Django email, only if `FMS_EMAIL_HOST` is set |

## Reverse proxy

The `web` container listens on `127.0.0.1:<HOST_HTTP_PORT>` and speaks plain HTTP.
A reverse proxy on the host terminates TLS for `<domain>` and passes all paths to it.
The reverse proxy must:

- Pass `Host`, `X-Real-IP`, `X-Forwarded-For` and `X-Forwarded-Proto`.
  Django checks `Host` against `FMS_HOST`.
- Allow uploads of at least 50 MB and timeouts of at least 300 s.
  Larger values are safe.

nginx example, in the HTTPS server block of `<domain>`:

```nginx
client_max_body_size 50M;
client_body_timeout 300s;

location / {
    proxy_pass http://127.0.0.1:<HOST_HTTP_PORT>;
    proxy_http_version 1.1;
    proxy_set_header Host              $host;
    proxy_set_header X-Real-IP         $remote_addr;
    proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_read_timeout 300s;
    proxy_send_timeout 300s;
}
```
