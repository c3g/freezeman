# FreezeMan containers

Container images and podman-compose configuration for FreezeMan.

> [!NOTE]
> Run the `podman-compose` commands in one of these two ways:
>
> - In `<install-dir>/oci`: copy the commands as they are.
>   The production commands name the compose file with `-f compose.prod.yaml`.
> - In another directory: replace `-f compose.prod.yaml` with `-f <install-dir>/oci/compose.prod.yaml`.
>   `podman-compose` reads `.env` in the directory of `compose.prod.yaml`.
>
> For development, use `-f compose.prod.yaml -f compose.dev.yaml` (see [DEVELOPMENT.md](DEVELOPMENT.md)).
> A bare `podman-compose` (no `-f`) finds no compose file and stops. This is intentional: it prevents an accidental start of the production stack.
>
> Type `podman-compose` with a dash. `podman compose` with a space runs docker-compose if it is installed, unless `compose_providers` is set (see ["Set up podman without systemd" in ../PREREQUISITES.md](../PREREQUISITES.md#set-up-podman-without-systemd)).

Contents:

- [Overview](#overview)
- [Documents](#documents)
- [Layout](#layout)
- [Production services](#production-services)
- [FMS_ENV values](#fms_env-values)
- [Apply a change](#apply-a-change)
- [Useful podman and podman-compose commands](#useful-podman-and-podman-compose-commands)

## Overview

- The stack runs Python 3.14, Node 24, uwsgi 2.0 behind nginx, and PostgreSQL 15.
- The PostgreSQL version is the `POSTGRES_IMAGE` build argument in `db/Containerfile`.
- The uwsgi version is `UWSGI_VERSION` in `Containerfile`.
- uwsgi settings are in `backend/uwsgi.ini`.
- The services are in [Production services](#production-services) (deployment) and in ["Services" in DEVELOPMENT.md](DEVELOPMENT.md#services) (development).

## Documents

| Reader | Read |
|---|---|
| Host administrator | [../PREREQUISITES.md](../PREREQUISITES.md) |
| Deployment team | [../DEPLOYMENT.md](../DEPLOYMENT.md): the initial, routine and specific deployments |
| Developers | [DEVELOPMENT.md](DEVELOPMENT.md): the development stack, the servers, the tests and a database restore |

## Layout

| Item | What it is |
|---|---|
| `Containerfile` | Images of the backend (`backend-prod`), `web`, and the development images `dev` (built on `backend-prod`) and `web-dev`. The build context is the repository root |
| `compose.prod.yaml` | The production stack. The development stack also starts from it, with `compose.dev.yaml` after it |
| `compose.dev.yaml` | Development override of `compose.prod.yaml`: adds the `dev` and `web-dev` containers, publishes the `db` port, puts the production services in the profile `prod` |
| `db/` | `Containerfile` of the `db` image, `initdb/10-fzy.sql` (enables `fzy` at the first start), `initdb/20-app-role.sh` (creates the app role of `.env` at the first start), `pg_hba.conf` (accepts `postgres` only through the Unix socket) |
| `nginx/` | `default.conf.template`: the configuration of the `web` nginx. `dev.conf.template`: the configuration of the `web-dev` nginx |
| `backend/` | `entrypoint.py` (container entrypoint), `uwsgi.ini`, and `uwsgi.dev.ini` (uwsgi of `dev`, forwards to runserver) |
| `.env.prod.example`, `.env.dev.example` | Templates of `.env` for a server and for development. Copy one to `.env`. Commit only the templates |
| `DEVELOPMENT.md` | Development setup guide |

## Production services

| Service | Image | What it runs |
|---|---|---|
| `db` | `localhost/freezeman-db` | PostgreSQL with the `fzy` extension (`backend/dependencies/pg_fzy`) |
| `backend` | `localhost/freezeman-backend` | Django on uwsgi: uwsgi protocol on an internal port |
| `web` | `localhost/freezeman-web` | nginx in a container: the built frontend, Django static files, `/media/`. Passes `/api/` to uwsgi. The reverse proxy on the host passes HTTP to it |

A reverse proxy on the host terminates TLS and passes the requests to `web` (see ["Reverse proxy" in ../PREREQUISITES.md](../PREREQUISITES.md#reverse-proxy)).

## FMS_ENV values

- Use `PROD` on the production host, and `QC` or `DEV` on a test host.
- FreezeMan does not validate the value.
  It only tests if the value is `PROD`.
- `PROD` gives the production behaviour (column `PROD` in the table below).
- Any other value gives the test behaviour (right column).
  `QC` and `DEV` behave the same.
  They only label the host: the web page shows the value.
  A value such as `potato` also gets the test behaviour, and the web page shows `potato`.
- `LOCAL` is the value of the development stack.
- If `FMS_DEBUG` is not set, debug is on only for `manage.py runserver`.

| Area | `PROD` | Any other value (`QC`, `DEV`, `LOCAL`) |
|---|---|---|
| Django log (`<HOST_LOG_DIR>/fms.log`, rotated at 2 GB, 1 old file kept) | `WARNING` and higher. These lines also go to the console, so to `<HOST_LOG_DIR>/backend.log` | `DEBUG` and higher |
| Allowed hosts (`FMS_DEBUG=False`) | `FMS_HOST` only | `FMS_HOST` and `localhost` |
| Web page | Normal header | Header with a different background and the value in red. The About page also shows the value |

The `web` image gets `FMS_ENV` when it is built.
`backend` reads it when it starts.
After a change of `FMS_ENV` in `.env`, run `podman-compose -f compose.prod.yaml build web`, then `podman-compose -f compose.prod.yaml up -d --force-recreate`.

## Apply a change

`podman-compose up -d` recreates a container only when its compose configuration changes.
It does not compare the image.
After `build`, run `up -d --force-recreate <service>`, or the container keeps the old image.
A recreate also recreates the running services that depend on the service: `dev` recreates `web-dev`, and `db` recreates all services.

The development images have no source: `dev` mounts the repository, and runserver and webpack reload it.
The production images have a copy of the source, the frontend build and the static files (`web` copies them from `backend-prod`).
So most changes need a `build` in production, but not in development.

How to read the table:

- The `build`, `up`, `restart`, `stop` and `run` commands leave out `podman-compose <files>`.
  Run them on the host, in `oci/`.
  - Development: `<files>` is `-f compose.prod.yaml -f compose.dev.yaml`, plus your own override files, if you have some.
  - Production: `<files>` is `-f compose.prod.yaml`.
- "in `dev`": run the command in the `dev` shell (see ["Run the servers and the tests" in DEVELOPMENT.md](DEVELOPMENT.md#run-the-servers-and-the-tests)).
- "Migration steps": step 4 of ["Update to a new release" in ../DEPLOYMENT.md](../DEPLOYMENT.md#update-to-a-new-release).
  Stop `web` and `backend`, run `migrate` in a one-off `backend` container, then `up -d --force-recreate`.
- A release in production: follow all of ["Update to a new release"](../DEPLOYMENT.md#update-to-a-new-release).
  It builds all images and recreates all containers.

| You change | Development | Production | Why |
|---|---|---|---|
| Python code in `backend/` | Nothing | `build backend web`, then `up -d --force-recreate backend` | Development: runserver reloads. Production: the images have a copy |
| `frontend/src/` | Nothing | `build web`, then `up -d --force-recreate web` | Development: webpack reloads. Production: the `web` image has the frontend build |
| A migration (new, or from a pull) | `migrate`, then `createinitialrevisions` in `dev` | Migration steps | Migrations are manual |
| `backend/static/`, the templates in `backend/fms_core/static/submission_templates/` | `collectstatic --noinput` in `dev` | `build backend web`, then `up -d --force-recreate backend` | Development: `web-dev` serves `backend/staticfiles/` of the repository. Production: the `backend-prod` build runs `collectstatic`, and `web` copies the result |
| `frontend/package.json`, `frontend/package-lock.json` | `npm ci` in `dev`, then start `npm start` again | `build web`, then `up -d --force-recreate web` | Development: `node_modules` is a volume, so it stays after a recreate. Production: the frontend build runs `npm ci` |
| `backend/requirements.txt` | `build dev`, then `up -d --force-recreate dev` | `build backend web`, then `up -d --force-recreate backend` | The venv is in the image. A `pip install` in a container is lost at the next recreate |
| `oci/Containerfile` | `build dev web-dev`, then `up -d --force-recreate dev` | `build`, then `up -d --force-recreate` | All images come from this file |
| `oci/backend/*` | `build dev`, then `up -d --force-recreate dev` | `build backend`, then `up -d --force-recreate backend` | The image has a copy of these files |
| `oci/nginx/dev.conf.template` | `build web-dev`, then `up -d --force-recreate web-dev` | Nothing | The `web-dev` image has a copy of this file |
| `oci/nginx/default.conf.template` | Nothing | `build web`, then `up -d --force-recreate web` | The `web` image has a copy of this file |
| `oci/db/Containerfile`, `backend/dependencies/pg_fzy` | `build db`, then `up -d --force-recreate db` | Same as development | The image has a copy of these files. All services are recreated |
| `oci/db/pg_hba.conf` | `restart db` | Same as development | A bind mount. PostgreSQL reads it when it starts |
| `oci/db/initdb/*` | Nothing for an existing database volume. Before a new volume: `build db` | Same as development | The image has a copy of the scripts. They run only at the first start of a new volume |
| `FMS_ENV` in `.env` | Nothing | `build web`, then `up -d --force-recreate` | Development: `dev` always uses `LOCAL` (`compose.dev.yaml`). Production: the `web` image gets `FMS_ENV` when it is built (see [FMS_ENV values](#fms_env-values)) |
| `compose.prod.yaml`, `compose.dev.yaml`, your override files, the other values of `.env` | `up -d` | `up -d` | The compose configuration changes |
| Pulled commits, and you do not know what changed | `build`, then `up -d --force-recreate`. Check the `migrate`, `collectstatic` and `npm ci` rows too | Follow ["Update to a new release"](../DEPLOYMENT.md#update-to-a-new-release) | Development: `build` covers only the image rows. Production: the release steps cover all the rows above |

- `up -d --force-recreate backend` also recreates `web`, and `up -d --force-recreate dev` also recreates `web-dev`.
- After a recreate of `dev`, start runserver and `npm start` again.

## Useful podman and podman-compose commands

```bash
podman-compose -f compose.prod.yaml ps                                  # containers of the stack and their state
podman-compose -f compose.prod.yaml logs -f backend                     # follow the backend logs
podman-compose -f compose.prod.yaml logs -f -n                          # follow the logs of all services, each line with its container name
podman-compose -f compose.prod.yaml exec backend python manage.py shell  # Django shell in the backend
podman-compose -f compose.prod.yaml exec db psql -U admin -d fms        # psql session on the fms database

# Stop the stack from web to db, then remove the containers. `down` alone stops all containers at the
# same time and does not follow depends_on (see "Stop the stack" in ../DEPLOYMENT.md).
podman-compose -f compose.prod.yaml stop web
podman-compose -f compose.prod.yaml stop backend
podman-compose -f compose.prod.yaml down

# Follow the logs of all services, each container in its own color. podman-compose has no --color option.
# `freezeman` is the project name (`name:` in compose.prod.yaml).
podman logs -f --names --color $(podman ps -q --filter label=io.podman.compose.project=freezeman)

podman ps -a                                       # all containers, also stopped ones
podman images                                      # built images
podman volume ls                                   # named volumes
podman inspect --format '{{.HostConfig.LogConfig}}' freezeman_backend_1   # log driver and log file
podman info --format '{{.Host.CgroupManager}}'     # cgroupfs on the deployment host
```
