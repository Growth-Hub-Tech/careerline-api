# Deploy the API to DigitalOcean and connect the Netlify website

One server (a DigitalOcean Droplet) runs the API, the background worker and PostgreSQL. Nginx sits in front and serves HTTPS. The website on Netlify calls the API at `https://api.YOUR-DOMAIN`.

Checked against the DigitalOcean control panel in December 2026.

Replace these everywhere:

| Placeholder | Example |
|---|---|
| `YOUR-DOMAIN` | `careerline.com` |
| `SERVER-IP` | the Droplet's IPv4 address (step 3.10) |
| `YOUR-SITE` | the Netlify website address, e.g. `https://careerline.netlify.app` |
| `DB-PASSWORD` | a long random password you make in step 7.2 |

You need: a Mac with Terminal, a domain you control, access to the `Growth-Hub-Tech/careerline-api` GitHub repository, your Paystack **test** secret key (`sk_test_...`).

---

## 1. Make an SSH key on your Mac

1. Open **Terminal**.
2. Run:
   ```bash
   ssh-keygen -t ed25519 -C "careerline-droplet"
   ```
3. Press **Enter** three times (default file, no passphrase, or type one if you want).
4. Copy the public key:
   ```bash
   pbcopy < ~/.ssh/id_ed25519.pub
   ```

## 2. Create the DigitalOcean account and add the key

1. Go to <https://cloud.digitalocean.com/registrations/new> and sign up. Add a payment method when asked.
2. Go to <https://cloud.digitalocean.com/account/security>.
3. Under **SSH Keys**, click **Add SSH Key**.
4. Paste the key (Cmd+V) into **Public Key**.
5. **Name**: `my-mac`. Click **Add SSH Key**.

## 3. Create the Droplet (the server)

1. Go to <https://cloud.digitalocean.com/droplets/new>.
2. **Choose Region**: **London** or **Frankfurt** (closest to Nigeria).
3. **Choose an image** → **OS** tab → **Ubuntu** → version **26.04 (LTS) x64**.
4. **Choose configuration type** (if shown): click **Bundled**.
5. **Choose a Droplet Plan**: **Basic** → **Regular** → the plan with **2 GB** memory / **1 vCPU**.
6. **Authentication**: **SSH Keys** tab → tick `my-mac`.
7. Tick **Enable automated backups** → **Weekly Backups** (optional, recommended).
8. **Monitoring**: tick **Improved Metrics and monitoring (free)**.
9. **Finalize Details** → **Hostname**: `careerline-api`.
10. Click **Create Droplet**. Wait for the progress bar to finish. Copy the **IPv4** address shown: this is `SERVER-IP`.

## 4. Create the firewall

1. Go to <https://cloud.digitalocean.com/networking/firewalls/new>.
2. **Name**: `careerline-api`.
3. **Inbound Rules**: keep **SSH** (TCP 22).
4. Click **New rule** → **HTTP**. Click **New rule** → **HTTPS**.
5. **Outbound Rules**: leave the defaults.
6. **Apply to Droplets**: type `careerline-api` and pick it.
7. Click **Create Firewall**.

## 5. Point the domain at the server

At the company where you bought the domain (Namecheap, GoDaddy, ...), open its **DNS** settings and add:

| Type | Host / Name | Value | TTL |
|---|---|---|---|
| `A` | `api` | `SERVER-IP` | Automatic (or 300) |

Check it on your Mac (may take a few minutes):
```bash
dig +short api.YOUR-DOMAIN
```
It must print `SERVER-IP`.

## 6. Log in and prepare the server

1. On your Mac:
   ```bash
   ssh root@SERVER-IP
   ```
   Type `yes` when asked about the fingerprint.
2. Update the server:
   ```bash
   apt update && apt -y upgrade
   ```
   If a purple screen asks about services or config files, press **Enter** (keep the defaults).
3. Install the tools:
   ```bash
   apt -y install git curl nginx postgresql ufw
   ```
4. Turn on the server's own firewall:
   ```bash
   ufw allow OpenSSH
   ufw allow 'Nginx Full'
   ufw --force enable
   ```
5. Create the `deploy` user that runs the app, and give it your SSH key:
   ```bash
   adduser --disabled-password --gecos "" deploy
   mkdir -p /home/deploy/.ssh
   cp /root/.ssh/authorized_keys /home/deploy/.ssh/
   chown -R deploy:deploy /home/deploy/.ssh
   chmod 700 /home/deploy/.ssh && chmod 600 /home/deploy/.ssh/authorized_keys
   mkdir -p /srv/careerline-api && chown deploy:deploy /srv/careerline-api
   ```

## 7. Create the database

1. Still as `root`, make a password and write it down (this is `DB-PASSWORD`):
   ```bash
   openssl rand -hex 24
   ```
2. Create the database user and database:
   ```bash
   sudo -u postgres psql -c "CREATE USER careerline WITH PASSWORD 'DB-PASSWORD';"
   sudo -u postgres psql -c "CREATE DATABASE careerline OWNER careerline;"
   ```
3. Check it works:
   ```bash
   psql "postgresql://careerline:DB-PASSWORD@localhost:5432/careerline" -c "select 1;"
   ```
   It must print `1`.

PostgreSQL only listens on the server itself (localhost). Nothing outside can reach it.

## 8. Get the code

1. Switch to the `deploy` user:
   ```bash
   su - deploy
   ```
2. Make a key so the server can read the private GitHub repository:
   ```bash
   ssh-keygen -t ed25519 -C "careerline-droplet-deploy-key" -f ~/.ssh/github -N ""
   cat ~/.ssh/github.pub
   ```
   Copy the line it prints.
3. On GitHub: open the repository → **Settings** → **Deploy keys** → **Add deploy key**.
   - **Title**: `DigitalOcean droplet`
   - **Key**: paste the line.
   - Leave **Allow write access** unticked.
   - Click **Add key**.
4. Back on the server (as `deploy`), tell SSH to use that key for GitHub:
   ```bash
   cat >> ~/.ssh/config <<'EOF'
   Host github.com
     IdentityFile ~/.ssh/github
     IdentitiesOnly yes
   EOF
   chmod 600 ~/.ssh/config
   ssh-keyscan github.com >> ~/.ssh/known_hosts
   ```
5. Clone the `dev` branch:
   ```bash
   git clone --branch dev git@github.com:Growth-Hub-Tech/careerline-api.git /srv/careerline-api
   ```

## 9. Install Python 3.13 and the packages

Still as `deploy`:
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.local/bin/env
cd /srv/careerline-api
uv venv --python 3.13 --seed .venv
.venv/bin/pip install -r requirements.txt
```

## 10. Write the settings file

1. Make a secret key and copy it:
   ```bash
   openssl rand -hex 32
   ```
2. Open the file:
   ```bash
   nano /srv/careerline-api/.env
   ```
3. Paste this and fill in the values (no quotes, no spaces around `=`):
   ```ini
   DATABASE_URL=postgresql://careerline:DB-PASSWORD@localhost:5432/careerline
   SECRET_KEY=PASTE-THE-SECRET-KEY
   APP_ENV=staging
   PORT=8000
   LOG_LEVEL=INFO
   LOG_JSON=true
   CORS_ORIGINS=YOUR-SITE,http://localhost:5173
   FRONTEND_URL=YOUR-SITE
   SESSION_COOKIE_SAMESITE=none
   RUN_JOBS_IN_WEB=false
   PAYSTACK_SECRET_KEY=sk_test_YOUR-KEY
   OPENAI_API_KEY=
   SENTRY_DSN=
   ```
4. Save: **Ctrl+O**, **Enter**, then exit: **Ctrl+X**.
5. Lock it down:
   ```bash
   chmod 600 /srv/careerline-api/.env
   ```

What the values mean:

| Variable | Value |
|---|---|
| `APP_ENV` | `staging` loads the question bank and demo accounts on every start. Use `production` for the real server. |
| `CORS_ORIGINS` | Every website address allowed to call the API, comma-separated, no `/` at the end. |
| `FRONTEND_URL` | The website address. Paystack sends people back here. |
| `SESSION_COOKIE_SAMESITE` | `none` while the website is on `netlify.app` and the API on your domain. `lax` once both are on `YOUR-DOMAIN` (e.g. `app.YOUR-DOMAIN` and `api.YOUR-DOMAIN`). |
| `PAYSTACK_SECRET_KEY` | Without it, buying credits answers **503 Service Unavailable**. |
| `OPENAI_API_KEY` | Optional. Empty = plain advice and explanations. |
| `SENTRY_DSN` | Optional on staging, required on production. |

6. Go back to `root`:
   ```bash
   exit
   ```

## 11. Run the API and the worker as services

As `root`:

1. Create the API service:
   ```bash
   cat > /etc/systemd/system/careerline-api.service <<'EOF'
   [Unit]
   Description=CareerLine API
   After=network.target postgresql.service

   [Service]
   User=deploy
   WorkingDirectory=/srv/careerline-api
   EnvironmentFile=/srv/careerline-api/.env
   Environment=PATH=/srv/careerline-api/.venv/bin:/usr/bin:/bin
   ExecStart=/bin/bash scripts/start.sh
   Restart=always
   RestartSec=5

   [Install]
   WantedBy=multi-user.target
   EOF
   ```
2. Create the worker service:
   ```bash
   cat > /etc/systemd/system/careerline-worker.service <<'EOF'
   [Unit]
   Description=CareerLine background worker
   After=network.target postgresql.service careerline-api.service

   [Service]
   User=deploy
   WorkingDirectory=/srv/careerline-api
   EnvironmentFile=/srv/careerline-api/.env
   ExecStart=/srv/careerline-api/.venv/bin/python -m app.worker
   Restart=always
   RestartSec=5

   [Install]
   WantedBy=multi-user.target
   EOF
   ```
3. Start both, and start them on every boot:
   ```bash
   systemctl daemon-reload
   systemctl enable --now careerline-api careerline-worker
   ```
4. Check (wait 30 seconds the first time: it migrates and loads the seed data):
   ```bash
   systemctl status careerline-api careerline-worker --no-pager
   curl http://127.0.0.1:8000/readyz
   ```
   Both must say `active (running)`; `curl` must print `"status":"ready"`.
5. If not, read the log:
   ```bash
   journalctl -u careerline-api -n 100 --no-pager
   ```

## 12. Put Nginx in front

1. Create the site (replace `YOUR-DOMAIN`):
   ```bash
   cat > /etc/nginx/sites-available/careerline-api <<'EOF'
   server {
       listen 80;
       server_name api.YOUR-DOMAIN;

       client_max_body_size 10m;

       location / {
           proxy_pass http://127.0.0.1:8000;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
           proxy_read_timeout 60s;
       }
   }
   EOF
   ```
2. Turn it on:
   ```bash
   ln -s /etc/nginx/sites-available/careerline-api /etc/nginx/sites-enabled/
   rm -f /etc/nginx/sites-enabled/default
   nginx -t && systemctl reload nginx
   ```
   `nginx -t` must say `syntax is ok` and `test is successful`.

## 13. Turn on HTTPS

1. Install Certbot:
   ```bash
   snap install --classic certbot
   ln -sf /snap/bin/certbot /usr/bin/certbot
   ```
2. Get the certificate (replace `YOUR-DOMAIN`, use your email):
   ```bash
   certbot --nginx -d api.YOUR-DOMAIN --redirect --agree-tos -m you@example.com --no-eff-email
   ```
3. Check renewal works:
   ```bash
   certbot renew --dry-run
   ```
4. Check from your Mac:
   ```bash
   curl https://api.YOUR-DOMAIN/healthz
   ```
   It must print `"status":"healthy"`.

## 14. Paystack webhook

1. Go to <https://dashboard.paystack.com> → **Settings** → **API Keys & Webhooks**.
2. Make sure you are in **Test Mode**.
3. **Test Webhook URL**: `https://api.YOUR-DOMAIN/api/v1/payments/webhooks/paystack`
4. **Test Callback URL**: `YOUR-SITE/payments/callback`
5. Click **Save changes**.

## 15. Point the Netlify website at the API

1. Go to <https://app.netlify.com> → click the CareerLine project.
2. Left menu: **Project configuration** → **Environment variables**.
3. Click **Add a variable** → **Add a single variable**.
4. **Key**: `VITE_API_URL`
5. Choose **Different value for each deploy context** and set:
   - **Branch deploys** (the `dev` test site): `https://api.YOUR-DOMAIN/api/v1`
   - **Production**: `https://api.YOUR-DOMAIN/api/v1` (or the production API when you have one)
6. Click **Create variable**.
7. Rebuild the test site (the variable is read at build time). On your Mac, in the `careerline` website repo:
   ```bash
   git checkout dev && git pull
   git commit --allow-empty -m "chore: redeploy with the DigitalOcean API"
   git push origin dev
   ```
8. Netlify → **Deploys**: wait for the new `dev` deploy to show **Published**.

The Netlify variable wins over the `VITE_API_URL` in the website's `.env.staging` file. Update that file too when you can, so both say the same.

## 16. Check everything

Open the website (`YOUR-SITE`) and:

1. Sign in with `demo.learner@example.com` / `demo-password-not-secret` (demo accounts exist only with `APP_ENV=staging`).
2. Take a test, finish it, open the result, click **Download your report**: a PDF downloads.
3. Go to billing, buy a credit pack: you are sent to Paystack's test checkout (no 503).

If something fails:

| What you see | Fix |
|---|---|
| Browser console says **CORS** | `CORS_ORIGINS` in `.env` must contain the exact website address, then `systemctl restart careerline-api` |
| You sign in but are signed out on the next page | `SESSION_COOKIE_SAMESITE=none`, and the API must be on `https://` |
| **502 Bad Gateway** | The API is down: `journalctl -u careerline-api -n 100 --no-pager` |
| Billing **503** | `PAYSTACK_SECRET_KEY` is missing or wrong. The log line `payments_not_configured` or `paystack_refused` says which |

After any change to `.env`:
```bash
systemctl restart careerline-api careerline-worker
```

## 17. Daily database backup

As `root`:

1. Create the backup folder:
   ```bash
   mkdir -p /var/backups/careerline && chown postgres:postgres /var/backups/careerline
   ```
2. Add the daily job (02:30 server time, keeps 7 days):
   ```bash
   cat > /etc/cron.d/careerline-backup <<'EOF'
   30 2 * * * postgres pg_dump -Fc careerline > /var/backups/careerline/careerline-$(date +\%F).dump && find /var/backups/careerline -name '*.dump' -mtime +7 -delete
   EOF
   ```
3. Test it now:
   ```bash
   sudo -u postgres pg_dump -Fc careerline > /var/backups/careerline/test.dump && ls -lh /var/backups/careerline
   ```

Restore a backup (stops the app first):
```bash
systemctl stop careerline-api careerline-worker
sudo -u postgres pg_restore --clean --if-exists -d careerline /var/backups/careerline/careerline-YYYY-MM-DD.dump
systemctl start careerline-api careerline-worker
```

These backups live on the same server. The Droplet backups from step 3.7 copy the whole server off it.

## 18. Update the server by hand

Until the pipeline in `docs/continuous-deployment.md` is set up:

```bash
ssh deploy@SERVER-IP
cd /srv/careerline-api
git fetch origin
git checkout --force --detach origin/dev
.venv/bin/pip install -r requirements.txt
sudo systemctl restart careerline-api careerline-worker
```

`sudo` here needs the rule from `docs/continuous-deployment.md`, step 3. Without it, run the last line as `root`.

The API runs the database migrations itself every time it starts (`scripts/start.sh`).
