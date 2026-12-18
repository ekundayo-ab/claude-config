#!/usr/bin/env bash
# The one test Postgres on this Mac: a single container named test-db, shared by every app and every
# run, capped at 1 GB of memory. Docker refuses a second container with the same name.
#   scripts/test-db.sh up             start test-db if needed
#   scripts/test-db.sh new <prefix>   start test-db if needed, create a fresh database, print its name
#   scripts/test-db.sh drop <name>    remove that database
#   scripts/test-db.sh url <name>     print the database's connection URL
set -euo pipefail
c=test-db
port=55432

up() {
	docker start "$c" >/dev/null 2>&1 ||
		docker run -d --name "$c" --memory 1g --memory-swap 1g -e POSTGRES_HOST_AUTH_METHOD=trust \
			-p "127.0.0.1:$port:5432" postgres:17-alpine >/dev/null 2>&1 ||
		docker start "$c" >/dev/null # another run created it a moment ago
	for _ in $(seq 1 60); do
		docker exec "$c" pg_isready -h 127.0.0.1 -U postgres >/dev/null 2>&1 && return
		sleep 0.5
	done
	echo "test-db did not start" >&2
	exit 1
}

case ${1:-} in
up) up ;;
new)
	up
	name="${2:-t}_$$_${RANDOM}"
	docker exec "$c" createdb -h 127.0.0.1 -U postgres "$name"
	echo "$name"
	;;
drop) docker exec "$c" dropdb -h 127.0.0.1 -U postgres --if-exists --force "$2" >/dev/null 2>&1 || true ;;
url) echo "postgres://postgres@127.0.0.1:$port/$2?sslmode=disable" ;;
*)
	echo "usage: scripts/test-db.sh up | new <prefix> | drop <name> | url <name>" >&2
	exit 2
	;;
esac
