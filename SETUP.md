# TheWudlands — Setup

## Table of contents

**Getting started**
- [1. Run the App (two terminals)](#1-after-setup-below-run-the-app-on-linux-two-terminals)
- [2. Create virtual env](#2-create-virtual-env)
- [Create .env file for email credentials](#create-env-file-for-email-credentials)

**Database & Google Cloud**
- [On new firestore DB do](#on-new-firestore-db-do)
- [Login keys (key accounts)](#login-keys-key-accounts)
- [GCP help: service account & IAM API](#gcp-help-how-to-create-a-service-account-and-enable-the-iam-api)
- [Twine story images (Firebase Storage / GCS)](#twine-story-images-firebase-storage--gcs)
  - [Reviewer / admin roles](#reviewer--admin-roles)

**Docker & deployment**
- [3. Docker & group](#3-docker--group)
- [4. Run with Docker](#4-run-with-docker)
- [Create new app version](#create-new-app-version)

**Story engines**
- [Story engines: private network and service account](#story-engines-private-network-and-service-account)

## 1. After setup below, run the App on linux three terminals

Run all commands from the **project root** (`TheWudlands/`).

### Terminal 1 — Backend (FastAPI)

```bash
cd /path/to/TheWudlands
source .venv/bin/activate
uvicorn backend.main:app --reload
# http://localhost:8000
```

Once it's running, open the Swagger UI at
[http://localhost:8000/docs](http://localhost:8000/docs).

### Terminal 2 — Frontend (Next.js)

```bash
cd /path/to/TheWudlands
npm install   # first time only
# not always needed, TODO check when
# npm run build 
npm run dev
```

### Terminal 3 — Story engine (only for test runs)

```bash
cd /path/to/TheWudlands/twinejs-integrated/engine
npm start   # builds the engine, then listens on http://127.0.0.1:8080
```

The backend finds it through `ENGINE_TEST_URL` in `.env` (`.env-example`). On Cloud Run, `rav run gcp_deploy` sets the engines' own addresses.

| URL | Description |
|-----|-------------|
| [http://localhost:3000](http://localhost:3000) | Game frontend (Next.js) |
| [http://localhost:8000/docs](http://localhost:8000/docs) | Swagger UI (interactive API docs) |
| [http://localhost:8000/redoc](http://localhost:8000/redoc) | ReDoc (alternative API docs) |

## 2. Create virtual env

### Prerequisites (Linux only)
If you are on Linux and need to compile/install Python versions via `pyenv`, you must first install the required build dependencies:
```bash
sudo apt update && sudo apt install -y build-essential libssl-dev zlib1g-dev libbz2-dev libreadline-dev libsqlite3-dev wget curl llvm libncursesw5-dev xz-utils tk-dev libxml2-dev libxmlsec1-dev libffi-dev liblzma-dev

```

### Pyenv Environment Override (If using system-wide pyenv)
If your system-wide `PYENV_ROOT` is locked to a read-only directory (like `/usr/share/pyenv`), override it in your user profile to use a local `~/.pyenv` directory:

1. Add the following lines to your `~/.bashrc` (Linux) or `~/.bash_profile` (Git-Bash):
   ```bash
   curl https://pyenv.run | bash

   export PYENV_ROOT="$HOME/.pyenv"
   [[ -d $PYENV_ROOT/bin ]] && export PATH="$PYENV_ROOT/bin:$PATH"
   eval "$(pyenv init -)"
   ```
2. Reload your shell config:
   ```bash
   source ~/.bashrc
   ```

### Installation
Install Python 3.11.4 (if not already installed locally):

Check installed versions:
```bash
pyenv versions
```

```bash
pyenv install 3.11.4
```

### Setup Virtual Environment
1. Set the local Python version for this project:
   ```bash
   pyenv local 3.11.4
   ```
2. Create the virtual environment:
   ```bash
   pyenv exec python -m venv .venv
   ```
3. Activate the environment:
   **Linux / macOS**:
     ```bash
     source .venv/bin/activate
     ```
   **Windows (Git-Bash)**:
     ```bash
     source .venv/Scripts/activate
     ```
4. Upgrade pip and install requirements:
   ```bash
   python -m pip install --upgrade pip
   sudo apt install -y nodejs npm
   pip install -r requirements.txt
   npm install
   rav run build
   
   ```

## Create .env file for email credentials
see .env-example


## On new firestore DB do
The one-time index provisioning step, run manually, decoupled from every container boot
scripts/setup_db_indexes.py 

## Login keys (key accounts)
Players without a wallet log in with a login key (backend/key_accounts.py, docs/DEVELOPERS.md "Free login (key accounts)").
Once per environment:

1. Salt for the daily limit on new key accounts - create it once and keep it (changing it only restarts that day's counts):
   ```bash
   python3 -c "import secrets; print(secrets.token_hex(32))"
   ```
   Put it as `NETWORK_HASH_SALT=...` into your local `.env` and on the Cloud Run service (env var or the `py_env_file` secret). Never commit it.
2. After deploying the version with key accounts, run `scripts/setup_db_indexes.py` once (index on `key_accounts.lastVisitAt`, TTL on `key_account_quota`).
3. Check on the live site: make one key (Play page, no wallet) and look in the Cloud Run logs for
   `[key-accounts] new key account, network seen`. "not seen" means the daily limit isn't counting.
   If every visitor shows up with the same address (a load balancer in front), set `KEY_QUOTA_SKIP_HOPS=1`.

Every week, delete key accounts nobody opened for 30 days (needs `SUBSCAN_API_KEY`: an account whose holdings can't be read is never deleted):
```bash
source .venv/bin/activate
python scripts/cleanup_key_accounts.py           # dry run: lists what would go
python scripts/cleanup_key_accounts.py --apply   # deletes it
```

## GCP help, how to create a service account and enable the IAM API

To access the firestore db directly from the cloud run instances OIDC can be used
for gcp cloud internal access. Check .env-example for credentials required.

If Cloud Run deployment fails because the Identity and Access Management (IAM)
API is disabled in your project, service accounts can't be created or
validated. Additionally, to deploy a Cloud Run service using a custom service
account, your active user account must have permission to act as that service
account.

Here is how to resolve this step-by-step:



**Step 1: Enable the IAM API**
```bash
# Install via apt (recommended for Ubuntu)
sudo apt install -y apt-transport-https ca-certificates gnupg curl

# Add Google Cloud repo
curl https://packages.cloud.google.com/apt/doc/apt-key.gpg | sudo gpg --dearmor -o /usr/share/keyrings/cloud.google.gpg
echo "deb [signed-by=/usr/share/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main" | sudo tee /etc/apt/sources.list.d/google-cloud-sdk.list

# Install
sudo apt update && sudo apt install -y google-cloud-cli

# Verify
gcloud --version

gcloud auth login

gcloud services enable iam.googleapis.com \
    --project=thewudlands
```

**Step 2: Create the custom service account**
```bash
gcloud iam service-accounts create cloud-run-firestore-sa \
    --project=thewudlands
```

**Step 3: Grant Firestore access to the service account**
```bash
gcloud projects add-iam-policy-binding thewudlands \
    --member="serviceAccount:cloud-run-firestore-sa@thewudlands.iam.gserviceaccount.com" \
    --role="roles/datastore.user"
```

**Step 4: Grant yourself permission to use the service account**

To fix a `PERMISSION_DENIED: Permission 'iam.serviceaccounts.actAs' denied`
error, grant your user account the Service Account User role on the service
account:
```bash
gcloud iam service-accounts add-iam-policy-binding \
    cloud-run-firestore-sa@thewudlands.iam.gserviceaccount.com \
    --member="user:<email>" \
    --role="roles/iam.serviceAccountUser" \
    --project=thewudlands
```

**Step 5: Update your Cloud Run service**

Now you can update your Cloud Run service to run under the new identity:
```bash
gcloud run services update serverless-wudlands \
    --service-account=cloud-run-firestore-sa@thewudlands.iam.gserviceaccount.com \
    --region=europe-west1 \
    --project=thewudlands
```

## Twine story images (Firebase Storage / GCS)

Twine games can show images at the top of a passage. Images live in a Firebase
Storage bucket (a GCS bucket under the hood) and are referenced in passage text
by bare filename, e.g. `[img[desert_dune.webp]]`. At play time the filename is
rewritten to the full public bucket URL, so stored text stays clean. Uploads are
converted to WebP and downscaled client-side (full <=600px, thumbnail 100px).

Images move through three lifecycle stages, each a path segment:

```
twine-images/{wallet}/create/{storyId}/{file}   author's working copy (editor)
twine-images/{wallet}/review/{storyId}/{file}   frozen copy made on submit
twine-images/served/{storyId}/{file}            production copy (no wallet, public)
```

- **create** - the only stage the editor's "Images" button touches.
- **review** - on submit, `create` is copied here and the wallet is stamped into
  the story's `storyData`; the author no longer edits these.
- **served** - on deploy (future step), `review` is copied here under a
  wallet-less, story-id-only path for public play.

- **Reads** (display, reviewers, players) come straight from the bucket URL - no
  auth, no app bandwidth. **Writes** (upload/delete) go through FastAPI,
  authorized owner-or-admin, and always land under the story owner's wallet.

**Auth:** the backend uses Application Default Credentials - `gcloud auth
application-default login` locally (see the deploy section above), or the
attached service account on Cloud Run. No service-account key file is needed.

**Step 1: Create the bucket.** Firebase console -> Build -> Storage -> Get
started. This provisions a GCS bucket, by default `thewudlands.firebasestorage.app`.

**Step 2: Public read by URL, without listing** (required - until this, uploads
succeed but images won't display). A plain `objectViewer` grant to `allUsers`
would also allow anyone to *enumerate* the bucket, so instead create a custom
role with only `storage.objects.get` and grant that:
```bash
gcloud iam roles create twineImagePublicGet --project=thewudlands \
    --title="Twine Image Public Get" \
    --permissions=storage.objects.get \
    --stage=GA

gcloud storage buckets add-iam-policy-binding gs://thewudlands.firebasestorage.app \
    --member=allUsers \
    --role=projects/thewudlands/roles/twineImagePublicGet
```
Anyone with the exact URL (unguessable story UUID) can load an image, but nobody
can list the bucket. (If granting a custom role to `allUsers` is rejected in your
project, fall back to `roles/storage.objectViewer` and accept that listing is
possible, or switch serving to Firebase download tokens.)

**Step 3: Grant the Cloud Run service account write access** (for production
uploads/deletes):
```bash
gcloud storage buckets add-iam-policy-binding gs://thewudlands.firebasestorage.app \
    --member="serviceAccount:cloud-run-firestore-sa@thewudlands.iam.gserviceaccount.com" \
    --role="roles/storage.objectAdmin"
```

**Step 4: Configure the backend.** In `.env` (see `.env-example`):
```
GCS_BUCKET_NAME=thewudlands.firebasestorage.app
```
Python deps `google-cloud-storage` and `python-multipart` are in
`requirements.txt`; install with the usual `pip install -r requirements.txt`.

### Reviewer / admin roles

Privileged actions are controlled by a Firestore `roles` collection, one doc per
wallet address: `{"address": "<wallet>", "roles": ["reviewer", "admin"]}`.

- `reviewer` - opens a submission in the editor once its 7 days of grace are
  over, saves fixes to it (Save review), approves or rejects it.
- `admin` - everything a reviewer may, plus: deleting a waiting submission at
  any time, managing any story's editor images and starting adventures (until
  the control layer exists). Admin implies reviewer.

Owners can always manage their own story's images regardless of roles. Grant a
role from the project venv:
```bash
source .venv/bin/activate && python -c "
import asyncio
from backend.db import get_database
async def go():
    await get_database().roles.update_one(
        {'address': 'YOUR_WALLET'},
        {'\$addToSet': {'roles': {'\$each': ['admin', 'reviewer']}}},
        upsert=True,
    )
asyncio.run(go())"
```

## 3. Docker & group

```bash
pip install rav

# Install Docker from Ubuntu's apt packages (Ubuntu 25.10 "questing").
# Do NOT use the Docker snap: its AppArmor profile blocks dockerd's DNS
# lookups ("lookup registry-1.docker.io on 127.0.0.53:53 ... write:
# permission denied"), so every pull, build and `docker login` fails.
# If the snap is installed, remove it first:
sudo snap remove docker

# apt must see the main Ubuntu archive (questing, -updates, -backports with
# main/universe/restricted/multiverse) - docker.io lives in "universe".
# If `apt-cache policy docker.io` shows "Candidate: (none)", the sources
# file was trimmed; restore the installer's original and update:
sudo cp /etc/apt/sources.list.d/ubuntu.sources /etc/apt/sources.list.d/ubuntu.sources.broken-2026-06-27
sudo cp /etc/apt/sources.list.d/ubuntu.sources.curtin.orig /etc/apt/sources.list.d/ubuntu.sources
sudo apt update
apt-cache policy docker.io docker-compose-v2   # both need a Candidate version

# Install Docker + Compose v2 (Compose is `docker compose`, with a space -
# the old `docker-compose` package no longer exists on 25.10)
sudo apt install docker.io docker-compose-v2
sudo systemctl enable --now docker
sudo usermod -aG docker $USER   # run Docker without sudo
newgrp docker                   # or log out/in
docker run hello-world          # must pull and run without errors

# Log Docker in to the GCP Artifact Registry (needed for rav run gcp_*)
gcloud auth configure-docker europe-west1-docker.pkg.dev
gcloud auth print-access-token | docker login -u oauth2accesstoken --password-stdin https://europe-west1-docker.pkg.dev


### a Clean Node.js/npm
rm -rf node_modules package-lock.json
npm cache clean --force

### b Reinstall all dependencies
npm install

### c Clean Next.js build cache
rm -rf .next

### d Verify everything
npm run type-check
npm run build

#If you want a FULL reset (including global packages):

### Clear npm cache globally
npm cache clean --force

### Update npm itself
npm install -g npm@latest

### Then do the above steps
If still having issues, check your Node.js version:
node --version
npm --version
# Your other laptop probably has the same or compatible versions. Make sure you have:

Node.js 18+ (ideally 20.x)
npm 9+
If you want to match your other laptop exactly:
```

```bash
# On working laptop:
node --version
npm --version

# rav docker... may produce error, setup up docker group for linux
sudo docker ps
# when it works without sudo
docker ps

# In case no rights, create group
# Creates the docker group (safe to run even if it exists)
sudo groupadd docker	
# Adds current user to docker group (-a = add, -G = supplementary groups)
sudo usermod -aG docker $USER	
# Activates the group immediately without logging out
newgrp docker	
# Tests that you can run Docker without sudo
docker run hello-world	
# maybe complete reboot of system is needed
# should return all groups and also docker
id
# check if docker group exists at all
grep docker /etc/group
# Method 2: Use getent (preferred)
getent group docker
# Method 3: Check group ID
id -g docker
# Method 4: List all groups, should show docker as your group
groups

# if error in: rvv run docker_build
# Quick fix: Run npm install locally first to populate node_modules, then rebuild:
npm install
npm run build

# If that works locally, the Docker issue might be cache-related. Try:
docker compose down
docker system prune -a  # Remove unused images/containers
rav run docker_build    # Rebuild from scratch

# on polkadot dependency error
npm list @substrate/connect
```
```bash
# webpack error
# The Docker build is failing because the package-lock.json is out of sync with package.json. Docker is running npm ci (clean install from lockfile), but the lockfile is missing dependencies like @next/swc.
# Since you just modified package.json (removed @substrate/connect), the lockfile needs to be regenerated.
(rm -rf node_modules package-lock.json)
# Fix it locally first:
npm install
# This will:
# Update package-lock.json to match your current package.json
# Ensure all dependencies (including @next/swc) are properly listed
# Then verify the build works locally:
npm run build
# If that succeeds, commit the updated lockfile:
git add package-lock.json
git commit -m "update package-lock.json"

# docker_build should run through
rav run docker_build

View logs from a running container

# View all logs (stdout/stderr)
docker logs <container_id_or_name>

# Follow logs in real-time (like tail -f)
docker logs -f <container_id_or_name>

# Show last 100 lines
docker logs --tail 100 <container_id_or_name>
Shell into the container to explore

# Open a bash shell in the running container
docker exec -it <container_id_or_name> /bin/bash

# Once inside, you can explore the filesystem
ls -la
cd /app
# Then check for log files, check the working directory, etc.
Copy files out of the container

docker cp <container_id>:/path/to/logfile ./local_path
Find your container

# List running containers
docker ps

# List all containers (including stopped ones)
docker ps -a
```

## 4. Run with Docker

### Prerequisites
- Docker and Compose v2 installed from apt (`docker.io`, `docker-compose-v2`) - see section 3, not the snap

### Build and Run

1. Make sure you have a `.env` file in the project root with your environment variables:
   ```bash
   cp .env-example .env
   # Edit .env with your actual configuration
   ```

2. Build and start the application:
   ```bash
   docker compose up -d
   ```

3. View logs:
   ```bash
   docker compose logs -f
   ```

4. Stop the application:
   ```bash
   docker compose down
   ```

Both services (frontend and backend) will be running:
- Frontend: [http://localhost:3000](http://localhost:3000)
- Backend API: [http://localhost:8000/docs](http://localhost:8000/docs)

### Rebuild after code changes
```bash
docker compose up -d --build
```

### Access container shell (if needed)
```bash
docker compose exec wudlands sh
```

## Create new app version:

Remove local tags
```bash
Enter new tag in app/main/VersionBadge.tsx
Enter new tag in rav.yaml gcp_tag second line
Commit and push
Create tag
git tag -a <tagname> -m "message"
git push --tags

#
# gcloud auth login
# after changing login email:
gcloud auth list
gcloud config list
gcloud config set account <email>
gcloud auth application-default login
gcloud auth application-default set-quota-project thewudlands
gcloud config set project thewudlands
gcloud auth print-access-token | docker login -u oauth2accesstoken --password-stdin https://europe-west1-docker.pkg.dev

# Full build and deploy
# make sure twine is build after update
npm run build
# wudlands website app
rav run gcp_full
# engines-test & engine-live
rav run gcp_engine_deploy

# run weekly to clean up, service needed:
python scripts/cleanup_key_accounts.py --apply
# now and then; both only list what would go, --apply deletes it:
python scripts/cleanup_test_runs.py     # old test runs and their story copies
python scripts/cleanup_story_images.py  # images no story uses, after 30 days


# or step by step 
# build stuff 
npm run build
# docker
rav run gcp_push
rav run gcp_deploy
Check browser

--- tags ---
Delete remote tag
git push origin :<tagname>

Delete all local tags and pull remote
git tag -l | xargs git tag -d
git fetch --tags
```


## Story engines: private network and service account

The story engines (`engine-test` and `engine-live`, see `ARCHITECTURE.md` "Engines") run story code with the real SugarCube. The story check keeps code out, but if anything ever slipped past it, the engine must have nothing to steal and no way to send anything out. Node's permission model can't block the network, so the network itself has none: the engines' outgoing traffic goes into a private network without an exit. Set this up once, before `engine-test` plays the first unreviewed story.

**What a VPC is.** A VPC (Virtual Private Cloud) is a private network inside Google Cloud, made of address ranges (subnets), firewall rules and routes that decide where traffic may go. A Cloud Run service is normally in none: its outgoing traffic goes straight to the internet. With *Direct VPC egress* and `--vpc-egress all-traffic`, every outgoing connection of the engine goes into the subnet below instead, and from there nowhere:

- **No Cloud NAT and no public addresses.** Never add a Cloud Router or Cloud NAT to `engine-net`.
- **No route to the internet:** Google gives every new network a default route `0.0.0.0/0` to the internet gateway. It is deleted for `engine-net` (only for this network; `serverless-wudlands` uses none), so even a NAT added by mistake would lead nowhere.
- **A firewall rule that denies all outgoing traffic:** a further lock, in case someone adds a route and a NAT later.
- **No name lookups:** a lookup of `<data>.attacker.example` carries data to the attacker's name server even when no connection is possible. The DNS policy `engine-no-dns` sends every lookup from `engine-net` to `10.255.255.254`, an address that exists nowhere, so every lookup fails (SERVFAIL) and none reaches a name server outside. The policy is logged: the engines never look up a name, so any lookup in the log (Cloud Logging, `dns_query`) is a story trying to get out. Checked on 2026-11-23 that Cloud Run follows the network's DNS policy.
- **No Private Google Access:** the engines can't reach Google's APIs either; they need none.
- **Calls into the engines still work:** the main service reaches them through their Cloud Run URL as before (`--vpc-egress` only concerns outgoing traffic), with a Google ID token.
- **The metadata server stays reachable** (Cloud Run needs it) and hands out tokens for the engines' service account. That's why `engine-sa` has no roles at all: its token opens nothing.

None of these resources cost anything on their own.

**Steps 1 and 2 in one run:** `rav run gcp_engine_network` (or `bash scripts/setup_engine_network.sh`). The script creates what's missing, leaves what exists, switches the subnet's Private Google Access off and deletes any route to the internet every time, and stops with a warning if `engine-sa` has any project role, the network has a router (which could carry a NAT out) or a route to the internet, or the DNS policy isn't in place. Safe to run again; `PROJECT` and `REGION` can be set in the environment. The commands it runs are listed below.

**Step 1: Network, subnet and firewall rule** (once):
```bash
PROJECT=thewudlands
REGION=europe-west1
gcloud config set project $PROJECT

# Networks and firewall rules belong to the Compute Engine API
gcloud services enable compute.googleapis.com

# A network of its own, without the default subnets
gcloud compute networks create engine-net --subnet-mode=custom

# One subnet in the engines' region, without Private Google Access
# (/24 = 256 addresses; Cloud Run uses about two per instance, engine-live may grow to 20)
gcloud compute networks subnets create engine-subnet \
  --network=engine-net --region=$REGION --range=10.10.0.0/24 \
  --no-enable-private-ip-google-access

# Deny every outgoing connection from the engines
gcloud compute firewall-rules create engine-deny-all-egress \
  --network=engine-net --direction=EGRESS --action=DENY --rules=all \
  --destination-ranges=0.0.0.0/0 --priority=100 --target-tags=engine

# No route to the internet: delete engine-net's default route (the name differs per network)
gcloud compute routes list --filter="network:engine-net AND destRange=0.0.0.0/0" --format="value(name)"
gcloud compute routes delete <that route's name>

# No name lookups: every lookup goes to an address that exists nowhere; logged
gcloud services enable dns.googleapis.com
gcloud dns policies create engine-no-dns --description="Story engines: no name lookups" \
  --networks=engine-net --alternative-name-servers=10.255.255.254 --enable-logging
```

**Step 2: The engines' service account, without roles** (once):
```bash
gcloud iam service-accounts create engine-sa --display-name="Story engine (no permissions)"
```

**Steps 3 to 5 in one run:** `rav run gcp_engine_deploy` (or `bash scripts/deploy_engines.sh`): runs the engine tests, builds the image tagged with the submodule's commit (`<commit>-dirty` while engine files are uncommitted, so a clean commit's image is never overwritten), pushes it, deploys both engines with the network flags, gives the main service the invoker role, and checks. `rav run gcp_engine_check` only checks: both engines answer with your login and refuse without one (403), their service account and network settings, the outbound check below, and that `engine-net` has no route to the internet and its DNS policy. `rav run gcp_engine_measure` measures `engine-test` with your login as players use it: 4, 8, 16 and 20 players reading about 8 seconds between clicks (`--pause 8`), the time per click as the caller and the engine's log see it, and how many calls a kept worker played. `rav run gcp_engine_measure_flat` (`node scripts/measure_engine.mjs`) is the capacity test: rising levels of players clicking a small looping story flat out, and the players one instance carries; options: `--levels 1,4 --clicks 20`, `--service engine-live`, `--no-logs`, `--url http://localhost:8080 --no-auth` for a local engine. It changes nothing and costs cents. The commands it runs:

**Step 3: Build the image and deploy the engines with the network** (on every engine deploy):
```bash
# Build from the twinejs-integrated folder (the engine needs the editor's publish code and SugarCube)
cd twinejs-integrated
IMAGE=europe-west1-docker.pkg.dev/$PROJECT/serverless-wudlands-repo/wudlands-engine:latest
docker build --platform=linux/amd64 -f engine/Dockerfile -t $IMAGE .
docker push $IMAGE
cd ..

# Both engines keep one worker per run, kept between its clicks (decided
# 2026-12-17, ARCHITECTURE.md "Engines"): at most 20 kept, about 60 MB each, hence 2 GiB.
# Both: session affinity, so a run's next click reaches the same instance.
# Instances for the service (--min/--max, as the console shows them) and the
# revision (--min-instances/--max-instances) alike: Cloud Run takes the lower maximum.
# Unreviewed stories: at most two instances (one until 2026-12-18)
gcloud run deploy engine-test --image $IMAGE --region $REGION \
  --service-account engine-sa@$PROJECT.iam.gserviceaccount.com \
  --no-allow-unauthenticated --min 0 --max 2 --min-instances 0 --max-instances 2 \
  --cpu 1 --memory 2Gi --set-env-vars WORKER_MODE=per-run,KEPT_MAX=20,MEMORY_GUARD_MB=1400 \
  --no-cpu-throttling --session-affinity --concurrency 4 --timeout 30 \
  --network engine-net --subnet engine-subnet --network-tags engine \
  --vpc-egress all-traffic
# --no-cpu-throttling: spare workers start and kept ones are checked between calls; without it a
# step took 1.3-1.9 s (measured 2026-11-22), near the time limit of then (2 s). Billed while
# the instance is up; it still scales to zero.
# --concurrency 4 --timeout 30 (both engines): an instance runs one click per vCPU
# and queues the rest, so at most 4 requests per instance; engine-live then starts
# more instances. Cloud Run holds a call no instance takes for up to 10 s, then
# answers 429: an engine at its most instances keeps players waiting while their
# CPU is busy, as when many start at once (measured 2026-12-18, ARCHITECTURE.md "Capacity").

# Live stories: 0 to 5 instances (decided 2026-12-18; raise as players come)
# (--min 0 until players buy runs, then 1, see ARCHITECTURE.md "Settings")
gcloud run deploy engine-live --image $IMAGE --region $REGION \
  --service-account engine-sa@$PROJECT.iam.gserviceaccount.com \
  --no-allow-unauthenticated --min 0 --max 5 --min-instances 0 --max-instances 5 \
  --cpu 1 --memory 2Gi --set-env-vars WORKER_MODE=per-run,KEPT_MAX=20,MEMORY_GUARD_MB=1400 \
  --no-cpu-throttling --session-affinity --concurrency 4 --timeout 30 \
  --network engine-net --subnet engine-subnet --network-tags engine \
  --vpc-egress all-traffic
```

**Step 4: Only the main service may call the engines** (once per engine):
```bash
for svc in engine-test engine-live; do
  gcloud run services add-iam-policy-binding $svc --region $REGION \
    --member serviceAccount:cloud-run-firestore-sa@$PROJECT.iam.gserviceaccount.com \
    --role roles/run.invoker
done
```

**Step 5: Check that nothing gets out** (after every deploy, and whenever the network changes). The Cloud Run job `engine-egress-check` runs the engine image's `src/egress-check.js` with exactly the engines' service account and network settings: it tries to reach the internet (www.google.com, example.com, 1.1.1.1, 8.8.8.8, an HTTPS request) and to look up names (example.com and a name never used before), and succeeds only when nothing answers. Any answer to a lookup counts as getting out, "no such name" too, because the question reached a name server outside. It tests the network itself, the barrier Node can't provide, without any back door in the engine:
```bash
gcloud run jobs deploy engine-egress-check --image $IMAGE --region $REGION \
  --service-account engine-sa@$PROJECT.iam.gserviceaccount.com \
  --command node --args src/egress-check.js --max-retries 0 --task-timeout 120s \
  --network engine-net --subnet engine-subnet --network-tags engine --vpc-egress all-traffic
gcloud run jobs execute engine-egress-check --region $REGION --wait   # must succeed
```
To look at the setup:
```bash
gcloud run services describe engine-test --region $REGION --format="yaml(spec.template.metadata.annotations)"
gcloud compute firewall-rules list --filter="network:engine-net"
gcloud compute routers list --filter="network:engine-net"   # must stay empty: no router, no NAT
gcloud compute routes list --filter="network:engine-net"    # only the subnet's own route, no 0.0.0.0/0
gcloud dns policies describe engine-no-dns                  # engine-net, 10.255.255.254, logging on
```
