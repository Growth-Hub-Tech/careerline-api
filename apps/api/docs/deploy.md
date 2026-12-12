# Deploy the API with Docker on DigitalOcean

One DigitalOcean server (a Droplet) runs four Docker containers from `deploy/docker-compose.yml`: Postgres, the API, the background worker and Caddy, which serves HTTPS and gets the certificate itself. GitHub Actions builds the API image and deploys it every time CI passes on `dev`. The website on Netlify calls `https://API-HOST`.

```
push to dev ─► CI ─pass─► Deploy: build image ─► ghcr.io ─► SSH to Droplet ─► docker compose up
                                                                              ├─ caddy  :443
                                                                              ├─ api    (migrates on start)
                                                                              ├─ worker
                                                                              └─ db     (Postgres, private)
```

Checked against DigitalOcean, GitHub and Netlify in December 2026.

Replace these everywhere:

| Placeholder | Example |
|---|---|
| `SERVER-IP` | the Droplet's IPv4 address (step 3.9), e.g. `203.0.113.10` |
| `API-HOST` | the API's address, without `https://` (step 5), e.g. `203-0-113-10.sslip.io` |
| `YOUR-SITE` | the Netlify website, e.g. `https://careerline.netlify.app` (no `/` at the end) |

You need: a Mac with Terminal, admin access to `Growth-Hub-Tech/careerline-api` on GitHub, the `careerline-api` repo on your Mac, your Paystack **test** secret key (`sk_test_...`).

---

# Part 1: The server

## 1. Make an SSH key on your Mac

1. Open **Terminal**.
2. Run:
   ```bash
   ssh-keygen -t ed25519 -C "careerline-droplet"
   ```
3. Press **Enter** three times.
4. Copy the public key:
   ```bash
   pbcopy < ~/.ssh/id_ed25519.pub
   ```

## 2. Create the DigitalOcean account and add the key

1. Sign up at <https://cloud.digitalocean.com/registrations/new>. Add a payment method when asked.
2. Open <https://cloud.digitalocean.com/account/security>.
3. Under **SSH Keys**, click **Add SSH Key**.
4. Paste into **Public Key** (Cmd+V). **Name**: `my-mac`.
5. Click **Add SSH Key**.

## 3. Create the Droplet

1. Open <https://cloud.digitalocean.com/droplets/new>.
2. **Choose Region**: **London** or **Frankfurt**.
3. **Choose an image** → **OS** tab → **Ubuntu** → **26.04 (LTS) x64**.
4. **Choose configuration type** (if shown): **Bundled**.
5. **Choose a Droplet Plan**: **Basic** → **Regular** → **2 GB** memory / **1 vCPU**.
6. **Authentication** → **SSH Keys** tab → tick `my-mac`.
7. Tick **Enable automated backups** → **Weekly Backups** (recommended).
8. Tick **Improved Metrics and monitoring (free)**.
9. **Finalize Details** → **Hostname**: `careerline-api` → click **Create Droplet**. When the progress bar ends, copy the **IPv4** address: this is `SERVER-IP`.

## 4. Create the firewall

Docker opens ports past the server's own firewall (`ufw`), so use DigitalOcean's firewall, which sits outside the server.

1. Open <https://cloud.digitalocean.com/networking/firewalls/new>.
2. **Name**: `careerline-api`.
3. **Inbound Rules**: keep **SSH**. Click **New rule** → **HTTP**. Click **New rule** → **HTTPS**.
4. **Outbound Rules**: keep the defaults.
5. **Apply to Droplets**: type `careerline-api`, pick it.
6. Click **Create Firewall**.

## 5. Choose the API's address

The website is on `https://`, so the API must be on `https://` too: browsers block an `https` page from calling `http://SERVER-IP`, and the sign-in cookie only works over HTTPS. HTTPS needs a name, not a bare IP.

**No domain yet:** use the free name [sslip.io](https://sslip.io) gives every IP. Write `SERVER-IP` with `-` instead of `.` and add `.sslip.io`:

| `SERVER-IP` | `API-HOST` |
|---|---|
| `203.0.113.10` | `203-0-113-10.sslip.io` |

Nothing to sign up for or set. Check on your Mac:
```bash
dig +short API-HOST
```
It must print `SERVER-IP`.

**Later, with a domain:** at your domain company's **DNS** settings add an `A` record, **Host** `api`, **Value** `SERVER-IP`. Then `API-HOST` is `api.your-domain.com`. To switch, change `API_DOMAIN` in `.env` (step 7), run `docker compose up -d --wait` (step 15), and change `API_URL` (step 9), `VITE_API_URL` (step 12) and the Paystack URLs (step 13).

## 6. Install Docker

1. Log in:
   ```bash
   ssh root@SERVER-IP
   ```
   Type `yes` at the fingerprint question.
2. Update:
   ```bash
   apt update && apt -y upgrade
   ```
   If a purple screen appears, press **Enter**.
3. Install Docker (engine and Compose):
   ```bash
   curl -fsSL https://get.docker.com | sh
   docker compose version
   ```
   The last line must print `Docker Compose version v5...` (or newer).
4. Create the `deploy` user that runs the app:
   ```bash
   adduser --disabled-password --gecos "" deploy
   usermod -aG docker deploy
   mkdir -p /home/deploy/.ssh
   cp /root/.ssh/authorized_keys /home/deploy/.ssh/
   chown -R deploy:deploy /home/deploy/.ssh
   chmod 700 /home/deploy/.ssh && chmod 600 /home/deploy/.ssh/authorized_keys
   mkdir -p /srv/careerline && chown deploy:deploy /srv/careerline
   ```
5. Get the server's fingerprint (GitHub checks it in step 9). Copy what it prints, it starts with `SHA256:`:
   ```bash
   ssh-keygen -l -f /etc/ssh/ssh_host_ed25519_key.pub | cut -d ' ' -f2
   ```
6. `exit`.

## 7. Copy the Compose files and write the settings

1. On your Mac, in the `careerline-api` repo:
   ```bash
   git checkout dev && git pull
   scp deploy/docker-compose.yml deploy/Caddyfile deploy/.env.example deploy@SERVER-IP:/srv/careerline/
   ```
2. Log in as `deploy`:
   ```bash
   ssh deploy@SERVER-IP
   cd /srv/careerline
   cp .env.example .env
   chmod 600 .env
   ```
3. Make two random values and keep them for the next step:
   ```bash
   openssl rand -hex 24   # POSTGRES_PASSWORD
   openssl rand -hex 32   # SECRET_KEY
   ```
4. Open the file:
   ```bash
   nano .env
   ```
5. Change these lines (no quotes, no spaces around `=`):
   ```ini
   API_DOMAIN=API-HOST
   POSTGRES_PASSWORD=the first value
   SECRET_KEY=the second value
   FRONTEND_URL=YOUR-SITE
   CORS_ORIGINS=YOUR-SITE,http://localhost:5173
   PAYSTACK_SECRET_KEY=sk_test_YOUR-KEY
   ```
   Leave the rest as it is.
6. Save: **Ctrl+O**, **Enter**. Exit: **Ctrl+X**. Then `exit`.

What the settings mean:

| Setting | Value |
|---|---|
| `API_IMAGE` | Which image runs. The pipeline sets it on every deploy. |
| `APP_ENV` | `staging` loads the question bank and demo accounts on every start. `production` for the real server. |
| `CORS_ORIGINS` | Every website address allowed to call the API, comma-separated. |
| `FRONTEND_URL` | The website. Paystack sends people back here. |
| `SESSION_COOKIE_SAMESITE` | `none` while the site is on `netlify.app`. `lax` once site and API share your own domain. |
| `PAYSTACK_SECRET_KEY` | Without it, buying credits answers **503 Service Unavailable**. |
| `POSTGRES_PASSWORD` | Never change it after the first start: the database keeps the first one. |
| `OPENAI_API_KEY`, `SENTRY_DSN` | Optional on staging. Without one, production starts and logs a `setting_missing` error. |
| `AI_SECRETS_KEY` | Encrypts the AI provider keys admins enter (Fernet; comma-separated to rotate, new key first). Without it, provider keys cannot be saved. |

Nothing starts yet: there is no image until the pipeline builds one (Part 2).

---

# Part 2: The pipeline

## 8. Make a key for GitHub Actions

On your Mac:
```bash
ssh-keygen -t ed25519 -C "github-actions-careerline" -f ~/.ssh/careerline_actions -N ""
ssh-copy-id -i ~/.ssh/careerline_actions.pub deploy@SERVER-IP
ssh -i ~/.ssh/careerline_actions deploy@SERVER-IP "docker ps"
```
The last line must print a header line (`CONTAINER ID ...`) with no error.

## 9. Create the `staging` environment in GitHub

1. Open <https://github.com/Growth-Hub-Tech/careerline-api> → **Settings**.
2. Left menu: **Environments** → **New environment** → **Name**: `staging` → **Configure environment**.
3. **Deployment branches and tags** → **Selected branches and tags** → **Add deployment branch or tag rule** → `dev` → **Add rule**.
4. **Environment secrets** → **Add environment secret**, once for each:

| Name | Value |
|---|---|
| `DEPLOY_HOST` | `SERVER-IP` |
| `DEPLOY_USER` | `deploy` |
| `DEPLOY_SSH_KEY` | the whole private key: `pbcopy < ~/.ssh/careerline_actions` (with the `-----BEGIN` and `-----END` lines) |
| `DEPLOY_FINGERPRINT` | the `SHA256:...` value from step 6.5 |

5. **Environment variables** → **Add environment variable**:

| Name | Value |
|---|---|
| `API_URL` | `https://API-HOST` |

## 10. Add the workflow

In the `careerline-api` repo on your Mac, create `.github/workflows/deploy.yml`:

```yaml
name: Deploy

on:
  # after CI passes on a push to dev
  workflow_run:
    workflows: [CI]
    types: [completed]
    branches: [dev]
  # by hand, also to roll back: Actions → Deploy → Run workflow
  workflow_dispatch:
    inputs:
      ref:
        description: Commit SHA to deploy (empty = latest dev)
        required: false

# one deploy at a time; a newer one waits instead of cutting an older one off
concurrency:
  group: deploy-staging
  cancel-in-progress: false

env:
  IMAGE: ghcr.io/growth-hub-tech/careerline-api
  REF: ${{ github.event.workflow_run.head_sha || inputs.ref || 'dev' }}

jobs:
  build:
    if: >-
      github.event_name == 'workflow_dispatch' ||
      (github.event.workflow_run.conclusion == 'success' && github.event.workflow_run.event == 'push')
    runs-on: ubuntu-latest
    permissions:
      contents: read
      packages: write
    outputs:
      image: ${{ steps.tag.outputs.image }}
    steps:
      - uses: actions/checkout@v7
        with:
          ref: ${{ env.REF }}

      - id: tag
        run: echo "image=$IMAGE:sha-$(git rev-parse --short=12 HEAD)" >> "$GITHUB_OUTPUT"

      - uses: docker/setup-buildx-action@v4

      - uses: docker/login-action@v4
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}

      - uses: docker/build-push-action@v7
        with:
          context: .
          push: true
          tags: |
            ${{ steps.tag.outputs.image }}
            ${{ env.IMAGE }}:dev
          cache-from: type=gha
          cache-to: type=gha,mode=max

  deploy:
    needs: build
    runs-on: ubuntu-latest
    timeout-minutes: 10
    permissions:
      contents: read
      packages: read
    environment:
      name: staging
      url: ${{ vars.API_URL }}/healthz
    steps:
      - uses: actions/checkout@v7
        with:
          ref: ${{ env.REF }}
          sparse-checkout: deploy

      - name: Copy the Compose files
        uses: appleboy/scp-action@v1.0.0
        with:
          host: ${{ secrets.DEPLOY_HOST }}
          username: ${{ secrets.DEPLOY_USER }}
          key: ${{ secrets.DEPLOY_SSH_KEY }}
          fingerprint: ${{ secrets.DEPLOY_FINGERPRINT }}
          source: deploy/docker-compose.yml,deploy/Caddyfile
          target: /srv/careerline
          strip_components: 1

      - name: Pull and restart
        uses: appleboy/ssh-action@v1.2.5
        env:
          NEW_IMAGE: ${{ needs.build.outputs.image }}
          GHCR_USER: ${{ github.actor }}
          GHCR_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        with:
          host: ${{ secrets.DEPLOY_HOST }}
          username: ${{ secrets.DEPLOY_USER }}
          key: ${{ secrets.DEPLOY_SSH_KEY }}
          fingerprint: ${{ secrets.DEPLOY_FINGERPRINT }}
          envs: NEW_IMAGE,GHCR_USER,GHCR_TOKEN
          command_timeout: 8m
          script: |
            set -euo pipefail
            cd /srv/careerline
            echo "$GHCR_TOKEN" | docker login ghcr.io -u "$GHCR_USER" --password-stdin
            trap 'docker logout ghcr.io > /dev/null' EXIT
            echo "Was: $(grep '^API_IMAGE=' .env)"
            sed -i "s|^API_IMAGE=.*|API_IMAGE=$NEW_IMAGE|" .env
            docker compose pull --quiet api worker
            if ! docker compose up -d --wait --wait-timeout 180; then
              docker compose logs --tail 80 api
              exit 1
            fi
            docker image prune -f > /dev/null
            echo "Now: $NEW_IMAGE"

      - name: Check from outside
        run: curl -fsS --retry 10 --retry-delay 5 --retry-all-errors "${{ vars.API_URL }}/healthz"
```

Commit and push:
```bash
git add .github/workflows/deploy.yml
git commit -m "ci: build the Docker image and deploy dev to DigitalOcean"
git push origin dev
```

## 11. Watch the first deploy

1. Repo → **Actions** tab. **CI** runs first; when it is green, **Deploy** starts by itself.
2. Open the **Deploy** run: **build** pushes the image, **deploy** starts it on the server.
3. A green tick means the server runs the new commit and `https://API-HOST/healthz` answers. The first deploy takes longer: Caddy gets the certificate and the API loads the seed data.

Check from your Mac:
```bash
curl https://API-HOST/healthz
```
It must print `"status":"healthy"`.

---

# Part 3: The website and Paystack

## 12. Point the Netlify website at the API

1. <https://app.netlify.com> → the CareerLine project.
2. Left menu: **Project configuration** → **Environment variables**.
3. **Add a variable** → **Add a single variable**. **Key**: `VITE_API_URL`.
4. **Different value for each deploy context**:
   - **Branch deploys** (the `dev` test site): `https://API-HOST/api/v1`
   - **Production**: `https://API-HOST/api/v1` (until there is a production API)
5. Click **Create variable**.
6. Rebuild the test site. In the `careerline` website repo on your Mac:
   ```bash
   git checkout dev && git pull
   git commit --allow-empty -m "chore: redeploy with the DigitalOcean API"
   git push origin dev
   ```
7. Netlify → **Deploys**: wait for the `dev` deploy to show **Published**.

This Netlify variable wins over `VITE_API_URL` in the website's `.env.staging` file. Update that file too, so both match.

## 13. Paystack

1. <https://dashboard.paystack.com> → **Settings** → **API Keys & Webhooks**, in **Test Mode**.
2. **Test Webhook URL**: `https://API-HOST/api/v1/payments/webhooks/paystack`
3. **Test Callback URL**: `YOUR-SITE/payments/callback`
4. **Save changes**.

## 14. Check everything

On `YOUR-SITE`:

1. Sign in: `demo.learner@example.com` / `demo-password-not-secret` (only with `APP_ENV=staging`).
2. Take a test to the end, open the result, click **Download your report**: a PDF downloads.
3. Billing → buy a credit pack: Paystack's test checkout opens.

| What you see | Fix |
|---|---|
| Browser console says **CORS** | Fix `CORS_ORIGINS` in `.env`, then step 15 "after changing `.env`" |
| Signed out on the next page | `SESSION_COOKIE_SAMESITE=none`; the API must be on `https://` |
| Site can't reach the API / certificate error | `API_DOMAIN` in `.env` must be `API-HOST` exactly, and `dig +short API-HOST` must print `SERVER-IP`; then `docker compose restart caddy` and read `docker compose logs caddy` |
| Billing **503** | `PAYSTACK_SECRET_KEY` missing or wrong; the API log says `payments_not_configured` or `paystack_refused` |

---

# Part 4: Day to day

All on the server: `ssh deploy@SERVER-IP`, then `cd /srv/careerline`.

## 15. Look, restart, change settings

```bash
docker compose ps                        # what runs, and health
docker compose logs -f --tail 100 api    # API log (Ctrl+C to stop); also: worker, caddy, db
docker compose restart api worker        # restart
```

After changing `.env` (a restart does not reload it):
```bash
docker compose up -d --wait
```

## 16. Roll back

1. Find the last good commit: an older green **Deploy** run → **deploy** job → line `Now: ...sha-<commit>`, or `git log --oneline` on your Mac.
2. Repo → **Actions** → **Deploy** (left list) → **Run workflow** → branch `dev` → paste the commit SHA → **Run workflow**.

A rollback does not undo database migrations. If the bad commit added a migration, fix forward with a new commit.

**Rolling back to a commit from before the monorepo** (any commit where the API was not yet in `apps/api`) does not work through **Run workflow**: the workflow builds from `apps/api`, which that commit does not have. Its image already exists in the registry, so switch the server back to it instead. As `root` on the server:

```bash
cd /srv/careerline
grep '^API_IMAGE=' .env                          # the image running now
sed -i 's|^API_IMAGE=.*|API_IMAGE=ghcr.io/growth-hub-tech/careerline-api:sha-<12-char commit>|' .env
docker compose pull api worker && docker compose up -d --wait
curl -fsS https://<your API address>/healthz
```

The `sha-<12-char commit>` tag is in the older Deploy run's `Now: ...` line. You may need `docker login ghcr.io` first, with a GitHub token that can read packages.

## 17. Backups

As `root` on the server:

1. Daily dump at 02:30, kept 7 days:
   ```bash
   mkdir -p /var/backups/careerline
   cat > /etc/cron.d/careerline-backup <<'EOF'
   30 2 * * * root cd /srv/careerline && docker compose exec -T db pg_dump -U careerline -Fc careerline > /var/backups/careerline/careerline-$(date +\%F).dump && find /var/backups/careerline -name '*.dump' -mtime +7 -delete
   EOF
   ```
2. Test it now:
   ```bash
   cd /srv/careerline && docker compose exec -T db pg_dump -U careerline -Fc careerline > /var/backups/careerline/test.dump && ls -lh /var/backups/careerline
   ```
3. Restore one:
   ```bash
   cd /srv/careerline
   docker compose stop api worker
   docker compose exec -T db pg_restore -U careerline -d careerline --clean --if-exists < /var/backups/careerline/careerline-YYYY-MM-DD.dump
   docker compose start api worker
   ```

These files are on the same server. The Droplet backups (step 3.7) keep a copy of the whole server elsewhere.

## 18. When a deploy fails

| Where | Meaning | Fix |
|---|---|---|
| CI | Lint, types or tests failed | Nothing deployed. Fix and push. |
| build: `denied` pushing to ghcr.io | The organisation blocks new packages | GitHub org → **Settings** → **Packages** → allow members to create **Private** packages |
| deploy: `handshake failed` / `unable to authenticate` | Wrong key or user | Check `DEPLOY_SSH_KEY` (whole file) and `DEPLOY_USER`; repeat step 8 |
| deploy: fingerprint mismatch | Wrong `DEPLOY_FINGERPRINT`, or the Droplet was rebuilt | Repeat step 6.5, update the secret |
| deploy: `up` fails, API log printed | The API crashed starting (often a setting or migration) | Read the printed log; fix `.env` (step 15) or the code |
| Check from outside | Caddy or DNS problem | `docker compose logs caddy` |

## 19. Production later

1. A second Droplet, same steps, with `APP_ENV=production`, the live Paystack key (`sk_live_...`), `SENTRY_DSN`, `SESSION_COOKIE_SAMESITE=lax`, only `https://` addresses in `CORS_ORIGINS` (no localhost), and a real domain with the website and API on it (e.g. `app.your-domain.com` and `api.your-domain.com`). With an unsafe one, the API refuses to start and logs why; without the live Paystack key or `SENTRY_DSN` it starts and logs a `setting_missing` error (`docs/launch.md`).
2. A `production` environment in GitHub (step 9) limited to `main`, with **Required reviewers** ticked so each production deploy waits for your approval.
3. Copy `deploy.yml` to `deploy-production.yml`: `branches: [main]`, `environment.name: production`, concurrency group `deploy-production`, `'dev'` → `'main'` in `REF`, and tag `:main` instead of `:dev`.
