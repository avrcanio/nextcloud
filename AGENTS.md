# AGENTS.md

## Environment Overview

This workspace lives inside a Docker-oriented host environment under `/opt/stacks`.
When working on this project, assume services are expected to run in containers rather than directly on the host unless a task explicitly says otherwise.

## GitHub CLI

Use GitHub CLI with the authentication stored in `/opt/stacks/hosts.yml`.

Recommended command pattern:

```bash
GH_CONFIG_DIR=/opt/stacks gh <command>
```

Verified on this host:

- `gh` is installed and available.
- `GH_CONFIG_DIR=/opt/stacks gh auth status` authenticates successfully.
- The authenticated GitHub account is `avrcanio`.

## Docker Environment

This machine is an active shared Docker environment with multiple running application stacks.
Prefer Docker-based workflows for local services, debugging, and database access.

General expectations:

- Check running containers with `docker ps`.
- Prefer interacting with services through containers instead of installing duplicate host services.
- Be careful not to disrupt unrelated stacks running on the same host.

## Database

The Docker database service available on this host is PostGIS.

Verified running containers include:

- `postgis` using image `postgis-local:16-3.4-cron`
- `finestar_erp_postgis` using image `postgis/postgis:16-3.4`

Unless a task specifies a different database container, assume PostgreSQL/PostGIS in Docker is the expected database environment.

## Working Notes

- This repository is currently connected to `https://github.com/avrcanio/nextcloud`.
- If GitHub API access is needed, use `GH_CONFIG_DIR=/opt/stacks` so `gh` reads `/opt/stacks/hosts.yml`.
- When documenting commands for teammates or agents, prefer Docker-first examples.
