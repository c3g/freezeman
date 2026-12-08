# FreezeMan deployment

This guide deploys FreezeMan as containers.
Prepare the host first, as in [PREREQUISITES.md](PREREQUISITES.md).
The services of the stack are in ["Production services" in oci/README.md](oci/README.md#production-services).

Placeholders used in this guide:

- `<user>`: the non-root account that runs the stack with rootless podman.
- `<uid>`: the numeric ID of `<user>` (`id -u`).
- `<runtime-dir>`: the value of `XDG_RUNTIME_DIR` for `<user>`.
  Rootless podman keeps the state of the running containers there.
  The usual value is `/run/user/<uid>`.
- `<install-dir>`: the absolute path of the FreezeMan checkout for the stack.
- `<domain>`: the public host name of FreezeMan.
  It is the value of `FMS_HOST` in `.env`.
- `<HOST_LOG_DIR>`: the value of `HOST_LOG_DIR` in `.env`.
- `<HOST_HTTP_PORT>`: the value of `HOST_HTTP_PORT` in `.env`.
  It is the host port where the `web` container listens, and where the reverse proxy sends the requests.
- `<POSTGRES_USER>`, `<POSTGRES_DB>`, `<POSTGRES_PASSWORD>`: the values of `POSTGRES_USER`, `POSTGRES_DB` and `POSTGRES_PASSWORD` in `.env`.
  `POSTGRES_USER` (`admin`) is the app role.
  The superuser is `postgres`, and only `podman-compose exec db` reaches it.
- `<YYYY-MM-DD>`: the date in the name of a database backup file.

> [!NOTE]
> Run the `podman-compose` commands in one of these two ways:
>
> - In `<install-dir>/oci`: copy the commands as they are.
>   The commands name the compose file with `-f compose.prod.yaml`.
> - In another directory: replace `-f compose.prod.yaml` with `-f <install-dir>/oci/compose.prod.yaml`.
>   `podman-compose` reads `.env` in the directory of `compose.prod.yaml`.
>
> A bare `podman-compose` (no `-f`) finds no compose file and stops. This is intentional: it prevents an accidental start of the production stack.
>
> Type `podman-compose` with a dash. `podman compose` with a space runs docker-compose if it is installed, unless `compose_providers` is set (see ["Set up podman without systemd" in PREREQUISITES.md](PREREQUISITES.md#set-up-podman-without-systemd)).

Run all steps as `<user>`.

Contents:

- [Initial deployment](#initial-deployment)
  - [Quick start](#quick-start)
  - [Start at boot](#start-at-boot)
  - [Daily report](#daily-report)
- [Routine deployments](#routine-deployments)
  - [Update to a new release](#update-to-a-new-release)
  - [Stop the stack](#stop-the-stack)
  - [Database backups](#database-backups)
  - [Keep the base images up to date](#keep-the-base-images-up-to-date)
  - [Logs](#logs)
- [Specific deployments](#specific-deployments)
- [Proxy](#proxy)

# Initial deployment

## Quick start

First do [PREREQUISITES.md](PREREQUISITES.md).

1. Check out the release that you deploy, and copy the `.env` template:

   ```bash
   git clone https://github.com/c3g/freezeman <install-dir>
   cd <install-dir>
   git checkout vX.Y.Z
   git -c url.https://github.com/.insteadOf=git://github.com/ submodule update --init --recursive
   cd oci
   cp .env.prod.example .env
   ```

   The `-c` option rewrites the `git://` URLs of the submodules to HTTPS. See ["Installation" in README.md](README.md#installation).

2. Personalize `.env` before the first start.
   The comments in the file tell what to set.
   The effect of each `FMS_ENV` value is in ["FMS_ENV values" in oci/README.md](oci/README.md#fms_env-values).

3. Build the images, start the database, apply the migrations and start the stack:

   ```bash
   # Proxy host only: replace ... with the proxy address (see Proxy). Without a proxy, remove the three variable lines.
   HTTP_PROXY=... \
   HTTPS_PROXY=... \
   NO_PROXY=localhost,127.0.0.1 \
   podman-compose -f compose.prod.yaml build
   # Start only db, and wait until it is ready.
   podman-compose -f compose.prod.yaml up -d db
   until podman-compose -f compose.prod.yaml exec db pg_isready -h 127.0.0.1 -U <POSTGRES_USER> -d <POSTGRES_DB>; do sleep 2; done
   # Apply the migrations in a one-off `backend` container.
   podman-compose -f compose.prod.yaml run --rm --no-deps backend sh -c 'python manage.py migrate --noinput && python manage.py createinitialrevisions'
   # Start all services.
   podman-compose -f compose.prod.yaml up -d
   ```

4. Check `web`, then the site through the reverse proxy (see ["Reverse proxy" in PREREQUISITES.md](PREREQUISITES.md#reverse-proxy)):

   ```bash
   curl -sfo /dev/null -w '%{http_code}\n' http://127.0.0.1:<HOST_HTTP_PORT>/  # 200
   curl -sfo /dev/null -w '%{http_code}\n' https://<domain>/                    # 200
   ```

5. Add the crontab lines of [Start at boot](#start-at-boot) and [Daily report](#daily-report).

## Start at boot

Run this step as `<user>`, after the first start works.
Add these lines to the crontab (`crontab -e`):

```cron
SHELL=/bin/bash
BASH_ENV=/home/<user>/.bashrc
@reboot cd <install-dir>/oci && podman-compose -f compose.prod.yaml up -d >> <HOST_LOG_DIR>/boot.log 2>&1
```

- Cron does not read `~/.bashrc`: it does not set `XDG_RUNTIME_DIR`, and its `PATH` is short.
  With the two variable lines, bash reads `~/.bashrc` before each job, so the jobs get `XDG_RUNTIME_DIR` and `PATH` of step 2 of ["Set up podman without systemd" in PREREQUISITES.md](PREREQUISITES.md#set-up-podman-without-systemd).
  Put the two variable lines at the top of the crontab.
- Write the absolute path in `BASH_ENV`. Cron does not expand `~`.
- `podman-compose` reads `.env` in `oci/`.

## Daily report

FreezeMan needs a daily run of `prepare_report_data`, the command that prepares the data of the reports.
Host cron must call it in the running `backend` container.
Add this line to the crontab (`crontab -e`), below the `SHELL` and `BASH_ENV` lines of [Start at boot](#start-at-boot):

```cron
0 1 * * * cd <install-dir>/oci && podman-compose -f compose.prod.yaml exec -T backend python manage.py prepare_report_data >> <HOST_LOG_DIR>/report.log 2>&1
```

- Cron uses the time zone of the host.
- `-T`: cron has no terminal.
- The crontab line writes the output of the command to `<HOST_LOG_DIR>/report.log`.
  `prepare_report_data` writes its own log to `<HOST_LOG_DIR>/report_preparation.log`.

To run the report now, or to read the log of the last run:

```bash
podman-compose -f compose.prod.yaml exec -T backend python manage.py prepare_report_data  # run the report now (-T: no terminal)
tail -n 50 <HOST_LOG_DIR>/report_preparation.log                     # read the last run
```

# Routine deployments

## Update to a new release

Run these steps as `<user>`.
Test the release on a test host first.

1. Back up the database, as in [Database backups](#database-backups).
2. Check out the release, and set its version in `.env`.
   `FMS_IMAGE_TAG` is the value in the `VERSION` file.

   ```bash
   cd <install-dir>
   git fetch && git checkout vX.Y.Z
   git -c url.https://github.com/.insteadOf=git://github.com/ submodule update --init --recursive
   cd oci
   sed -i "s/^FMS_IMAGE_TAG=.*/FMS_IMAGE_TAG=$(cat ../VERSION)/" .env
   ```

3. Build the images:

   ```bash
   # Proxy host only: replace ... with the proxy address (see Proxy). Without a proxy, remove the three variable lines.
   HTTP_PROXY=... \
   HTTPS_PROXY=... \
   NO_PROXY=localhost,127.0.0.1 \
   podman-compose -f compose.prod.yaml build
   ```

4. Stop `web` and `backend`, apply the migrations, then start the stack with the new images:

   ```bash
   podman-compose -f compose.prod.yaml stop web backend
   podman-compose -f compose.prod.yaml run --rm --no-deps backend sh -c 'python manage.py migrate --noinput && python manage.py createinitialrevisions'
   podman-compose -f compose.prod.yaml up -d --force-recreate
   ```

If the build fails, the old containers keep running.
Set `FMS_IMAGE_TAG` back to the old version.
If the migration fails, the stack stays down.

## Stop the stack

Stop the services one at a time, from `web` to `db`, then remove the containers:

```bash
podman-compose -f compose.prod.yaml stop web
podman-compose -f compose.prod.yaml stop backend
podman-compose -f compose.prod.yaml down
```

- `down` alone (podman-compose 1.5) stops all containers at the same time and does not follow `depends_on`.
  `db` often stops before `backend`, and a request in progress then fails.
  The data stays safe: PostgreSQL does a clean shutdown.
- `down` keeps the database volume `freezeman_pgdata` and the log files in `<HOST_LOG_DIR>`.
- To start the stack again, run `podman-compose -f compose.prod.yaml up -d`.

## Database backups

### Dump

```bash
mkdir -p <install-dir>/backups
# -T: no pseudo-TTY, which would turn the line endings of the backup file into CRLF.
podman-compose -f compose.prod.yaml exec -T db pg_dumpall -U postgres | gzip > <install-dir>/backups/$(date +%F).pgsql.gz
```

### Restore

First do [Stop the stack](#stop-the-stack).

```bash
podman volume rm freezeman_pgdata     # deletes the current database
podman-compose -f compose.prod.yaml up -d db
until podman-compose -f compose.prod.yaml exec db pg_isready -h 127.0.0.1 -U <POSTGRES_USER> -d <POSTGRES_DB>; do sleep 2; done
# -d postgres: psql must start in another database than fms, because the script runs \connect fms.
gunzip -c <install-dir>/backups/<YYYY-MM-DD>.pgsql.gz | podman-compose -f compose.prod.yaml exec -T db psql -U postgres -d postgres
# Apply the migrations that the backup does not have, while only db runs.
podman-compose -f compose.prod.yaml run --rm --no-deps backend sh -c 'python manage.py migrate --noinput && python manage.py createinitialrevisions'
podman-compose -f compose.prod.yaml up -d
```

## Keep the base images up to date

The Containerfiles use floating tags (`python:3.14-slim-trixie`, `node:24-trixie-slim`, `nginx-unprivileged:stable-alpine`, `postgres:15-trixie`).
A floating tag moves to each new patch release, but a host does not fetch it by itself: podman keeps the image it pulled first.
Without the steps below, a host stays on old base images and misses security fixes, and QC and prod can run different versions for the same commit.

When to update:

- When a CVE affects Python, Node, nginx, PostgreSQL, Debian trixie or Alpine.

How to update (on each host, QC first, prod after QC works):

1. Pull the new base images and rebuild without the layer cache.
   `--pull` alone is not enough: the cached `apt-get`, `pip` and `npm` layers would keep the old packages.

   ```bash
   # Proxy host only: replace ... with the proxy address (see Proxy). Without a proxy, remove the three variable lines.
   HTTP_PROXY=... \
   HTTPS_PROXY=... \
   NO_PROXY=localhost,127.0.0.1 \
   podman-compose -f compose.prod.yaml build --pull --no-cache
   ```

2. Recreate the containers: `podman-compose -f compose.prod.yaml up -d --force-recreate`.
3. Check the versions, and write them in the deployment notes:

   ```bash
   podman-compose -f compose.prod.yaml exec backend python --version
   podman-compose -f compose.prod.yaml exec web nginx -v
   podman-compose -f compose.prod.yaml exec db postgres --version
   ```

## Logs

All logs are in `HOST_LOG_DIR` of `.env` (see step 2 of [Quick start](#quick-start)):

- `<service>.log`: the log of each container.
- `fms.log`: the Django log (`WARNING` and higher on `PROD`, `DEBUG` and higher otherwise).
- `boot.log`: the output of the crontab line of [Start at boot](#start-at-boot).
- `report.log` and `report_preparation.log`: the daily report (see [Daily report](#daily-report)).

```bash
podman-compose -f compose.prod.yaml logs -f backend          # follow the backend log through podman
tail -f <HOST_LOG_DIR>/backend.log      # the same log, read from the host file (works after `down`)
tail -f <HOST_LOG_DIR>/fms.log          # the Django log
```

# Specific deployments

* Version 3.1:
  * Upgrade Python version to 3.8.
  * Clone the new repository.
  * Modify the nginx and uwsgi for the new locations.
* Version 3.2:
  * Add FMS_SECRETKEY, FMS_ENV ("DEV", "QC", "PROD"), FMS_EMAIL_HOST, FMS_EMAIL_PORT, FMS_EMAIL_FROM, FMS_EMAIL_USER, FMS_EMAIL_PASSWORD, FMS_EMAIL_TLS to env variables through uwsgi.ini.
* Version 3.3:
  * Update uwsgi.ini file with the latest options (Process tracking, process number, ...).
  * Add a .env file in the /frontend directory using the example.env as a reference.
    Set FMS_ENV ("DEV", "QC", "PROD") in the file.
* Version 3.14:
  * Add FMS_RUN_INFO_PATH to env variables through uwsgi.ini.
* Version 4.4.0:
  * Upgrade Python version to 3.11.
  * Upgrade Openssl version to 1.1.1u.
* Version 4.5.0:
  * Backend Django version upgrade to 4.2.4 (run `pip3.11 install -r requirements.txt`).
  * PostgreSQL version upgrade to 15.4 (Verify permissions for user and re-compile and install the fzy extension).
* Version 4.6.0:
  * Add FMS_AUTOMATIONS_WORK_PATH to env variables through uwsgi.ini.
* Version 4.13.0
  * Add a daily Cron call to "Python manage.py prepare_report_data" from a script on the server.
* Version 5.2.0
  * Upgrade node.js to v16.20.2.
* Version 5.4.0
  * Add FMS_VALIDATED_FILES_PATH and FMS_RELEASED_FILES_PATH to env variables through uwsgi.ini.
  * If RUN_INFO_OUTPUT_PATH not defined in environment, move triggered mechanisms from /backend/lims-run-info/ to /backend/triggers/lims-run-info/
* Version 5.5.0
  * Apply curation for initial assignment of launch and relaunch permissions.
* Version 5.7.0:
  * Upgrade Python version to 3.14.
  * Upgrade Django version to 6.0.4.
* Version 5.9.0:
  * Upgrade node.js to v24.18.0.
* Version 6.0.0:
  * FreezeMan runs as containers.
    To keep the data of an earlier version, do these steps during the initial deployment:
    1. In `.env`, set `POSTGRES_PASSWORD` to the old password of `admin` (the backup file sets it), and set the `HOST_*_DIR` folders to the folders of the old install:
       `HOST_MEDIA_DIR` to `MEDIA_ROOT`, `HOST_RUN_INFO_DIR` to `FMS_RUN_INFO_PATH`, `HOST_VALIDATED_FILES_DIR` to `FMS_VALIDATED_FILES_PATH`, `HOST_RELEASED_FILES_DIR` to `FMS_RELEASED_FILES_PATH` and `HOST_AUTOMATIONS_WORK_DIR` to `FMS_AUTOMATIONS_WORK_PATH` of the old `uwsgi.ini`.
       If the old `uwsgi.ini` does not set a path, use the matching folder of the old checkout.
    2. Stop the old uwsgi, then make a backup file on the old PostgreSQL server.
    3. In step 3 of [Quick start](#quick-start), after `db` is ready and before the migrations, restore the file into the new, empty `db`.

       ```bash
       pg_dumpall -U postgres | gzip > fms_old.pgsql.gz   # on the old PostgreSQL server
       # -d postgres: psql must start in another database than fms, because the script runs \connect fms.
       gunzip -c fms_old.pgsql.gz | podman-compose -f compose.prod.yaml exec -T db psql -U postgres -d postgres
       ```

    4. In the reverse proxy, replace the old `location` blocks (`/`, `/static/`, `/media/`, `/api/`) with the `location /` block of ["Reverse proxy" in PREREQUISITES.md](PREREQUISITES.md#reverse-proxy).

# Proxy

Do this section only if your host reaches the internet through an HTTP proxy.

Only image pulls and builds use the proxy.
The running services do not.

Set the proxy variables, in upper case, before the command.
Replace `...` with the proxy address, for example `http://proxy.example.org:3128`.
They then apply only to that command:

```bash
HTTP_PROXY=... \
HTTPS_PROXY=... \
NO_PROXY=localhost,127.0.0.1 \
podman-compose -f compose.prod.yaml build # or pull
```
