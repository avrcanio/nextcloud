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

Optional but recommended defaults already included in `.env.example`:

- `HSTS_SECONDS=15552000`
- `MAINTENANCE_WINDOW_START=1`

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
docker compose exec nextcloud php occ config:system:set maintenance_window_start --type=integer --value="${MAINTENANCE_WINDOW_START:-1}"
docker compose exec nextcloud php occ app:enable twofactor_totp
docker compose exec nextcloud php occ db:add-missing-indices
docker compose exec nextcloud php occ maintenance:repair --include-expensive
```

## Notes

- Nextcloud is exposed only through Traefik on the `proxy` network.
- PostgreSQL connectivity is provided through the external `postgis` network.
- Redis is kept internal to this stack and is used for file locking and cache support.
- HSTS is enforced by Traefik labels on the `nextcloud` service.

## Webmail integration

- Existing webmail is provided by the separate SnappyMail stack and exposed in Nextcloud through the `external` app.
- The current embedded entry is `Webmail` and opens `https://cloud.finestar.hr/webmail` inside the Nextcloud frame.
- `mail_roundcube` is intentionally not used for this setup because it expects the Roundcube login flow and is not compatible with SnappyMail.
- This integration embeds the existing webmail UI, but it does not provide SSO to the mailbox by itself.
