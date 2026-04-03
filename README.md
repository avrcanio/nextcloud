# Nextcloud Docker Stack

Production-oriented Nextcloud stack for `cloud.finestar.hr` running behind the host Traefik instance and using the existing PostgreSQL/PostGIS container on the `postgis` Docker network.

## Files

- `docker-compose.yml`: Nextcloud app, Redis, and cron services
- `.env.example`: required environment variables
- `docker-data/`: persistent application and Redis data

## Prerequisites

- External Docker networks `proxy` and `postgis` must already exist.
- The host `traefik` container must be running and attached to the `proxy` network.
- DNS for `cloud.finestar.hr` must point to this host.

## 1. Prepare environment

```bash
cd /opt/stacks/nextcloud
cp .env.example .env
```

Edit `.env` and replace at least:

- `POSTGRES_PASSWORD`
- `NEXTCLOUD_ADMIN_PASSWORD`

## 2. Create the database and user

The current Postgres container on this host uses `postgres/postgres` as the default superuser credentials.

```bash
docker exec -it postgis psql -U postgres -d postgres
```

Then run:

```sql
CREATE USER nextcloud_user WITH PASSWORD 'change-me-db-password';
CREATE DATABASE nextcloud OWNER nextcloud_user;
\q
```

If you choose different names or passwords, update `.env` to match.

## 3. Start the stack

```bash
docker compose up -d
docker compose logs -f nextcloud
```

## 4. Verify installation

- Open `https://cloud.finestar.hr`
- Confirm the setup page loads without reverse-proxy warnings
- Confirm files persist under `./docker-data/nextcloud`
- Confirm background jobs are handled by the `cron` container

## Useful commands

```bash
docker compose ps
docker compose logs -f nextcloud
docker compose logs -f cron
docker compose exec nextcloud php occ status
docker compose exec nextcloud php occ background:cron
```

## Notes

- Nextcloud is exposed only through Traefik on the `proxy` network.
- PostgreSQL connectivity is provided through the external `postgis` network.
- Redis is kept internal to this stack and is used for file locking and cache support.
