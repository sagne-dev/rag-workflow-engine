# Operations

How to run the platform on a server. All commands run on the server, as root, in the project folder (`/opt/rag`), unless stated otherwise.

`infra/production/compose.sh` is `docker compose` with the right files and settings:

```bash
bash infra/production/compose.sh ps
```

```bash
bash infra/production/compose.sh logs --tail 100 api worker
```

## What you need
- A server with Linux (x86-64) and Docker. In the rehearsal the idle platform used about 1.7 GB of memory; 4 GB is the minimum, 8 GB leaves room for growth.
- Two domains that point to the server, for example `app.example.com` and `login.example.com`.
- An email service that offers SMTP. Without it nobody can confirm an address, so nobody can sign in.
- An OpenAI key, and an Anthropic key if Claude writes the answers. Set a spending limit there too. Gemini's free plan can replace both, but only for documents that need no privacy (see `settings.example`).
- S3-compatible storage for backups, **at another company** than the server.
- Recommended: a service that opens an address every few minutes and one that expects a nightly call. Many offer both.

The server's firewall should admit only ports 80, 443, and SSH. SSH should accept only keys. Switch on automatic security updates of the operating system.

## First installation
1. Publish a version (see "Publish a version"). The images appear under "Packages" on GitHub, at first private: set both to public, or run `docker login ghcr.io` on the server with a token that may only read packages.
2. Get the project and the version:

   ```bash
   git clone https://github.com/sagne-dev/rag-workflow-engine /opt/rag && cd /opt/rag && git checkout v1.0.0
   ```

3. Create the secrets, then fill in the settings at the top of the file:

   ```bash
   bash infra/production/setup.sh
   ```

   ```bash
   nano infra/production/.env
   ```

4. **Copy `infra/production/.env` to your password manager.** It is not part of the backups. Without `BACKUP_PASSWORD` no backup can be read; without `INTEGRATION_ENCRYPTION_KEY` every GitHub token must be entered again.
5. Start. The first start takes a few minutes:

   ```bash
   bash infra/production/compose.sh up --detach --wait
   ```

6. Make the first backup:

   ```bash
   bash infra/production/backup.sh
   ```

7. Repeat it every night:

   ```bash
   echo '30 2 * * * root bash /opt/rag/infra/production/backup.sh 2>&1 | logger -t rag-backup' > /etc/cron.d/rag-backup
   ```

8. Open the app, register, confirm the address, and create your organization. A new organization has no AI budget. Grant one:

   ```bash
   bash infra/production/compose.sh run --rm migrate python -m app.commands.budgets set <short-name> 20
   ```

9. Create your own administrator of the login server and delete the temporary one: see "Login server".
10. Set up the alerts below, and try a restore on a second, empty server before you rely on the backups.

## Alerts
| Alert | How |
| --- | --- |
| Site down | Open `https://<app domain>/api/health` every few minutes. It answers 200 only if the web app, API, database, and Redis work. Watch `https://<login domain>/realms/rag/.well-known/openid-configuration` as well. |
| Backup missed | Put the address of a service that expects a call every day into `BACKUP_PING_URL`. |
| Jobs stuck | Metric `app.jobs.oldest_wait` above 900 seconds |
| Disk nearly full | Metric `app.disk.used` above 0.8 |
| Budget nearly reached | Metric `app.ai.budget.used` above 0.8 |

The last three need a service that receives OpenTelemetry metrics: set `OTEL_EXPORTER_OTLP_ENDPOINT` and `OTEL_EXPORTER_OTLP_HEADERS`.

**Jobs stuck:** look at `compose.sh ps` and the worker's log. `compose.sh restart worker scheduler` is safe: interrupted jobs start again.

**Disk full:** `docker system df` shows what uses it. `docker image prune --all` removes old versions. Uploads and databases grow with use; then the server needs a larger disk.

## Publish a version
On your own computer, with all checks green on `main`:

```powershell
git tag v1.0.0
```

```powershell
git push origin v1.0.0
```

GitHub repeats the checks and publishes the images. It has no access to the server.

## Update
Run it inside `tmux`, so that a lost connection does not interrupt it:

```bash
bash infra/production/update.sh v1.1.0
```

It makes a backup, downloads the version, stops the app, copies the databases, starts the new version, and waits until it is healthy. In the rehearsal with little data the app was unavailable for one and a half to three minutes. If the new version fails, the previous one returns with the data from before; that takes a few minutes more. If it was interrupted, delete `infra/production/.lock` and check `compose.sh ps` and `VERSION` in `.env`; when in doubt, restore the backup that the update made.

An update cannot move PostgreSQL to a new major version; that needs a restore into a new volume.

## Restore
A backup contains both databases and all files, at most 24 hours old. This replaces everything on the server. In the rehearsal with little data it took about two minutes; try it with your own amount of data.

```bash
bash infra/production/restore.sh list
```

```bash
bash infra/production/restore.sh latest
```

**The server is lost:** do steps 2 and 3 of the installation on a new one, with the version that `restore.sh list` shows as tag, and use the `.env` from your password manager instead of a new one. Set `VERSION` in it to that same version, because updates change it. Then restore, point the domains to the new server, and set up the nightly backup again.

Everyone must sign in again. Requests that were sent after the backup are waiting again; before sending, the worker looks for an existing ticket.

Backups are kept for 30 days, so deleted documents and accounts remain in them that long. After a restore, delete again what was deleted since the backup.

## Login server
Its admin page is reachable only through the server. On your own computer:

```powershell
ssh -L 8080:localhost:8080 root@<server>
```

Then open http://localhost:8080 and sign in as `admin` with `KEYCLOAK_ADMIN_PASSWORD`. In the realm `master`, create a user with the role `admin`, a long password, and a second factor. Sign in as that user and delete the temporary `admin`.

The realm `rag` holds the people who use the app: there you can lock an account, end its sessions, or require a new password. `realm.json` is read only at the very first start; later changes to email or password rules are made on this page.

## Change a key
Change the value in `.env`, run the command, and update the copy in your password manager. `up` means `bash infra/production/compose.sh up --detach --wait`.

| Key | What to do |
| --- | --- |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `BACKUP_ACCESS_KEY_ID` and its secret | Create the new key at the provider, change it, `up`, then delete the old one there. |
| `REDIS_PASSWORD` | `up` |
| `SESSION_ENCRYPTION_KEY` | `up`. Everyone must sign in again. |
| `WEB_CLIENT_SECRET` | On the login server's admin page, realm `rag`, client `rag-web`, "Credentials": enter the same value, then `up`. |
| `SMTP_PASSWORD` | Same page, "Realm settings", "Email". Also change `.env`. |
| `APP_OWNER_PASSWORD`, `APP_USER_PASSWORD`, `KEYCLOAK_DB_PASSWORD`, `POSTGRES_PASSWORD` | First run `bash infra/production/compose.sh exec postgres psql -U postgres -c "\password app_owner"` (or `app_user`, `keycloak`, `postgres`) and enter the new value, then change `.env` and `up`. |
| `INTEGRATION_ENCRYPTION_KEY` | `up`. All connections stop working until their tokens are entered again. |
| `BACKUP_PASSWORD` | Run `bash infra/production/compose.sh run --rm backup key passwd`, then change `.env`. |

## A key or token leaked
- **AI key:** delete it at the provider first, then replace it as above. Check the usage there.
- **GitHub token of an organization:** its owner revokes it at GitHub and enters a new one under Settings.
- **A person's account:** on the login server's admin page end the sessions and require a new password. Access tokens that are already issued work for up to 15 minutes; removing the person from the organization takes effect at once.
- **`.env` or the whole server:** assume that everything was read. Set up a new server, restore there, replace every key in the table, revoke all GitHub tokens, and end all sessions. Judge with a lawyer whether you have to inform people.

## The AI service is down
Questions fail with a message, and documents wait and are tried again a few times. Documents that failed in the end can be processed again on the Documents page. Look at the provider's status page. To let the other company write the answers, change `CHAT_PROVIDER`, `CHAT_MODEL`, and the key, then `up`. Changing `EMBEDDING_PROVIDER` makes every document unsearchable until it is processed again, so wait instead. With Gemini, the message "has reached its usage limit" means that the free plan allows no more for now.

## The budget is reached
Questions and uploads are refused until the next month begins (UTC). Show and change budgets:

```bash
bash infra/production/compose.sh run --rm migrate python -m app.commands.budgets list
```

`TOTAL_MONTHLY_BUDGET_USD` in `.env` limits all organizations together; after a change, `up`.

## Rehearse on your own computer
This runs the production setup with invented settings and a mailbox at http://localhost:8025 that catches every email. It needs Git Bash on Windows, and ports 80 and 443. It cannot reach the AI service.

```bash
docker build -t ghcr.io/sagne-dev/rag-workflow-api:rehearsal services/api && docker build -t ghcr.io/sagne-dev/rag-workflow-web:rehearsal apps/web
```

```bash
bash infra/production/rehearsal/start.sh rehearsal && bash infra/production/rehearsal/check.sh
```

The browser test in `apps/web/tests/rehearsal` signs up and uploads a file. With `REHEARSAL=1` before them, `backup.sh`, `restore.sh`, and `compose.sh` work there too. The backups go into the volume `rag-production_backups`. Remove everything with `REHEARSAL=1 bash infra/production/compose.sh --profile tools down --volumes` and delete `infra/production/.env`.
