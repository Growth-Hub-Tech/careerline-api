# Continuous deployment: GitHub Actions → DigitalOcean

Every push to `dev` runs CI (`.github/workflows/ci.yml`). When CI passes, a second workflow, `Deploy`, logs in to the Droplet over SSH, checks out that exact commit, installs the packages and restarts the API and the worker. The API migrates the database as it starts. The deploy fails, and says so in GitHub, if the API is not ready within a minute.

```
push to dev ──► CI (lint, types, tests) ──pass──► Deploy ──SSH──► Droplet
                                                                    git checkout <sha>
                                                                    pip install
                                                                    systemctl restart
                                                                    wait for /readyz
```

Do `docs/deploy-digitalocean.md` first. This page assumes the Droplet runs the app as the `deploy` user from `/srv/careerline-api`.

Replace `SERVER-IP` and `YOUR-DOMAIN` as in that doc. Checked against GitHub and `appleboy/ssh-action` v1.2.5 in December 2026.

---

## 1. Make a key for GitHub Actions

On your Mac, in **Terminal**:

```bash
ssh-keygen -t ed25519 -C "github-actions-careerline" -f ~/.ssh/careerline_actions -N ""
```

This makes two files: `~/.ssh/careerline_actions` (private, goes to GitHub) and `~/.ssh/careerline_actions.pub` (public, goes to the server).

## 2. Let that key log in to the server

```bash
ssh-copy-id -i ~/.ssh/careerline_actions.pub deploy@SERVER-IP
```

Check it works:

```bash
ssh -i ~/.ssh/careerline_actions deploy@SERVER-IP "echo ok"
```

It must print `ok`.

## 3. Let `deploy` restart the app (and nothing else)

1. Log in as root:
   ```bash
   ssh root@SERVER-IP
   ```
2. Add the rule:
   ```bash
   echo 'deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart careerline-api careerline-worker' > /etc/sudoers.d/careerline-deploy
   chmod 440 /etc/sudoers.d/careerline-deploy
   visudo -cf /etc/sudoers.d/careerline-deploy
   ```
   The last line must print `parsed OK`.
3. Get the server's fingerprint (GitHub uses it to know it talks to your server):
   ```bash
   ssh-keygen -l -f /etc/ssh/ssh_host_ed25519_key.pub | cut -d ' ' -f2
   ```
   Copy what it prints (starts with `SHA256:`).
4. `exit`.

## 4. Create the `staging` environment and its secrets in GitHub

1. Open <https://github.com/Growth-Hub-Tech/careerline-api>.
2. Click **Settings** (top bar of the repository).
3. Left menu: **Environments** → **New environment**.
4. **Name**: `staging` → **Configure environment**.
5. Under **Deployment branches and tags**, choose **Selected branches and tags** → **Add deployment branch or tag rule** → type `dev` → **Add rule**.
6. Under **Environment secrets**, click **Add environment secret** four times:

| Name | Value |
|---|---|
| `DEPLOY_HOST` | `SERVER-IP` |
| `DEPLOY_USER` | `deploy` |
| `DEPLOY_SSH_KEY` | the whole private key. Copy it with `pbcopy < ~/.ssh/careerline_actions`, including the `-----BEGIN` and `-----END` lines |
| `DEPLOY_FINGERPRINT` | the `SHA256:...` value from step 3.3 |

7. Under **Environment variables**, click **Add environment variable**:

| Name | Value |
|---|---|
| `API_URL` | `https://api.YOUR-DOMAIN` |

## 5. Add the workflow

On your Mac, in the `careerline-api` repository, on the `dev` branch, create `.github/workflows/deploy.yml`:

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
        description: Commit SHA or branch to deploy
        required: true
        default: dev

# one deploy at a time; a newer one waits instead of cutting an older one off
concurrency:
  group: deploy-staging
  cancel-in-progress: false

permissions:
  contents: read

jobs:
  deploy:
    if: >-
      github.event_name == 'workflow_dispatch' ||
      (github.event.workflow_run.conclusion == 'success' && github.event.workflow_run.event == 'push')
    runs-on: ubuntu-latest
    timeout-minutes: 10
    environment:
      name: staging
      url: ${{ vars.API_URL }}/healthz
    steps:
      - name: Deploy over SSH
        uses: appleboy/ssh-action@v1.2.5
        env:
          REF: ${{ github.event.workflow_run.head_sha || inputs.ref }}
        with:
          host: ${{ secrets.DEPLOY_HOST }}
          username: ${{ secrets.DEPLOY_USER }}
          key: ${{ secrets.DEPLOY_SSH_KEY }}
          fingerprint: ${{ secrets.DEPLOY_FINGERPRINT }}
          envs: REF
          command_timeout: 8m
          script: |
            set -euo pipefail
            cd /srv/careerline-api
            git fetch --prune origin
            SHA=$(git rev-parse --verify --quiet "origin/$REF^{commit}" || git rev-parse --verify "$REF^{commit}")
            echo "Deploying $SHA (was $(git rev-parse --short HEAD))"
            git checkout --force --detach "$SHA"
            .venv/bin/pip install --quiet --disable-pip-version-check -r requirements.txt
            sudo /usr/bin/systemctl restart careerline-api careerline-worker
            for _ in $(seq 1 30); do
              if curl -fsS http://127.0.0.1:8000/readyz > /dev/null; then
                echo "Ready: $(git log -1 --format='%h %s')"
                exit 0
              fi
              sleep 2
            done
            echo "The API did not become ready. Last log lines:"
            journalctl -u careerline-api -n 60 --no-pager
            exit 1

      - name: Check from outside
        run: curl -fsS --retry 5 --retry-delay 3 "${{ vars.API_URL }}/healthz"
```

Commit and push it:

```bash
git checkout dev && git pull
git add .github/workflows/deploy.yml
git commit -m "ci: deploy dev to DigitalOcean after CI passes"
git push origin dev
```

`workflow_run` only fires from a workflow file on the default branch. `dev` is the default branch, so this works as is.

## 6. Watch it run

1. Open the repository → **Actions** tab.
2. **CI** runs first. When it is green, **Deploy** starts by itself.
3. Click the **Deploy** run → **deploy** job to see each line. A green tick means the server is on the new commit and ready.
4. The run's **staging** link opens `https://api.YOUR-DOMAIN/healthz`.

The server has the commit only. Its `.env` is never touched by a deploy: change settings on the server (`docs/deploy-digitalocean.md`, step 10).

## 7. Roll back

1. Find the last good commit: **Actions** → **Deploy** → open the last green run → the log line `Deploying <sha>`. Or run `git log --oneline` on your Mac.
2. **Actions** → **Deploy** (left list) → **Run workflow**.
3. **Use workflow from**: `dev`. **Commit SHA or branch to deploy**: paste the SHA.
4. Click **Run workflow**.

A rollback does not undo database migrations. If the bad commit added a migration, fix forward with a new commit instead.

## 8. When something fails

| Where it fails | Meaning | Fix |
|---|---|---|
| CI | Lint, types or tests failed | Nothing was deployed. Fix and push again. |
| Deploy: `ssh: handshake failed` / `unable to authenticate` | Wrong key or user | Check `DEPLOY_SSH_KEY` (whole file) and `DEPLOY_USER`; repeat step 2 |
| Deploy: fingerprint mismatch | `DEPLOY_FINGERPRINT` is wrong, or the server was rebuilt | Repeat step 3.3 and update the secret |
| Deploy: `sudo: a password is required` | The sudo rule is missing | Repeat step 3.2 |
| Deploy: `The API did not become ready` | The app crashed on start (often a migration or a setting) | The job prints the last log lines; also `journalctl -u careerline-api -n 100 --no-pager` on the server |
| Check from outside | Nginx or HTTPS problem | `systemctl status nginx`, `certbot renew --dry-run` |

## 9. Production later

1. Make a second Droplet with `docs/deploy-digitalocean.md` (`APP_ENV=production`, live Paystack key, `SENTRY_DSN`, `SESSION_COOKIE_SAMESITE=lax`).
2. Create a `production` environment (step 4) limited to `main`. Under **Deployment protection rules**, tick **Required reviewers** and add yourself, so every production deploy waits for your click.
3. Copy `deploy.yml` to `deploy-production.yml`, change `branches: [dev]` to `[main]`, `environment.name` to `production`, the concurrency group to `deploy-production` and the `ref` default to `main`.
