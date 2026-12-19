#!/bin/sh
set -eu

echo "Relay all-in-one container starting."
echo "Applying Alembic migrations."
alembic upgrade head

echo "Starting API, worker, and resource monitor through supervisord."
exec supervisord -c /etc/supervisor/conf.d/relay.conf -n
