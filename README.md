# Nextcloud Docker Stack

Production-oriented Nextcloud stack for `cloud.finestar.hr` running behind the host Traefik instance and using the existing PostgreSQL/PostGIS container on the `postgis` Docker network. The stack is pinned to `nextcloud:35.0.3-apache` so upgrades are explicit and repeatable.

## Files

- `docker-compose.yml`: Nextcloud app, Redis, cron, and MCP services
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

## Upgrade to Nextcloud 35.0.3

The app and cron services must both use `nextcloud:35.0.3-apache`. Use a single
maintenance window and back up before changing the image or database.

1. Save the entire `docker-data/nextcloud/config/` directory, Compose configuration,
   `.env`, and `.mcp.env` in a private (`0700`) timestamped directory under `backups/`.
   Record the current image digest, `occ status`, and enabled apps. Never commit secrets.
2. Pull the target image before downtime. Stop `cron` and `nextcloud-mcp`, enable
   maintenance mode, then stop `nextcloud`. Leave the shared `postgis` service running.
3. Archive all of `docker-data/nextcloud`, preserving ownership, permissions, ACLs,
   and extended attributes. Dump only the Nextcloud database:

   ```bash
   docker exec -u postgres postgis pg_dump -Fc -d nextcloud > "$backup_dir/nextcloud.sqlc"
   ```

   Validate the archive and checksums. Restore the database dump into an isolated
   temporary PostgreSQL 16 container with no published ports, and verify tables and
   filecache row counts before proceeding. Allow room for the full volume backup.
4. Start the old app with `docker compose up -d --no-deps nextcloud`, retaining
   maintenance mode. Run:

   ```bash
   docker exec -u www-data nextcloud php occ db:add-missing-indices
   docker exec -u www-data nextcloud php occ config:system:set default_phone_region --value=HR
   docker exec -u www-data nextcloud php occ db:schema:check
   ```

   Record schema findings as a baseline; do not drop custom indexes automatically.
5. Set `NEXTCLOUD_IMAGE=nextcloud:35.0.3-apache` in `.env`, with matching Compose
   defaults. Recreate only the app:

   ```bash
   docker compose up -d --no-deps nextcloud
   docker compose logs --tail=100 nextcloud
   docker exec -u www-data nextcloud php occ status
   ```

   The official image runs `occ upgrade` during initialization. Run it manually only
   if a database upgrade is still required. Keep maintenance mode enabled on failure.
6. Repeat the schema and index checks. Once the version is correct and no database
   upgrade is pending, disable maintenance mode and rerun `db:add-missing-indices`
   so enabled apps also participate. Check `occ setupchecks database --output=json`,
   HTTPS, authenticated access, and a temporary WebDAV upload/download/delete.
7. Recreate `cron` on the same image and start `nextcloud-mcp`. Verify healthchecks,
   app availability, cron execution, and new logs.

The ServerInfo `pg.cache_hit_ratio` rule aggregates all non-template databases on
the shared PostgreSQL server. Diagnose its findings separately from missing indexes;
do not change global settings or restart the shared database as part of this update.

If the upgrade fails, stop the Nextcloud services and restore the matching database,
full volume, original configuration, and previous image. A tag-only downgrade is not
supported. Restore only the Nextcloud database, update `maintenance:data-fingerprint`,
and validate before reopening access. The full-volume backup contains maintenance
mode enabled; keep it enabled until recovery checks finish.

## Notes

- Nextcloud is exposed only through Traefik on the `proxy` network.
- PostgreSQL connectivity is provided through the external `postgis` network.
- Redis is kept internal to this stack and is used for file locking and cache support.
- HSTS is enforced by Traefik labels on the `nextcloud` service.
- The stack uses the pinned image `nextcloud:35.0.3-apache` through `NEXTCLOUD_IMAGE` in `.env`.

## Nextcloud MCP — ChatGPT and Vice Bralić

Endpoint: **https://mcp.cloud.finestar.hr/mcp**, using Streamable HTTP and OAuth
(Login Flow v2 mode). The `latest` image CLI does not support legacy SSE;
transport selection is explicit in Compose.

### Folder access

- Dedicated Nextcloud account: `chatgpt-mcp`, display name
  `ChatGPT MCP (Vice Bralić)`, member of `mcp-vice-bralic` only.
- Owner `avrcan@finestar.hr` shared folder `Vice Bralić` (node 118851, share 7)
  with permissions 7: read, update, create; no delete or reshare.
- This account has no access to the owner's other folders. Do not add further
  shares or other members to the dedicated group if folder isolation is required.
- The static Nextcloud OIDC client is restricted to `mcp-vice-bralic` and scopes
  `openid profile email offline_access files.read files.write`.
- MCP exposes only WebDAV tools. Its stored app password is restricted to
  `files.read` / `files.write`; Nextcloud enforces folder access and permissions.
- The earlier broad `Codex-MCP` app password created on the owner's account was
  revoked during migration. Basic Authorization headers are no longer used by
  MCP clients on this endpoint.

### Connect in ChatGPT

1. In ChatGPT web, open **Plugins → + → Add custom MCP server** (labels may
   differ by client version/workspace), name it `Vice Bralić` and enter the
   endpoint above.
2. Select **OAuth**. Automatic registration through ChatGPT CIMD is enabled for
   `chatgpt.com`; leave optional client credentials blank when using it.
3. If static client settings are needed, use client ID `chatgpt-vice-bralic`
   with no client secret (public client, PKCE). Its registered redirect is
   `https://chatgpt.com/connector_platform_oauth_redirect`; use the CIMD option
   for per-plugin redirect URLs instead.
4. When Nextcloud asks for login, use **chatgpt-mcp**, not the owner's account.
   Its generated login password is in `.mcp-account.env` on this server
   (mode 0600, gitignored). An incognito window avoids reusing the owner's login.
5. Complete consent, install the resulting plugin and select it with `@` in
   the conversation. Ask it to list `/Vice Bralić` before making edits.

The app password for this dedicated account has already been verified and
provisioned into encrypted MCP storage. The owner login is intentionally refused
by this OIDC client. No authentication secrets belong in the chat prompt.

Reference: https://developers.openai.com/api/docs/guides/custom-mcp-server

### Operations and persistence

- Cloudflare DNS-only A record: `mcp.cloud.finestar.hr` → `65.108.196.92`, TTL 300.
- Traefik uses the existing `cloudflare` certificate resolver and the external
  `proxy` network to reach container port 8000. No host port is published.
- `.mcp.env` contains the static OIDC credentials and Fernet encryption key;
  `.mcp.env.example` documents its shape. Keep the actual file mode 0600.
- `docker-data/mcp/` stores the persistent SQLite token/session database. Back it
  up securely together with `.mcp.env`; do not regenerate its encryption key
  while retaining the database.
- No Nextcloud data volume, database password, or Cloudflare token is passed to
  MCP. OAuth storage does not use the shared PostGIS service.

```bash
cd /opt/stacks/nextcloud
docker compose config --quiet
docker compose up -d --no-deps nextcloud-mcp
docker compose ps nextcloud-mcp
curl --fail https://mcp.cloud.finestar.hr/health/live
curl --fail https://mcp.cloud.finestar.hr/health/ready
curl --fail https://mcp.cloud.finestar.hr/.well-known/oauth-protected-resource/mcp
curl --fail https://mcp.cloud.finestar.hr/.well-known/oauth-authorization-server
```

Deployment image recorded on 2026-11-14:
`ghcr.io/cbcoutinho/nextcloud-mcp-server@sha256:036a499f92575a0ef092cace69515749bd8a93df6859300e4ce220307df8f69e`.
Compose follows the requested `latest` tag. Pull and recreate only this service
when updating, then repeat OAuth, refresh-token and authenticated file checks.

Verification on 2026-11-14: browser login and OAuth authorization-code/PKCE
exchange, refresh-token renewal, MCP initialization and listing 27 tools,
creation/update/read of a temporary file in the share, rejection of deletion
and unshared-folder access. The same OAuth and file checks passed again after
restarting MCP, confirming persistent encrypted app-password storage. The
temporary test file was removed by its owner.
Nextcloud and Traefik were not restarted.

To disable MCP, run `docker compose stop nextcloud-mcp`. Revoke its dedicated
app password and OIDC client, and remove share 7 if retiring the integration.
Preserve the owner's folder. Pre-migration configuration is in
`backups/before-mcp-oauth-*`; restoring BasicAuth would require new client
credentials because the earlier broad token was revoked.

## Webmail integration

- Existing webmail is provided by the separate SnappyMail stack and exposed in Nextcloud through the `external` app.
- The current embedded entry is `Webmail` and opens `https://cloud.finestar.hr/webmail` inside the Nextcloud frame.
- `mail_roundcube` is intentionally not used for this setup because it expects the Roundcube login flow and is not compatible with SnappyMail.
- This integration embeds the existing webmail UI, but it does not provide SSO to the mailbox by itself.
