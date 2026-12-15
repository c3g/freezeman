# Plan: publish the FreezeMan images to GitHub Container Registry

Status: plan only. Nothing in this file is done yet.

## Goal

The servers build the images on the host today (`podman-compose -f compose.prod.yaml build`, see "Update to a new release" in [../DEPLOYMENT.md](../DEPLOYMENT.md)).
With this plan, GitHub Actions builds the images and pushes them to GitHub Container Registry (GHCR).
The servers then pull the images instead of building them.

| Git ref | `FMS_ENV` | Image tags |
|---|---|---|
| Branch `master` | `DEV` | `master`, `sha-<short commit>` |
| Branch `qc` | `QC` | `qc`, `sha-<short commit>` |
| Tag `vX.Y.Z` (on `qc`, a production release) | `PROD` | `X.Y.Z`, `latest` |

Images: `ghcr.io/c3g/freezeman-db`, `ghcr.io/c3g/freezeman-backend`, `ghcr.io/c3g/freezeman-web`.

The release tag `X.Y.Z` is the value of `VERSION`, so `FMS_IMAGE_TAG` in `.env` keeps its meaning.

## Effort

Moderate: about 1 to 2 days.
Most of the time goes to tests and to the actions of the organization administrator and the network team.
The images already build from a clean checkout. The Containerfiles need no change.

## Complications

1. `FMS_ENV` is a build argument of `web` (`ARG FMS_ENV` in `Containerfile`, `build.args` of `web` in `compose.prod.yaml`).
   So each environment needs its own `web` image. The table above gives one per ref.
   Limit: the production `web` image is a new build, not the image that QC tested. `backend` and `db` do not depend on `FMS_ENV`.
   Optional follow-up: read `FMS_ENV` at runtime in the frontend. Then one image can go from QC to production unchanged.
2. `compose.prod.yaml` names the images `localhost/freezeman-*`. A registry variable must replace `localhost`.
3. The `build-info` stage runs `git describe --tags` and the builds bind-mount `.git`. The checkout needs the full history and the tags (`fetch-depth: 0`).
4. `.gitmodules` gives `pg_fzy` a `git://` URL, which GitHub no longer serves. `actions/checkout` with `submodules: true` fails. Update the submodule with a URL rewrite:
   `git -c url.https://github.com/.insteadOf=git://github.com/ submodule update --init --recursive`
5. Build with `podman build` (or `buildah`), which `ubuntu-latest` runners have. Docker buildx does not read `.containerignore`, and the project uses podman.
6. A tag build checks out a detached HEAD, so `git branch --show-current` is empty in `build_info.json`. The About page of a release shows no branch. This is cosmetic.
7. The first push creates private packages in the `c3g` organization. An organization administrator must make them public, so the servers pull with no login. Otherwise each server needs a read-only token in the podman auth file.
8. The servers need outbound access on port 443 to `ghcr.io` and `pkg-containers.githubusercontent.com`. If a server uses a proxy or an allow list, add these domains.
9. A tag build must check that the tag is `v` plus the content of `VERSION`. If not, the job stops.
10. Secrets stay runtime-only. Do not pass a secret as a build argument or put one in an image: the packages are public.
    The servers keep `oci/.env` and the `environment:` keys of `compose.prod.yaml` as they are. This plan does not change how secrets reach the containers.
    The only new secret is a read-only pull token on each server if the packages stay private (complication 7). The workflow uses only `GITHUB_TOKEN`.
11. The image workflow tests the built image after a merge, before the push. Keep `.github/workflows/backend.yml` as it is: it tests the source in the merge queue before the merge, and has a manual "Run workflow" button (branch `backend-ci-manual-run`).
    So pytest runs twice for each merge: in the merge queue (`backend.yml`) and after the merge (`images.yml`). The second run checks the image that the servers pull.
    If the image test fails, the run pushes no image, so the servers keep the last good image until a fix is merged.
    Check on the first run: the image runs as `fms`, and without `FMS_LOG_DIR` Django writes `fms.log` in the working directory. If `fms` cannot write there, set `FMS_LOG_DIR=/tmp`.
    Tests that write to `media/`, `triggers/` or `automations_work/` need a writable mount.

## Steps

1. Add `.github/workflows/images.yml`:
   - Triggers: `push` on branches `master` and `qc`, `push` on tags `v*`, and `workflow_dispatch`.
   - `permissions: { contents: read, packages: write }`.
   - One job builds the three images, tests them, then pushes them. Do not use a matrix: the test needs the `db` and `backend` images on the same runner.
     - `db`: `-f oci/db/Containerfile`, default target.
     - `backend`: `-f oci/Containerfile --target backend-prod`.
     - `web`: `-f oci/Containerfile --target web`.
   - Steps of the job:
     1. `actions/checkout` with `fetch-depth: 0`, then the submodule update of complication 4.
     2. Find `FMS_ENV` and the tags from `github.ref` (table in "Goal"). On a tag, do the `VERSION` check of complication 9.
     3. Build each image: `podman build <file and target> --build-arg CONTAINER_FMS_ROOT=/workspace/freezeman --build-arg FMS_ENV=<env> .` from the repository root.
     4. Add the OCI labels `org.opencontainers.image.source` (links the package to the repository), `org.opencontainers.image.revision` and `org.opencontainers.image.version`.
     5. Test the built images (complication 11):
        1. `podman network create fms-test`.
        2. Start the `db` image on this network with the name `db`, test credentials and `FMS_DB_CREATEDB=true`. pytest-django creates the database `test_fms`, so the app role needs CREATEDB (`oci/db/initdb/20-app-role.sh`).
        3. Run the `backend` image on this network with `PG_HOST=db`, the same credentials, `FMS_DEBUG=False` and the command `pytest`. The entrypoint waits for the database. The image already holds the tests, the test dependencies and the static files.
        4. If pytest fails, the job stops and pushes nothing.
     6. `podman login ghcr.io` with `GITHUB_TOKEN` (`--password-stdin`), then `podman push` of each tag.
   - Run only one build at a time for each ref (`concurrency`), so an older build does not overwrite a newer tag.
2. In `compose.prod.yaml`, set the images of `db`, `backend` and `web` to `${FMS_IMAGE_REGISTRY:-localhost}/freezeman-<name>:${FMS_IMAGE_TAG:-latest}`.
   Do not change `compose.dev.yaml`: the development images stay local.
3. Add `FMS_IMAGE_REGISTRY` to `.env.prod.example`, with `ghcr.io/c3g` as the server value and a comment that `localhost` means a local build.
4. Update the documents:
   - [../DEPLOYMENT.md](../DEPLOYMENT.md): "Quick start" and "Update to a new release" use `pull` instead of `build`. Keep `build` as the fallback if GHCR is not reachable. "Keep the base images up to date" becomes a new CI run.
   - [../PREREQUISITES.md](../PREREQUISITES.md): add the two GHCR domains to "Network access".
   - [README.md](README.md): the new variable and the image names.
5. Outside the repository:
   - Organization administrator: after the first push, make the three packages public.
   - Network team: allow the GHCR domains where a server has an allow list or a proxy.
6. Optional: a cleanup job (`actions/delete-package-versions`) that keeps the last N `sha-*` versions of each package.
7. Optional follow-up, not in this plan: file-based secrets (compose `secrets:` or `podman secret`) with `*_FILE` support in `backend/fms/settings.py`, `oci/backend/entrypoint.py` and `oci/db/initdb/20-app-role.sh`.
   Then `podman inspect` and child processes no longer see the secrets. Check first that podman-compose 1.5 (Rocky 9.6) supports `secrets:`.

## Verification

1. Run the workflow with `workflow_dispatch` on a feature branch, with the push step turned off. Check that the three images build and that pytest passes in the `backend` image. Note the job time.
   Then change a test so that it fails, run again, and check that the job stops before the push step.
2. Push a test tag (for example `test`) from the feature branch. On a workstation, run `podman pull ghcr.io/c3g/freezeman-web:test`.
   Start the stack with `FMS_IMAGE_REGISTRY=ghcr.io/c3g` and `FMS_IMAGE_TAG=test`. On the About page, check the version, the commit and the environment label.
3. On the development server, run `podman-compose -f compose.prod.yaml pull`, then `podman-compose -f compose.prod.yaml up -d --force-recreate`.
4. Remove the test tag from the packages.

## Open decisions

- One `web` image for each environment (recommended for now), or move `FMS_ENV` to runtime first.
- Public packages (recommended: no token on the servers), or private packages with a token on each server.
- Keep the `sha-*` tags forever, or clean them up.

## Handoff prompt

Paste this into a new coding agent session in the repository root when the team is ready:

```
Goal: make GitHub Actions build the FreezeMan images (db, backend, web), run the backend tests
in the built image, and push the images to ghcr.io/c3g for the master branch (FMS_ENV=DEV), the
qc branch (FMS_ENV=QC) and the release tags vX.Y.Z (FMS_ENV=PROD). Let compose.prod.yaml pull
them.

Read oci/GHCR_PLAN.md in full first. It has the tag table, the complications, the steps, the
verification and the open decisions. Then read oci/README.md, oci/Containerfile,
oci/db/Containerfile, oci/compose.prod.yaml and .containerignore.

Before you start, ask the team for the answers to "Open decisions" in the plan.

Files to change: .github/workflows/images.yml (new), oci/compose.prod.yaml,
oci/.env.prod.example, DEPLOYMENT.md, PREREQUISITES.md, oci/README.md. Do not change or remove
.github/workflows/backend.yml. Remove oci/GHCR_PLAN.md in the same pull request when the work is
done.

Rules: use podman, not Docker. Do not change the Containerfiles unless a step needs it. Do not
push images from a local machine. Do not run a full stack locally without approval. Do not pass
secrets as build arguments.

Verification: follow "Verification" in the plan. Report the CI job times and the result of each step.
```
