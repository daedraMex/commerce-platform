# Deployment

How the platform runs in staging and production. Phase 6a runs on one VPS with
Dokploy, Cloudflare DNS, Cloudflare R2 and GitHub Actions releases. ADR-0010
(host), ADR-0026 (Quetzal), ADR-0035 (label links), ADR-0036 (releases) and
ADR-0037 (observability) record the decisions; this file is the runbook.

## Environments

| | Production | Staging |
|---|---|---|
| Purpose | staff's real work | pre-production check |
| API | `api.berlekgroup.com` | `api.staging.berlekgroup.com` |
| Quetzal | `consola.berlekgroup.com` | `consola.staging.berlekgroup.com` |
| Label links | `q.berlekgroup.com` | not public |
| Public media | `media.berlekgroup.com` | `media-staging.berlekgroup.com` |
| Database | own | own |
| Buckets | `berlek-media-prod`, `berlek-private-prod`, `berlek-backups-prod` | `berlek-media-staging`, `berlek-private-staging`, `berlek-backups-staging` |
| Secrets | Dokploy prod project env; GitHub `production` | Dokploy staging project env; GitHub `staging` |

Every layer is separate: database, buckets, tokens and secrets. Staging is
`noindex`. Production is the only environment that takes real photos and staff
work.

Both environments share the one VPS. Staging runs with tighter memory limits and
can be stopped at any time; production always has priority. A staging redeploy
never restarts production containers.

## Host

Hostinger VPS KVM 2: 2 vCPU, 8 GB RAM, 100 GB NVMe, US region, Ubuntu 24.04.
Root access is SSH key only. The 30-day refund window ends 26 December 2026, so
the platform must be deployed and tested from a phone before then.

### Hardening checklist

- Root login by SSH key only; password authentication disabled.
- A non-root `deploy` user owns Dokploy and operational scripts.
- `ufw` allows only 22, 80 and 443.
- **Docker-published ports bypass `ufw`.** Postgres and Redis never publish a
  port. The Dokploy dashboard (port 3000) is never reachable from the internet:
  serve it on its own HTTPS domain with strong login and 2FA, or reach it only
  through an SSH tunnel; confirm from outside that :3000 is closed.
- Official Docker Engine and Compose from Dokploy's installer.
- Unattended security upgrades on.
- Per-container memory limits in `docker-compose.prod.yml` so 8 GB is shared
  predictably between api, worker, beat, console, Postgres and Redis, with
  staging's limits tighter than production's.
- Weekly Hostinger snapshot enabled.

## DNS (Cloudflare)

`berlekgroup.com` is served by Cloudflare. **Before** the nameserver switch,
export every record from the old cPanel Zone Editor and recreate MX, SPF, DKIM,
DMARC, autodiscover and mail in Cloudflare, so email keeps working.

- `api`, `consola`, `q`, `api.staging`, `consola.staging` → `2.25.195.210`,
  **DNS-only (grey cloud)**.
- `media` and `media-staging` are R2 custom domains (proxied; single-level
  because Universal SSL covers `*.berlekgroup.com`, not two-level names).
- TLS: Dokploy's Traefik issues and renews Let's Encrypt certificates per host.
- `q.berlekgroup.com` is frozen and never changes (ADR-0035).

The DNS/TLS work is blocked until `berlekgroup.com` recovers from the WHOIS
suspension (verified 26 November 2026, 24–48 h).

## Dokploy

- One Dokploy **Compose project per environment**, both pointed at
  `docker-compose.prod.yml`, with the services `api`, `worker`, `beat`,
  `console`, `migrate`, `postgres` and `redis`. It is one project per
  environment, not a separate Dokploy application per service.
- Only `api` and `console` join `dokploy-network`, and they get their domains
  through the Traefik labels Dokploy expects; no second proxy. `postgres`,
  `redis`, `migrate`, `worker` and `beat` stay on the project's own `private`
  network (`api` joins both). Both environments share `dokploy-network`, where a
  service name like `postgres` or `redis` would resolve to either environment's
  container, so staging could reach production's database or Celery broker. Router and service names are
  namespaced with the Compose project name (`${COMPOSE_PROJECT_NAME}`), because
  both environments share one Traefik and fixed names like `api` would collide.
- The `api` service publishes two routers: `${COMPOSE_PROJECT_NAME}-api` for
  `API_DOMAIN` and `${COMPOSE_PROJECT_NAME}-label` for `LABEL_HOST`, the printed
  QR label links. Both name the one Traefik service `${COMPOSE_PROJECT_NAME}-api`
  (port 8000) explicitly: when a container defines more than one service and a
  router names none, Traefik drops all of that container's routers and the host
  answers its own `404 page not found`. Production sets
  `LABEL_HOST=q.berlekgroup.com` (covered by `ALLOWED_HOSTS`). Staging exposes no
  label host, so it leaves `LABEL_HOST` empty; the label router then falls back
  to that project's `API_DOMAIN` (and to `disabled.invalid` when that is also
  unset), so the compose file still validates and no certificate is requested
  for a host that does not exist.
- The API healthcheck sends `Host: $API_DOMAIN`, so a `DISALLOWED_HOST` response
  cannot mark a healthy container unhealthy when `ALLOWED_HOSTS` omits loopback.
- Dokploy pulls the images from private GHCR with a read-only `read:packages`
  token.
- Runtime secrets are Dokploy environment variables per environment (see
  Secrets). GitHub Environments hold CI/deploy secrets.
- Resource limits are declared in the compose file, not typed into the UI.
  `docker-compose.prod.yml` holds production-sized defaults; the staging project
  overrides every `*_MEMORY_LIMIT` with a tighter value:

  | Service | Production default | Staging |
  | --- | --- | --- |
  | `api` | `1536m` | `768m` |
  | `worker` | `1536m` | `768m` |
  | `beat` | `256m` | `128m` |
  | `console` | `768m` | `384m` |
  | `migrate` | `512m` | `384m` |
  | `postgres` | `1024m` | `512m` |
  | `redis` | `256m` | `128m` |

  Set the staging values under `API_MEMORY_LIMIT`, `WORKER_MEMORY_LIMIT`,
  `BEAT_MEMORY_LIMIT`, `CONSOLE_MEMORY_LIMIT`, `MIGRATE_MEMORY_LIMIT`,
  `POSTGRES_MEMORY_LIMIT` and `REDIS_MEMORY_LIMIT` in the staging Dokploy
  project. Postgres and Redis publish no host ports; the API and console are
  reached only through Traefik on `dokploy-network`, and the console calls the API
  through `API_BASE_URL`, not a container name.

## Database extensions

The catalog search is accent-insensitive and needs PostgreSQL's `unaccent`
extension. The `catalog` migration `0003_unaccent` runs
`CREATE EXTENSION IF NOT EXISTS unaccent`.

The database role that runs migrations must therefore be allowed to run
`CREATE EXTENSION`, or a platform operator must create the extension in each
environment before migrating:

```sql
CREATE EXTENSION IF NOT EXISTS unaccent;
```

The migration is reversible: rolling it back drops the extension.

## Storage (R2)

Two public media buckets, two private origin buckets and two backup buckets, one
of each per environment. The public buckets have no anonymous bucket policy;
public read comes only from an R2 custom domain. The private and backup buckets
have no public access at all. `r2.dev` is disabled on every bucket. Each
environment has its own bucket-scoped token.

`MEDIA_BASE_URL` is `https://media.berlekgroup.com` in production and
`https://media-staging.berlekgroup.com` in staging. Stored objects keep the
`public, max-age=31536000, immutable` cache header the code sets.

Django static files (the admin CSS and JavaScript, for example) are not in R2.
The backend image runs `collectstatic` at build time into `/app/staticfiles`, and
WhiteNoise serves them from the image with hashed filenames and a long-lived
`Cache-Control`. Only `staticfiles` uses WhiteNoise; public media storage stays on
R2.

## External accounts and keys (one-time)

Created by the owner before the first deploy:

- Six R2 buckets (two public media, two private originals, two backups) with
  lifecycle rules: production keeps `daily/` for 30 days, `monthly/` for 365 days
  and `predeploy/` for 30 days; staging keeps `daily/` for 7 days only.
- Bucket-scoped R2 tokens, one set per environment. The backup bucket has its own
  token (`R2_BACKUP_ACCESS_KEY_ID`/`R2_BACKUP_SECRET_ACCESS_KEY`) that is
  write-only and separate from the media token.
- An age keypair; the private key goes to the password manager and a GitHub
  secret for the restore job, the public key to the app environment.
- A Telegram bot and chat for alerts.
- Sentry projects and Better Stack monitors/heartbeats.
- GitHub Environments `staging`, `production` and `restore-test`; production
  secrets are bound to `v*` tag deployments, and `restore-test` holds only what
  the weekly restore test needs.

The password manager holds a **secrets inventory**: each secret's name, where it
is set (Dokploy or GitHub), what uses it, and how to rotate it.

## Secrets

- Runtime secrets live in Dokploy environment variables, one set per
  environment. Nothing secret is in the repo, the image or `.env` on disk;
  `.dockerignore` excludes `.env`.
- CI and deploy secrets live in GitHub Environments. The Dokploy API token is
  effectively admin and is treated as the most sensitive CI secret.
- `SECRET_KEY` is distinct per environment and unrelated to credentials.
- `CREDENTIALS_ENCRYPTION_KEYS` is a Fernet key list (ADR-0020): the first key
  encrypts, every key decrypts, so rotation prepends a key. It is never
  `SECRET_KEY`, never in the repository, and never in a database backup. A copy
  lives offline in the password manager.
- Backups are encrypted with age's public recipient on the VPS; only the
  restore job holds the private identity. A compromised VPS or R2 cannot decrypt
  a dump.
- `DEBUG=False`, Sentry PII off, secrets masked in CI, and no secret logged.
- With `DEBUG=False` the backend is HTTPS by default: it redirects plain HTTP to
  HTTPS, marks session and CSRF cookies secure and sends one-year HSTS
  (`includeSubDomains`, no preload). Traefik terminates TLS and sets
  `X-Forwarded-Proto`, which `SECURE_PROXY_SSL_HEADER` trusts, so the redirect
  never loops. `/api/v1/health/` is exempt so container healthchecks work over
  plain HTTP. Set `CSRF_TRUSTED_ORIGINS` per environment, for example
  `https://api.berlekgroup.com,https://consola.berlekgroup.com`. A test runs
  `manage.py check --deploy --fail-level WARNING` with a production
  configuration on every CI run.

## Backups

The weekly Hostinger snapshot covers the whole VM. The restore path we test is a
logical PostgreSQL dump kept off the VPS.

- Daily `pg_dump -Fc` of the app database plus `pg_dumpall --globals-only`, at
  03:00 America/Mexico_City, through `manage.py backup_database`. Celery beat
  schedules it as the platform task `apps.shared.tasks.backup_database`: it takes
  no store and dumps the whole database. The schedule is pinned to Mexico City,
  so changing `CELERY_TIMEZONE` or `USE_TZ` never moves it.
- Dumps are age-encrypted before upload to the environment's backup bucket. The
  command needs `R2_BACKUP_BUCKET_NAME`, `R2_BACKUP_ACCESS_KEY_ID`,
  `R2_BACKUP_SECRET_ACCESS_KEY`, `BACKUP_AGE_RECIPIENT` and `BACKUP_ENVIRONMENT`
  (`production` or `staging`). Backups use their own bucket-scoped token, not the
  media credentials; the endpoint and region are shared with media.
- `BACKUP_ENVIRONMENT` has no default. It must be set explicitly, so a staging box
  with the variable missing fails instead of writing into the production prefix.
- Prefixes and lifecycle: `daily/` (30 days), `monthly/` (365 days, with the
  day-1 dump also written here), `predeploy/` (30 days). Retention is owned by
  the bucket lifecycle rules; the command only writes objects and needs no delete
  permission.
- A production deploy writes a `predeploy/` dump **before** running migrations:
  `manage.py backup_database --mode predeploy`.
- Staging keeps 7 daily dumps only: no monthly, no predeploy and no restore test.
  The command enforces the prefix rule; the bucket lifecycle owns the 7-day
  retention.
- A weekly **GitHub Actions** job restores the newest production dump into a
  throwaway Postgres of the same major version (read from
  `docker-compose.prod.yml`), runs `migrate --check` and a row-count smoke
  check, and alerts Telegram on failure. It uses a read-only bucket token.
  `.github/workflows/restore-test.yml` runs it on Mondays at 05:17 Mexico City
  time, after that morning's backup, and on demand. It restores the newest
  `daily/` dump and checks its schema against the commit that took it (the
  `sha-<commit>` in the key): a `predeploy/` dump is taken before its own
  migrations, so `migrate --check` against its commit would always fail. The
  job summary lists each table's row count; `django_migrations` and
  `stores_store` must not be empty. pg_restore errors are logged without row
  data. Setup is under "Restore test setup (once)".
- A failed dump, encryption or upload posts one Telegram alert through
  `apps.shared.notifications`: it names the environment, the mode and the failed
  step, and never the URL, keys, age recipient or dump contents. The backup still
  exits non-zero.
- After every upload of a successful daily run the task pings
  `BETTER_STACK_BACKUP_HEARTBEAT_URL` (empty skips the ping). A failure never
  pings it, so a backup that silently stops running alerts.
- A restored database without `CREDENTIALS_ENCRYPTION_KEYS` loses stored
  integration credentials. No credentials exist in 6a; this is a Phase 6
  checklist item.

## Releases

Build once, promote the same bytes (ADR-0036).

- **Build.** `.github/workflows/release-images.yml` runs only after CI succeeds on
  a push to `main`, checks out that exact commit and pushes
  `ghcr.io/daedramex/commerce-platform/backend:sha-<gitsha>` and
  `.../console:sha-<gitsha>` (the full 40-character SHA). It never pushes a moving
  tag. Each image carries its commit: the backend as `APP_VERSION=sha-<gitsha>`
  (reported by `/api/v1/health/live/`), the console as `SENTRY_RELEASE`.
- **Deploy.** `.github/workflows/deploy.yml` never rebuilds. It moves an alias to
  the digest built for one commit, asks the VPS to redeploy, and health-gates:
  - Staging follows every successful "Release images" run on `main`: alias
    `:staging`, GitHub environment `staging`.
  - Production follows a `vX.Y.Z` tag: alias `:prod` plus `:X.Y.Z`, GitHub
    environment `production`. The tag must point at a commit already built on
    `main`; otherwise the run fails before touching anything.
  - The Compose projects run the aliases (`BACKEND_IMAGE=...backend:staging` or
    `:prod`, same for `CONSOLE_IMAGE`); every app service has
    `pull_policy: always`, so a redeploy picks up the moved alias.
  - The runner reaches the VPS only over SSH as `deploy`, with a key whose
    `authorized_keys` entry forces `berlek-deploy <environment>`
    (`tools/deploy/berlek_deploy.py`). That command accepts only
    `deploy [title]`, calls Dokploy's `compose.deploy` on `localhost:3000` with an
    API key that never leaves the VPS, and waits for the deployment to end.
  - Health gate: within 5 minutes `/api/v1/health/ready/` answers `200`,
    `/api/v1/health/live/` reports `sha-<gitsha>` and Quetzal's `/sign-in`
    answers `200`. Otherwise both aliases move back to the digests that ran
    before and the VPS redeploys them. Every outcome is reported to Telegram.
- One `migrate` step runs before api, worker and beat start: `check --deploy`,
  then, when `PREDEPLOY_BACKUP=1`, `backup_database --mode predeploy`, then
  `migrate --noinput`. A failure in any of them stops the release before api,
  worker and beat are replaced. Workers never migrate on boot.
- Migrations are forward-only expand–contract and stay backward-compatible for
  at least one release. No destructive change ships in the release that stops
  using the old form. A rollback deploys the previous digest on the newer
  schema; a bad migration is fixed forward with a new tag, never reverted.
- Tags are SemVer from `v1.0.0`. `:staging` and `:prod` are moving aliases; the
  digest is immutable.
- Quetzal reads all configuration at runtime in its server-side BFF. No
  environment-specific `NEXT_PUBLIC_*` value is baked into the image, and a test
  fails if one is introduced, so the staging image is the production image.

### Deploy pipeline setup (once)

On the VPS, as root:

1. Install the command: copy `tools/deploy/berlek_deploy.py` to
   `/usr/local/bin/berlek-deploy`, owned by root, mode `755`.
2. In Dokploy, create an API key (Settings → Profile → API/CLI). Write
   `/etc/berlek-deploy/config.json`, owned `root:deploy`, mode `640`:
   `{"api_key": "...", "compose_ids": {"staging": "...", "production": "..."}}`.
   The compose IDs are in each Compose project's URL in Dokploy.
3. Generate one SSH key per environment (on a laptop, no passphrase). Add the
   public halves to `/home/deploy/.ssh/authorized_keys`:
   `restrict,command="/usr/local/bin/berlek-deploy staging" ssh-ed25519 ...` and
   the same with `production`.

In GitHub (Settings → Environments):

4. `staging`: secrets `DEPLOY_SSH_KEY` (the staging private key),
   `ALERTS_TELEGRAM_BOT_TOKEN`, `ALERTS_TELEGRAM_CHAT_ID`; variables
   `API_URL=https://api.staging.berlekgroup.com`,
   `CONSOLE_URL=https://consola.staging.berlekgroup.com`.
5. `production`: deployment tag rule `v*`, the owner as required reviewer, the
   production private key as `DEPLOY_SSH_KEY`, the same `ALERTS_TELEGRAM_*`
   secrets, `API_URL` and `CONSOLE_URL` for production. Its secrets are
   unavailable to any non-tag run, and each tag deploy waits for approval.
6. Repository variables: `DEPLOY_HOST` (the VPS address) and
   `DEPLOY_KNOWN_HOSTS` (the output of `ssh-keyscan -t ed25519 <VPS address>`,
   checked against the host key on the VPS).

In each Dokploy Compose project:

7. Set `BACKEND_IMAGE` and `CONSOLE_IMAGE` to the `:staging` or `:prod` alias and
   remove `APP_VERSION` and `SENTRY_RELEASE` (the images carry them). Do not
   redeploy by hand before the pipeline has created the alias once.
8. Production only: set `PREDEPLOY_BACKUP=1` once the backup settings from #303
   are in its environment; until then the `predeploy/` dump is skipped.

### Restore test setup (once)

The weekly restore test runs from a schedule, so it cannot use `production`,
which waits for a reviewer and accepts only `v*` tags. It has an environment of
its own:

1. In Cloudflare R2, a token with **Object Read only**, scoped to the production
   backup bucket (`restore-prod`). It can list and read dumps, never write or
   delete them.
2. In GitHub (Settings → Environments), create `restore-test`: deployment branch
   rule `main` only, no reviewer. Secrets: `BACKUP_AGE_IDENTITY` (the age private
   key, from the password manager), `R2_RESTORE_ACCESS_KEY_ID` and
   `R2_RESTORE_SECRET_ACCESS_KEY` (the read-only token),
   `ALERTS_TELEGRAM_BOT_TOKEN` and `ALERTS_TELEGRAM_CHAT_ID`. Variables:
   `R2_ENDPOINT_URL` (the account endpoint) and `R2_BACKUP_BUCKET_NAME` (the
   production backup bucket).
3. Run "Restore test" once by hand (Actions → Restore test → Run workflow) and
   check that it is green and that its summary lists the tables.

Nothing in `restore-test` reaches the VPS, Dokploy or the app's runtime secrets.

### Quetzal image

Build the console image from the repository root so the pnpm workspace and
`packages/api-client` are in the build context:

```bash
docker build -f web/console/Dockerfile -t quetzal:<tag> .
```

It runs the Next.js standalone server as the non-root `nextjs` user on port
3000, with a healthcheck against `/sign-in`. The BFF reads its runtime
configuration from the container environment:

| Variable | Purpose |
| --- | --- |
| `API_BASE_URL` | Backend base URL (`https://api.berlekgroup.com` or staging) |
| `SENTRY_DSN` | Enables server-side error reporting when set; Dokploy sets it as `CONSOLE_SENTRY_DSN` (the console project's DSN) |
| `SENTRY_ENVIRONMENT` | Sentry environment (`staging` or `production`) |
| `SENTRY_RELEASE` | Sentry release; baked into the image as `sha-<gitsha>` at build time |

The console refuses to start without `API_BASE_URL`: in production (and when the
API mocking mode is off) a missing, empty, whitespace-only or invalid
(non-http/https) value stops the server during `instrumentation.ts` `register()`,
so the container healthcheck fails instead of serving a console whose sign-in
always fails. The error names the variable and never prints its value. Development
and tests keep `http://127.0.0.1:8000` as the default.

No build argument or public variable changes the image between environments
(`SENTRY_RELEASE` names the commit, not the environment); the same digest
points at either environment when these values change.

## Observability

- **Sentry** (Django, Celery, Quetzal) reports errors, including failed Telegram
  deliveries from the VPS resource check; Telegram alerts fire only for new issues
  and regressions, not every event. PII is off. The backend reads
  `SENTRY_DSN` and `SENTRY_ENVIRONMENT` and tags every event with
  `release=APP_VERSION`. The backend and Quetzal report to separate Sentry
  projects: `docker-compose.prod.yml` maps Dokploy's `BACKEND_SENTRY_DSN` and
  `CONSOLE_SENTRY_DSN` to each container's `SENTRY_DSN`.
  When the backend runs with `DEBUG=False` or Quetzal runs with
  `NODE_ENV=production` and `SENTRY_DSN` is empty, both log one error line at
  startup, `SENTRY_DSN is not set: error tracking is disabled`, and keep
  serving; development stays quiet and the DSN value is never logged.
- **Better Stack** monitors the API readiness endpoint and Quetzal, and holds
  dead-man's-switch heartbeats for the Celery beat sweep, the daily backup and the
  VPS resource check. The backend pings
  `BETTER_STACK_STALE_PHOTO_HEARTBEAT_URL` after each successful stale-photo
  sweep, `BETTER_STACK_BACKUP_HEARTBEAT_URL` after every upload of a successful
  daily backup, and `BETTER_STACK_RESOURCES_HEARTBEAT_URL` after each successful
  resource check. Beat schedules the sweep every five minutes, so a stopped beat
  leaves the heartbeats unpinned and alerts.
- **Telegram** (one bot, one chat) receives what our own code and workflows post:
  new/regression Sentry issue, a failed backup, weekly restore-test failure, deploy
  result, and disk above 80% or memory above 90%.
- **Better Stack alerts arrive by e-mail** (API or Quetzal down; beat, backup or
  resource heartbeat missed). Better Stack has no native Telegram integration and
  its push alerts need a paid plan, so the owner's Gmail labels its alert e-mails
  `Alertas` (a filter that also never sends them to spam) and the Gmail app notifies
  every message with that label. The monitors must stay unpaused: a paused monitor
  never alerts.
- Disk and memory are checked by `manage.py check_system_resources` from cron on
  the VPS; it posts straight to Telegram with no monitoring agent. Telegram
  delivery or configuration failures are reported to Sentry, and a successful run
  pings the resources heartbeat.
- **No log shipping in 6a.** Every container writes structured JSON to stdout;
  Docker keeps it with `json-file` rotation (10 MB, 3 files) and Dokploy shows
  it. Shipping can be added later without changing the log format.
- Free-tier limits of Sentry and Better Stack are checked when the tickets are
  built; they are not hardcoded here. Better Stack counts uptime monitors and
  heartbeats against one shared free-tier quota.

The backend containers get these values from their explicit environment block in
`docker-compose.prod.yml`; `api`, `worker`, `beat` and `migrate` all receive the
same set, because the worker runs the sweep and the backup and beat schedules them.

| Variable | Purpose |
| --- | --- |
| `SENTRY_DSN` | Enables Django and Celery error reporting when set; Dokploy sets it as `BACKEND_SENTRY_DSN` (the backend project's DSN) |
| `SENTRY_ENVIRONMENT` | Sentry environment (`staging` or `production`) |
| `BETTER_STACK_STALE_PHOTO_HEARTBEAT_URL` | Pinged after each successful stale-photo sweep; empty skips |
| `BETTER_STACK_BACKUP_HEARTBEAT_URL` | Pinged after a successful daily backup; empty skips |
| `BETTER_STACK_RESOURCES_HEARTBEAT_URL` | Pinged after each successful VPS resource check; empty skips |
| `R2_BACKUP_BUCKET_NAME` | Bucket that receives encrypted dumps |
| `R2_BACKUP_ACCESS_KEY_ID` | Write-only token for the backup bucket |
| `R2_BACKUP_SECRET_ACCESS_KEY` | Secret for the backup bucket token |
| `BACKUP_AGE_RECIPIENT` | Public age key that encrypts dumps |
| `BACKUP_ENVIRONMENT` | `production` or `staging`; no default |

## VPS resource alerts

`manage.py check_system_resources` runs from cron and posts **one** Telegram
message when disk is above `ALERT_DISK_THRESHOLD_PERCENT` (default 80) or memory
is above `ALERT_MEMORY_THRESHOLD_PERCENT` (default 90). Both values are Dokploy
environment variables per environment, not constants in the message. The
command stays silent at or below a threshold, so a reading exactly on the
boundary does not alert; both resources above their thresholds still produce a
single message.

Disk and memory are tracked separately in the `health_resourcealertstate` table,
so the state survives container restarts and deploys. The message lifecycle for
each resource is:

- **Alert**: crossing the threshold posts one alert with the current reading and
  threshold.
- **Reminder**: while the resource stays above, later runs post nothing until
  `ALERT_REMINDER_INTERVAL_HOURS` (default 6) have passed since the last message
  for that resource. The reminder includes the current value and how long the
  resource has been above its threshold.
- **Recovery**: going back to or below the threshold posts one recovery message
  with how long it lasted, then clears that resource's state. Crossing again
  later posts a new alert.
- A failed Telegram post does not record the message as sent, so the next cron
  run retries it.

`ALERT_REMINDER_INTERVAL_HOURS` is a Dokploy environment variable next to the
thresholds. The command runs inside the `api` container, reads the host
filesystem and the host's `/proc/meminfo`, and sends straight to the Telegram bot
and chat named by `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. It needs no
monitoring agent and no extra container. Leaving either Telegram variable empty
makes a due alert, reminder or recovery fail loudly in the cron log instead of
silently dropping the message.
A failed Telegram post and missing Telegram settings also report an error event
to Sentry with the reason (the bot token is never sent), while the command still
exits non-zero.

After every successful run the command pings
`BETTER_STACK_RESOURCES_HEARTBEAT_URL` through `ping_heartbeat`; an empty URL
skips the ping, and a failed run does not ping. The Better Stack heartbeat
expects a ping every 5 minutes with a short grace period of 2 minutes, matching
the cron cadence below, so a stopped cron, a failing run or a VPS that is down
raises a Better Stack alert by e-mail (see Observability). Without `SENTRY_DSN` or the heartbeat URL (local
development and tests) the command sends nothing. It is the third Better Stack
heartbeat; heartbeats share the free-tier quota with the uptime monitors, so the
quota is checked whenever the monitor set changes.

The disk reading is the filesystem behind the container's `/`, which is the one
holding Docker's data root (`/var/lib/docker`). That is the VPS disk only because
the VPS has a single data filesystem: `/` on `/dev/sda1`, holding Docker's data
root and with it every volume, Postgres included (checked 2026-12-03 with `df -h` and
`docker info --format '{{.DockerRootDir}}'`). If a second disk or partition is
ever added for volumes or backups, this alert stops covering it (#290).

The VPS hosts both staging and production, so the cron entry targets the
production `api` container directly through its Compose labels instead of a
working directory. Dokploy gives each Compose project its own project name
(#263), so `docker compose exec` from a fixed directory resolves a different
project name and does not find the running container. Install the entry only for
production; running it for both environments sends every alert twice.

```cron
*/5 * * * * docker exec "$(docker ps -q --filter label=com.docker.compose.project=<production project> --filter label=com.docker.compose.service=api | head -n1)" python manage.py check_system_resources >> /var/log/commerce-resources.log 2>&1
```

`<production project>` is the production Compose project name shown in Dokploy.
Run the entry as the `deploy` user, which is in the `docker` group. To test the
thresholds before relying on the alert, run the same container lookup with the
overrides:

```sh
docker exec "$(docker ps -q --filter label=com.docker.compose.project=<production project> --filter label=com.docker.compose.service=api | head -n1)" python manage.py check_system_resources --disk-threshold 95 --memory-threshold 95
```

## Label redirect (`q.berlekgroup.com`)

The Django backend serves the `q.` host. `GET /<store>/<SKU>` returns a **302**
to a per-store target built from a template, so the printed label never changes
(ADR-0035).

- The label host is the `LABEL_HOST` environment variable (for example
  `q.berlekgroup.com`), and it must be covered by `ALLOWED_HOSTS` or the backend
  stops at boot. When it is set, only that host serves label links: every other
  path on it, including `admin/`, `api/` and `media/`, gets the friendly 404
  page, while collected static files (the admin assets) are served from the app
  on every host. Other hosts such as `api.berlekgroup.com` never answer a label
  link. Host matching ignores case and port. Left empty, there is no host
  restriction, which is how local development and the tests run.
- New labels encode `chirgo` as the store slug, and the retired store slugs
  `kawaii`, `anime`, `llaveros`, `home` and `pamika` stay forever as permanent
  aliases of Chirgo's label links. Retired slugs are rejected as future store
  slugs and never resolve as store slugs in the API `X-Store` header or Quetzal.
- A publicly visible product redirects to the storefront product page
  `<base>/<store>/p/<product-slug>?variant=<SKU>`, with `<store>` the canonical
  store slug (`chirgo`), the variant preselected through the `variant` query
  parameter, and `<base>` the storefront absolute base URL: `https://<Store.domain>`
  when the store's domain is set, otherwise the single `STOREFRONT_BASE_URL`
  setting for local development.
- An active product that is not publicly visible (unpublished, in an inactive
  section, and so on) falls back to WhatsApp:
  `https://wa.me/<number>?text=<urlencoded text>`, where the text is
  `Hola <store name>, me interesa <SKU>` (naming Chirgo Store and the SKU) and
  the SKU is URL-encoded. Each store may set its own number; otherwise one
  shared number is used. The short link `/c/<code>` follows the same target
  rules and keeps its alphabet unchanged.
- The shared number is the `LABEL_WHATSAPP_NUMBER` environment variable in each
  Dokploy environment, with the country code (spaces and `+` are stripped). A
  malformed value stops the backend at boot. Left empty, every label that needs
  the WhatsApp fallback for a store without its own number gets the 404 page, so
  set it before the first scan; a publicly visible product still redirects
  without a number.
- The store segment of the link is matched in any case and a trailing slash is
  accepted. On the label host, any other root path gets the same 404 page.
- Unknown or inactive stores, SKUs, products and categories get a minimal
  friendly **404** page ("producto no disponible", plus the store name and link
  for a known store), `noindex`, with no data leak.
- The link format and routes are frozen; only the target rules above change.

## Initial load (once, in production)

Production starts empty. The operator sheet is the source of truth.

1. `createsuperuser` for the platform operator (plus-addressed email).
2. `create_store` for `chirgo` **without** `--owner`; the command accepts no
   owner. Chirgo Store is our one store, and its brands are sections inside it
   (ADR-0042): Kawaii (`kawaii`), Kitsune (`kitsune`), Charmy (`charmy`),
   Abrigadita (`abrigadita`) and Pamika (`pamika`).
3. `create_staff_user --role owner --store chirgo` for the business owner; it
   creates the user and the membership. Then
   `manage.py changepassword <owner-email>` and hand the password over
   out-of-band.
4. `load_catalog_schema --store chirgo --file <schema>` from the versioned
   schema, which lists the sections and the categories of each, with their
   option and attribute schemas, plus suppliers, including the "Por definir"
   placeholder. Category `sku_code` values are unique across the whole store. It
   is idempotent, never deletes and never changes a used `sku_code`; `--dry-run`
   shows the diff first. The file format is `catalog.definition-file` in
   `docs/contracts/catalog.md`.
5. `import_catalog --store chirgo --csv <rows>`, with only a sample of a few
   products per section: the full catalog enters through the Phase 4c product
   entry, in one pass with its photos and labels.
6. `verify_catalog_import --manifest <catalog-manifest.json>` reads the manifest
   that points at `chirgo`'s definition and rows and reports every mismatch in
   stores, categories, suppliers, designs, products, variants and SKUs (prices
   and attributes included). It is read-only, exits nonzero on any mismatch,
   supports `--json` and `--ignore-extra`, and excludes images. The manifest
   format is `catalog.import-manifest` in `docs/contracts/catalog.md`.
7. Photos from the local database are not migrated; they are taken in
   production. The `sku,quantity` stock sheets are imported in Phase 5.

## Staff accounts

- The **platform operator** is the only superuser and uses it only for the
  Django admin and operations. The operator and the business owner are the same
  person, with two distinct emails (plus-addressing, e.g.
  `name+admin@gmail.com` for the superuser).
- The **business owner** is a normal User with the `owner` role on Chirgo Store
  and `is_staff = False`. The owner uses Quetzal, not the Django admin.
- `create_staff_user --email <e> --store <slug> --role <role>` creates a user
  with an unusable password if absent and grants or keeps the membership. It
  never resets a password and never escalates a role silently. An inactive
  membership is left untouched and the command exits nonzero unless
  `--reactivate` is passed; with it, the membership becomes active again (an
  escalation is still refused).
- The operator sets passwords with `manage.py changepassword <email>` on the VPS
  and hands them over out-of-band. Passwords are never printed or stored in
  plaintext.
- Staff are never superusers; an inactive membership grants nothing.
- No email invites, self-service resets or Quetzal 2FA in 6a.

## Phase 6a exit checklist

- [ ] A staff member signs in to Quetzal in production from a phone.
- [ ] The imported sample matches its sheet (`verify_catalog_import` clean).
- [ ] A photo taken in production joins the product's carousel.
- [ ] `LABEL_WHATSAPP_NUMBER` is set in production.
- [ ] `LABEL_HOST` is set and covered by `ALLOWED_HOSTS`; only that host serves
  label links, its admin, API and media paths return the friendly 404, and
  collected static files are served on every host.
- [ ] `CSRF_TRUSTED_ORIGINS` is set in production and staging.
- [ ] `q.berlekgroup.com/<store>/<SKU>` redirects and unknown links 404.
- [ ] `api.berlekgroup.com/<store>/<SKU>` does not answer a label link.
- [ ] Both uptime monitors (API readiness, Quetzal) are unpaused, and a "Send test
  alert" from each reaches the owner's phone as a Gmail `Alertas` notification.
- [ ] Telegram alerts arrive (a deploy result and a failed backup or resource alert).
- [ ] `BETTER_STACK_RESOURCES_HEARTBEAT_URL` is set with a 5-minute ping interval
  and a short grace period; a missed or failed resource check alerts by e-mail,
  and a Telegram delivery failure during a resource alert reaches Sentry. The
  uptime monitors and heartbeats together fit the Better Stack free-tier quota.
- [ ] A restore test restores the newest production dump.
- [ ] Dokploy dashboard `:3000` confirmed closed from outside.
- [ ] All of this before 26 December 2026.
