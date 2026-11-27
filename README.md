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

## Ryanair MCP — separate ChatGPT connection

Endpoint: **https://mcp-ryanair.cloud.finestar.hr/mcp** (Streamable HTTP, OAuth).
This runs as `nextcloud-mcp-ryanair` and has its own Nextcloud account, OIDC
client, encryption key and persistent SQLite database.

- Nextcloud login: `chatgpt-ryanair`, display name `ChatGPT MCP (Ryanair)`.
  The generated login password is in `.mcp-ryanair-account.env` (gitignored,
  mode 0600). Never paste it into a chat prompt or commit it.
- Group `mcp-ryanair` contains only this account. The static confidential OIDC
  client `Nextcloud MCP - Ryanair` permits only members of this group and scopes
  `openid profile email offline_access files.read files.write`.
- Folder `Ryanair` (node 118960) belongs to `avrcan@finestar.hr` and is shared
  with the dedicated account through share 8, permissions 7: read, create and
  update. Delete and reshare are disabled. Other owner folders, including
  `Vice Bralić`, are inaccessible to this account.
- Only WebDAV MCP tools are enabled. The dedicated app password is provisioned
  into encrypted storage with `files.read` / `files.write` restrictions.
- Cloudflare DNS-only A record: `mcp-ryanair.cloud.finestar.hr` → `65.108.196.92`,
  TTL 300. Traefik uses the existing `cloudflare` resolver and external `proxy`
  network to reach port 8000. No host port is published.
- Set `NEXTCLOUD_MCP_RYANAIR_DOMAIN` in `.env` to override the hostname; update
  DNS, OIDC client callbacks/resources and ChatGPT configuration together.

### Connect Ryanair in ChatGPT

1. In ChatGPT web, select **Plugins → + → Add custom MCP server**.
2. Name it `Ryanair`, enter the endpoint above and choose **OAuth**.
3. Prefer ChatGPT CIMD / automatic registration, with optional client credentials
   blank. For the fixed `https://chatgpt.com/connector_platform_oauth_redirect`
   callback, a public fallback client ID `chatgpt-ryanair` is registered with no
   client secret and PKCE. Per-plugin callback URLs use CIMD instead.
4. Log in to Nextcloud as `chatgpt-ryanair` and approve consent. Use a private
   browser window if currently signed in as the folder owner or `chatgpt-mcp`;
   those accounts are intentionally refused by this OIDC client.
5. Install/select the resulting plugin in your conversation and ask it to list
   `/Ryanair` before editing documents.

### Operations and recovery

`.mcp-ryanair.env` holds the separate OIDC credentials and Fernet key;
`.mcp-ryanair.env.example` documents the format. Keep the real file mode 0600.
Back it up securely together with `docker-data/mcp-ryanair/`, whose encryption
key must remain stable across restarts. The account login file is separate and
is not injected into the MCP container.

```bash
cd /opt/stacks/nextcloud
docker compose config --quiet
docker compose up -d --no-deps nextcloud-mcp-ryanair
docker compose ps nextcloud-mcp-ryanair
curl --fail https://mcp-ryanair.cloud.finestar.hr/health/live
curl --fail https://mcp-ryanair.cloud.finestar.hr/health/ready
curl --fail https://mcp-ryanair.cloud.finestar.hr/.well-known/oauth-authorization-server
curl --fail https://mcp-ryanair.cloud.finestar.hr/.well-known/oauth-protected-resource/mcp
```

Deployment uses the same local `latest` image digest recorded for the original
MCP service above. Only the new service is started or restarted for this setup.
Configuration backups are under `backups/before-ryanair-mcp-*`.

Verification on 2026-11-14 passed before and after restarting the new service:
valid HTTPS certificate, HTTP redirect, health and OAuth discovery, browser
login and authorization-code/PKCE exchange, refresh-token renewal, listing 27
MCP tools and reading the shared folder. A temporary file was created, updated
and read back successfully; deletion and access to `Vice Bralić`/unshared folders
were rejected. The owner removed the temporary test file. A Ryanair access token
was rejected by the Vice Bralić MCP, whose account still cannot see Ryanair.
Existing Nextcloud, cron, Vice Bralić MCP and Traefik container IDs/start times
and existing Compose service definitions were confirmed unchanged.

To disable Ryanair MCP, stop and remove only `nextcloud-mcp-ryanair`. When retiring
it, revoke its dedicated app password/OIDC client and remove share 8 and its
DNS record. Preserve the owner's Ryanair folder and the existing Vice Bralić
integration. Do not delete encrypted storage until its backup policy permits it.

## Dalekopro MCP — separate ChatGPT connection

Endpoint: **https://mcp-dalekopro.cloud.finestar.hr/mcp** (Streamable HTTP, OAuth).
Service `nextcloud-mcp-dalekopro` has its own credentials, encryption key and
persistent SQLite storage. It uses the same local image as the other MCP services.

- Dedicated Nextcloud login: `chatgpt-dalekopro`, display name
  `ChatGPT MCP (Dalekopro)`. Its generated password is in
  `.mcp-dalekopro-account.env` (gitignored, mode 0600), not in the container.
- Folder `Dalekopro` (node 119020), owned by `avrcan@finestar.hr`, is shared with
  this account through share 9. Permissions 31 currently allow read, create,
  update, delete and reshare. No other owner folders are shared with it.
- Group `mcp-dalekopro` contains only the dedicated account. The static OIDC
  client `Nextcloud MCP - Dalekopro` permits only that group and scopes
  `openid profile email offline_access files.read files.write`.
- Only WebDAV tools are exposed. The verified app password is provisioned into
  encrypted storage with `files.read` / `files.write` restrictions.
- DNS-only A record: `mcp-dalekopro.cloud.finestar.hr` → `65.108.196.92`, TTL 300.
  Traefik terminates HTTPS with its existing `cloudflare` resolver and forwards
  to container port 8000 on `proxy`. No host port is published.
- `.mcp-dalekopro.env` contains separate OIDC credentials and the Fernet key;
  `.mcp-dalekopro.env.example` documents the format. Keep it mode 0600 and back
  it up securely with `docker-data/mcp-dalekopro/`. Preserve the key across
  restarts. `NEXTCLOUD_MCP_DALEKOPRO_DOMAIN` overrides the default hostname;
  change DNS, OIDC callbacks/resources and client configuration together.

In ChatGPT web, add a custom MCP named **Dalekopro Nextcloud**, using the endpoint
above and **OAuth** with ChatGPT CIMD / automatic registration. Leave optional
client credentials blank. A public PKCE fallback client ID `chatgpt-dalekopro`
is registered without a secret for the fixed callback
`https://chatgpt.com/connector_platform_oauth_redirect`; per-plugin callbacks
use CIMD. Log in as **chatgpt-dalekopro**, using a private browser window to
avoid reusing the owner, Ryanair or Vice Bralić account. Those other accounts
are intentionally refused by this OIDC client. Install/select the resulting
plugin and first ask it to list `/Dalekopro`.

```bash
cd /opt/stacks/nextcloud
docker compose config --quiet
docker compose up -d --no-deps nextcloud-mcp-dalekopro
docker compose ps nextcloud-mcp-dalekopro
curl --fail https://mcp-dalekopro.cloud.finestar.hr/health/live
curl --fail https://mcp-dalekopro.cloud.finestar.hr/health/ready
curl --fail https://mcp-dalekopro.cloud.finestar.hr/.well-known/oauth-authorization-server
curl --fail https://mcp-dalekopro.cloud.finestar.hr/.well-known/oauth-protected-resource/mcp
```

Pre-deployment configuration and container baselines are in
`backups/before-dalekopro-mcp-*`. To disable the new connection, stop/remove only
`nextcloud-mcp-dalekopro`. When retiring it, revoke its dedicated app password
and OIDC client, remove share 9 and its DNS record, preserving the original
Dalekopro folder and both other integrations. Retain encrypted storage according
to the backup policy.

Verification on 2026-11-15 passed before and after restarting only the new
service: valid HTTPS certificate and HTTP redirect, health/OAuth discovery,
browser login, authorization-code/PKCE exchange, token renewal, listing 27 MCP
tools, and creation/update/read-back of a temporary file. Deletion and access
to Ryanair, Vice Bralić and an unshared folder were rejected. The owner removed
the temporary file. Dalekopro tokens were rejected by both other MCP endpoints.
Both existing accounts retained access to their own shares and could not see
Dalekopro. Existing service definitions, container IDs and start times stayed
unchanged. The separate secret files have mode 0600; no host port is published.

## Webmail integration

- Existing webmail is provided by the separate SnappyMail stack and exposed in Nextcloud through the `external` app.
- The current embedded entry is `Webmail` and opens `https://cloud.finestar.hr/webmail` inside the Nextcloud frame.
- `mail_roundcube` is intentionally not used for this setup because it expects the Roundcube login flow and is not compatible with SnappyMail.
- This integration embeds the existing webmail UI, but it does not provide SSO to the mailbox by itself.

## SimeSupe MCP — zasebna ChatGPT veza

Endpoint: `https://mcp-simesupe.cloud.finestar.hr/mcp` (OAuth, Streamable HTTP).
Servis `nextcloud-mcp-simesupe` koristi zaseban račun `chatgpt-simesupe`, grupu
`mcp-simesupe`, OIDC klijent, ključ i pohranu `docker-data/mcp-simesupe/`.
Mapa `SimeSupe` (ID 121708) podijeljena je s tim računom uz dozvole 15 (čitanje,
kreiranje, uređivanje i brisanje, bez daljnjeg dijeljenja). Prijavna lozinka
čuva se u `.mcp-simesupe-account.env`, a konfiguracija servisa u
`.mcp-simesupe.env`; datoteke s vjerodajnicama čuvati uz dozvolu 0600.

U ChatGPT-u dodati MCP s navedenim URL-om i OAuth autentifikacijom te se
prijaviti kao `chatgpt-simesupe`. Ako se koristi fiksni ChatGPT callback,
klijent `chatgpt-simesupe` podržava PKCE. Za preuzimanje datoteka s URL-a
nema odobrenih izvora (`MCP_UPLOAD_SOURCE_HOSTS` je prazan). Ostale vrste
prijenosa ovise o mogućnostima MCP klijenta.

```bash
docker compose ps nextcloud-mcp-simesupe
curl --fail https://mcp-simesupe.cloud.finestar.hr/health/ready
```

## ToniSupe MCP — zasebna ChatGPT veza

Endpoint: `https://mcp-tonisupe.cloud.finestar.hr/mcp` (OAuth, Streamable HTTP).
Servis `nextcloud-mcp-tonisupe` koristi račun `chatgpt-tonisupe`, grupu
`mcp-tonisupe`, zaseban OIDC klijent, ključ i pohranu `docker-data/mcp-tonisupe/`.
Mapa `ToniSupe` (ID 121815) podijeljena je s tim računom s dozvolama 15:
čitanje, kreiranje, uređivanje i brisanje, bez daljnjeg dijeljenja. Prijavna
lozinka je u `.mcp-tonisupe-account.env`, konfiguracija u `.mcp-tonisupe.env`;
ove datoteke i `.mcp-tonisupe-app.env` čuvati uz dozvolu 0600.

U ChatGPT-u dodati MCP s navedenim URL-om, odabrati OAuth i prijaviti se kao
`chatgpt-tonisupe`. Dozvoljeni izvori za preuzimanje datoteka s URL-a nisu
postavljeni (`MCP_UPLOAD_SOURCE_HOSTS` je prazan).

```bash
docker compose ps nextcloud-mcp-tonisupe
curl --fail https://mcp-tonisupe.cloud.finestar.hr/health/ready
```

## skyecc spis MCP — zasebna ChatGPT veza

Endpoint: `https://mcp-skyecc.cloud.finestar.hr/mcp` (OAuth, Streamable HTTP).
Servis `nextcloud-mcp-skyecc` koristi račun `chatgpt-skyecc`, grupu
`mcp-skyecc`, zaseban OIDC klijent, ključ i pohranu `docker-data/mcp-skyecc/`.
Mapa `skyecc spis` (ID 122165) podijeljena je s tim računom s dozvolama 7:
čitanje, kreiranje i uređivanje, bez brisanja i daljnjeg dijeljenja. Prijavna
lozinka je u `.mcp-skyecc-account.env`, konfiguracija u `.mcp-skyecc.env`;
ove datoteke i `.mcp-skyecc-app.env` čuvati uz dozvolu 0600.

U ChatGPT-u dodati MCP s navedenim URL-om, odabrati OAuth i prijaviti se kao
`chatgpt-skyecc`. Dozvoljeni izvori za preuzimanje datoteka s URL-a nisu
postavljeni (`MCP_UPLOAD_SOURCE_HOSTS` je prazan).

```bash
docker compose ps nextcloud-mcp-skyecc
curl --fail https://mcp-skyecc.cloud.finestar.hr/health/ready
```

## Evidencija MCP servisa

Pregled svih pronađenih MCP servisa i prava dijeljenja nalazi se u [MCP_SERVISI.md](MCP_SERVISI.md).
