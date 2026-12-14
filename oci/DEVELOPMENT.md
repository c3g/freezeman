# Development setup

This guide runs the FreezeMan container stack for development.
For the overview and layout of oci, read [README.md](README.md).
For the clone and the submodules, see ["Installation" in ../README.md](../README.md#installation).

> [!NOTE]
> Run the `podman-compose` commands in one of these two ways:
>
> - In `<install-dir>/oci`: copy the commands as they are.
>   The development commands name both compose files with `-f compose.prod.yaml -f compose.dev.yaml`.
> - In another directory: replace `-f compose.prod.yaml -f compose.dev.yaml` with `-f <install-dir>/oci/compose.prod.yaml -f <install-dir>/oci/compose.dev.yaml`.
>
> In both ways, `podman-compose` reads `.env` in the directory of `compose.prod.yaml`.
> A bare `podman-compose` (no `-f`) finds no compose file and stops. This is intentional: it prevents an accidental start of the production stack.

Contents:

- [Prerequisites](#prerequisites)
- [Services](#services)
- [Start the development stack](#start-the-development-stack)
  - [dev container](#dev-container)
  - [db container](#db-container)
- [Restore a production database](#restore-a-production-database)
- [Copy the uploaded files](#copy-the-uploaded-files)
- [Run the servers and the tests](#run-the-servers-and-the-tests)
- [Database access](#database-access)
- [Test the production stack locally](#test-the-production-stack-locally)

## Prerequisites

Install the tools.
Development works on any OS with podman and podman-compose.

- Windows: [install Podman](https://podman.io/docs/installation#windows) and use `podman machine`.
- macOS: [install Podman](https://podman.io/docs/installation#macos) and use `podman machine`.
- Ubuntu: [install Podman](https://podman.io/docs/installation#ubuntu).
- All systems: [install podman-compose](https://github.com/containers/podman-compose#installation).

On Windows and macOS, podman runs the containers in a Linux virtual machine.
The installation of Podman does not create this machine.
Create and start it once:

```bash
podman machine init
podman machine start
# The machine is ready when its LAST UP column shows "Currently running".
podman machine list
```

The machine must run before each `podman` or `podman-compose` command.
After a reboot of the computer, run `podman machine start` again.

## Services

| Service | Image | What it runs |
|---|---|---|
| `db` | `localhost/freezeman-db` | PostgreSQL with the `fzy` extension. Published on the host port `HOST_DB_PORT` of `.env` (default 5432) |
| `dev` | `localhost/freezeman-dev` | The production backend image plus Node and the development tools. uwsgi runs as `backend` does in production, and forwards each request to the Django server (`runserver`). You start `runserver` and the frontend dev server (webpack) by hand inside it. It takes the place of the production `backend` service |
| `web-dev` | `localhost/freezeman-web-dev` | nginx, the single entry, published on the host port 9000. It passes `/api/` to uwsgi in `dev`, and the other paths to the webpack dev server in `dev`. It serves `/static/` and `/media/`. It takes the place of the production `web` service |

`compose.dev.yaml` puts the production services `backend` and `web` in the profile `prod`, so `up -d` does not start them.

- The repository is bind-mounted at `$CONTAINER_FMS_ROOT` (`/workspace/freezeman`, also an environment variable in `dev`).
- The request path:

  ```text
  browser -> web-dev (nginx)
               /api/  -> uwsgi in dev -> runserver in dev (127.0.0.1:8001)
               /      -> webpack dev server in dev (npm start)
  ```

## Start the development stack

Go to the `oci` directory of your checkout.
`.env.dev.example` is in this directory, and the commands below run in it:

```bash
cd <install-dir>/oci
```

If you do not have `.env` yet, run `cp .env.dev.example .env`.
Set `HOST_LOG_DIR` in `.env` to the absolute path of `logs` in your checkout, for example `HOST_LOG_DIR=/home/me/freezeman/logs`.
Compose stops without it.
If the path is relative or the directory does not exist, the containers fail with `[conmon:e]: Failed to open log file No such file or directory`.

```bash
# Start the stack.
podman-compose -f compose.prod.yaml -f compose.dev.yaml up -d
# Enter the `dev` container.
podman-compose -f compose.prod.yaml -f compose.dev.yaml exec dev bash
# The `dev` shell starts in `$CONTAINER_FMS_ROOT`.
```

- After a change to `.env`, run `podman-compose -f compose.prod.yaml -f compose.dev.yaml up -d` again.
  It recreates the containers whose compose configuration changed, and the running services that depend on them.
- For the command that applies each kind of change, see ["Apply a change" in README.md](README.md#apply-a-change).
- The data in the volumes stays.
- To stop the development stack: `podman-compose -f compose.prod.yaml -f compose.dev.yaml down`.

### dev container

The `dev` image has the packages of `backend/requirements.txt` in a virtual environment at `/opt/venv`.
`python`, `pip` and `pytest` in the `dev` shell use it.

To add a package to the backend, add it to `backend/requirements.txt`, then run on the host:

```bash
podman-compose -f compose.prod.yaml -f compose.dev.yaml build dev
# --force-recreate: without it, `up` keeps the container of the old image.
podman-compose -f compose.prod.yaml -f compose.dev.yaml up -d --force-recreate dev
```

### db container

`postgres` is the superuser of the database.
It works only through the Unix socket in the `db` container (`podman-compose -f compose.prod.yaml -f compose.dev.yaml exec db ...`).
Django and `dev` connect as the app role `admin` (`POSTGRES_USER` of `.env`).

- On the first start of a new database volume, `db` creates `admin` with the password of `.env` (`db/initdb/20-app-role.sh`).
- In development, `admin` also gets `CREATEDB`: pytest creates its own test database.
- If you restore a database backup file, see [Restore a production database](#restore-a-production-database).
- To open `psql`, see [Database access](#database-access).

## Restore a production database

Optional.
Do this before `migrate` to get production data into the development database.

Get a database backup file of all databases, `backups/<YYYY-MM-DD>.pgsql.gz`, from the production host (made with `pg_dumpall` as in ["Database backups" in ../DEPLOYMENT.md](../DEPLOYMENT.md#database-backups)).
Copy it to `<install-dir>/backups/`.
The restore skips the lines that change `postgres`, so `postgres` keeps the settings of the development stack.

Restore the file:

```bash
podman-compose -f compose.prod.yaml -f compose.dev.yaml down
podman volume rm freezeman_pgdata     # deletes the development database
podman-compose -f compose.prod.yaml -f compose.dev.yaml up -d db
until podman-compose -f compose.prod.yaml -f compose.dev.yaml exec db pg_isready -h 127.0.0.1 -U postgres -d fms; do sleep 2; done

# Skip the lines that change postgres.
# -d postgres: psql must start in another database than fms, because the script runs \connect fms.
gunzip -c <install-dir>/backups/<YYYY-MM-DD>.pgsql.gz \
  | grep -vE '^(CREATE|ALTER) ROLE postgres[ ;]' \
  | podman-compose -f compose.prod.yaml -f compose.dev.yaml exec -T db psql -U postgres -d postgres

# Start dev, then apply the migrations of your branch that the backup file does not have.
podman-compose -f compose.prod.yaml -f compose.dev.yaml up -d
podman-compose -f compose.prod.yaml -f compose.dev.yaml exec dev sh -c 'cd backend && python manage.py migrate && python manage.py createinitialrevisions'
```

- A backup file of all databases also restores the roles.
  `admin` gets the production password and the production privileges (no `CREATEDB`).
  Then `dev` reports "password authentication failed", and `pytest` cannot create its test database.
  After the restore, set them back.
  Replace `<POSTGRES_PASSWORD>` with the value of `.env`:

  ```bash
  podman-compose -f compose.prod.yaml -f compose.dev.yaml exec db psql -U postgres -d postgres \
    -c "ALTER ROLE admin LOGIN CREATEDB PASSWORD '<POSTGRES_PASSWORD>'" \
    -c "ALTER DATABASE fms OWNER TO admin"
  ```

## Copy the uploaded files

Optional.
Do this to get the files that users uploaded in production.

Copy the media folder of the production host into `backend/media` of your checkout.
On the production host, the media folder is `HOST_MEDIA_DIR` of `.env` (default `<install-dir>/backend/media`).

## Run the servers and the tests

In the `dev` shell (`podman-compose -f compose.prod.yaml -f compose.dev.yaml exec dev bash`), the commands start in `$CONTAINER_FMS_ROOT`.

```bash
# First start and after each new migration:
(cd backend && python manage.py migrate && python manage.py createinitialrevisions)

# First start and after each change to the static files (backend/static, the templates in
# backend/fms_core/static/submission_templates):
(cd backend && python manage.py collectstatic --noinput)

# Backend: reloads on code changes, shows each request, stops in a debugger (breakpoint()).
# 127.0.0.1:8001: uwsgi in the same container forwards each request to this address.
(cd backend && python manage.py runserver 127.0.0.1:8001)

# Frontend with live reload.
# --host 0.0.0.0: listen on all addresses, because web-dev connects to the container IP.
(cd frontend && npm ci && npm start -- --host 0.0.0.0)
```

When both servers run, open FreezeMan in your browser at <http://localhost:9000>.
Swagger is at `/api/swagger/`.

- Run the servers in two shells (or in the background).
- uwsgi starts with the `dev` container, as in production, and forwards each request to runserver (`route-run` in `backend/uwsgi.dev.ini`).
  Until runserver runs, nginx answers `502 Bad Gateway` for `/api/`.
- Until `npm start` runs, nginx answers `502 Bad Gateway` for the frontend paths.
- The Django admin is at `/` of Django, so nginx sends it to webpack, as in production.
- PostgreSQL: see [Database access](#database-access).

Run the backend tests in the `dev` shell:

```bash
(cd backend && pytest)
```

Or run them from the host, without a `dev` shell:

```bash
podman-compose -f compose.prod.yaml -f compose.dev.yaml exec dev sh -c 'cd backend && pytest'
```

The tests need no database setup.
pytest-django creates a separate test database and deletes it after the run.
PostgreSQL makes each new database as a copy of `template1`.
On the first start of `db`, `db/initdb/10-fzy.sql` installs the `fzy` extension in `template1`, so the test database gets `fzy` too.

## Database access

Use `psql` to look at the development database.
There are three ways:

- In the `dev` shell: run `psql`.
  `compose.dev.yaml` sets `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER` and `PGPASSWORD` in `dev` (from `.env`), so `psql` needs no arguments.
  The `dev` image has the PostgreSQL client.

  ```bash
  psql
  psql -c 'SELECT count(*) FROM django_migrations'
  ```

- From the host, through the `db` container (the user and database are `POSTGRES_USER` and `POSTGRES_DB` of `.env`):

  ```bash
  podman-compose -f compose.prod.yaml -f compose.dev.yaml exec db psql -U admin -d fms
  ```

- From the host with a host `psql` or a GUI client: connect to `localhost:<HOST_DB_PORT>` (`HOST_DB_PORT` of `.env`, default 5432).
  Use the user, the database and the password of `.env`.

## Test the production stack locally

Use the `.env` of [Start the development stack](#start-the-development-stack) (from `.env.dev.example`, with `FMS_HOST=localhost` and `HOST_LOG_DIR` set).
Then build and start the stack.
`web` is a default service:

```bash
podman-compose -f compose.prod.yaml build
podman-compose -f compose.prod.yaml up -d
```

- Open `http://localhost:<HOST_HTTP_PORT>` (`HOST_HTTP_PORT` of `.env`).
- Restore a backup as in [Restore a production database](#restore-a-production-database).
