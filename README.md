# Nextcloud Docker Stack

Production-oriented Nextcloud stack for `cloud.finestar.hr` running behind the host Traefik instance and using the existing PostgreSQL/PostGIS container on the `postgis` Docker network. The stack is pinned to `nextcloud:33.0.2-apache` so upgrades are explicit and repeatable.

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
docker exec --user www-data nextcloud php occ status
docker exec --user www-data nextcloud php occ background:cron
docker exec --user www-data nextcloud php occ config:system:set maintenance_window_start --type=integer --value="${MAINTENANCE_WINDOW_START:-1}"
docker exec --user www-data nextcloud php occ app:enable twofactor_totp
docker exec --user www-data nextcloud php occ db:add-missing-indices
docker exec --user www-data nextcloud php occ maintenance:repair --include-expensive
```

## Upgrade to Nextcloud 33.0.2

Use this runbook for the current in-place upgrade from Nextcloud `32.0.8` to `33.0.2`.

### 1. Create fresh backups

Create a database dump from the Docker Postgres service:

```bash
mkdir -p backups
docker exec -e PGPASSWORD="${POSTGRES_PASSWORD}" postgis \
  pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -Fc \
  > "backups/nextcloud-db-before-33.0.2-$(date +%Y%m%d-%H%M%S).sqlc"
```

Create a filesystem backup of the mounted Nextcloud volume:

```bash
mkdir -p backups
tar -C docker-data -czf "backups/nextcloud-files-before-33.0.2-$(date +%Y%m%d-%H%M%S).tar.gz" nextcloud
```

### 2. Verify the maintenance window and current status

```bash
docker exec --user www-data nextcloud php occ status
docker exec --user www-data nextcloud php occ config:system:get maintenance_window_start
docker exec --user www-data nextcloud php occ app:list
```

Before the maintenance window, confirm Nextcloud 33 compatibility for the extra enabled apps on this instance: `calendar`, `contacts`, `collectives`, `deck`, `forms`, `mail`, `notes`, `oidc`, `spreed`, and `tasks`.

If any of those apps are not compatible yet, disable them before the upgrade and re-enable only after a compatible release is available.

### 3. Pull the pinned image

```bash
docker compose pull nextcloud cron
```

### 4. Recreate the Nextcloud app and cron containers

```bash
docker compose up -d nextcloud cron
```

### 5. Run the Nextcloud upgrade

```bash
docker exec --user www-data nextcloud php occ upgrade
```

### 6. Run post-upgrade repairs

```bash
docker exec --user www-data nextcloud php occ maintenance:repair --include-expensive
docker exec --user www-data nextcloud php occ db:add-missing-indices
```

### 7. Review logs and app status

```bash
docker compose ps
docker compose logs --tail=100 nextcloud
docker compose logs --tail=100 cron
docker exec --user www-data nextcloud php occ status
docker exec --user www-data nextcloud php occ app:list
```

### 8. Validate the user-facing services

- Confirm the web UI loads and the admin login works.
- Confirm file browsing and a small upload both work.
- Confirm Calendar, Contacts, and Talk load successfully.
- Confirm the embedded `Webmail` entry still opens `https://cloud.finestar.hr/webmail`.
- Confirm there is no persistent upgrade loop or fatal app error in the container logs.

## Notes

- Nextcloud is exposed only through Traefik on the `proxy` network.
- PostgreSQL connectivity is provided through the external `postgis` network.
- Redis is kept internal to this stack and is used for file locking and cache support.
- HSTS is enforced by Traefik labels on the `nextcloud` service.
- The stack uses the pinned image `nextcloud:33.0.2-apache` through `NEXTCLOUD_IMAGE` in `.env`.

## Webmail integration

- Existing webmail is provided by the separate SnappyMail stack and exposed in Nextcloud through the `external` app.
- The current embedded entry is `Webmail` and opens `https://cloud.finestar.hr/webmail` inside the Nextcloud frame.
- `mail_roundcube` is intentionally not used for this setup because it expects the Roundcube login flow and is not compatible with SnappyMail.
- This integration embeds the existing webmail UI, but it does not provide SSO to the mailbox by itself.
