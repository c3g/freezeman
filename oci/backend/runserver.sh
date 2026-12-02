#!/bin/sh
# Start `manage.py runserver` in the `dev` container. uwsgi forwards the API requests to it while
# it runs (route-if in uwsgi.dev.ini). The flag file tells uwsgi that runserver runs: uwsgi has no
# test for an open port.
# Usage: fms-runserver [runserver options], for example fms-runserver --noreload
set -eu

flag=/tmp/fms-runserver

cd "$CONTAINER_FMS_ROOT/backend"

# Remove the flag when runserver stops, also on Ctrl+C. Then uwsgi runs Django itself again.
trap 'rm -f "$flag"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
touch "$flag"

# No `exec`: the shell must stay to run the trap.
# 127.0.0.1: only uwsgi in this container connects to runserver.
python manage.py runserver 127.0.0.1:8001 "$@"
