#!/usr/bin/env bash
# Builds the story engine image and deploys engine-test and engine-live:
# SETUP.md "Story engines: private network and service account", steps 3 to 5.
# Needs steps 1 and 2 first (rav run gcp_engine_network).
#
#   bash scripts/deploy_engines.sh            # build, push, deploy both, check
#   bash scripts/deploy_engines.sh --check    # only the checks (step 5)
#
# Ends with the outbound check: a Cloud Run job with the engines' image and
# network settings tries to reach the internet and must not get through.
set -euo pipefail

PROJECT="${PROJECT:-thewudlands}"
REGION="${REGION:-europe-west1}"
REPO="${REPO:-serverless-wudlands-repo}"
MAIN_SA="${MAIN_SA:-cloud-run-firestore-sa@$PROJECT.iam.gserviceaccount.com}"
ENGINE_SA="engine-sa@$PROJECT.iam.gserviceaccount.com"
NETWORK_FLAGS=(--network engine-net --subnet engine-subnet --network-tags engine --vpc-egress all-traffic)
# An instance runs one click per vCPU at a time (both engines have 1) and
# queues the rest; the time limit (3 s of the call's own CPU time, 10 s in all)
# only starts when a worker takes a call.
# At most 4 requests per instance: engine-live then spreads a burst over more
# instances instead of queueing it in one. Cloud Run sends an instance with a
# busy CPU fewer calls than that, and holds a call no instance takes for up
# to 10 s before answering 429 (measured 2026-12-18, ARCHITECTURE.md
# "Capacity"): an engine at its most instances keeps a crowd starting at once
# waiting while their CPU is busy, and turns some away. 30 s instead of
# Cloud Run's 300 s ends a stuck request.
LOAD_FLAGS=(--concurrency 4 --timeout 30)
# The most instances (decided 2026-12-18): engine-test two (unreviewed
# stories; one until then), engine-live five for about the next year (about
# 75-100 players at once reading 20 s per click, estimated; raise as players
# come).
TEST_MAX=2
LIVE_MAX=5

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENGINE_DIR="$ROOT/twinejs-integrated"
TAG="$(git -C "$ENGINE_DIR" rev-parse --short HEAD)"
# Uncommitted engine changes get a tag of their own, so they never overwrite
# the image of a clean commit.
DIRTY="$(git -C "$ENGINE_DIR" status --porcelain -- engine src/util/publish.ts src/util/wudlands-runtime.ts public/story-formats)"
[ -n "$DIRTY" ] && TAG="$TAG-dirty"
IMAGE_BASE="$REGION-docker.pkg.dev/$PROJECT/$REPO/wudlands-engine"
IMAGE="$IMAGE_BASE:$TAG"

g() { gcloud --project "$PROJECT" --quiet "$@"; }
step() { printf '\n== %s\n' "$*"; }

check_only=false
[ "${1:-}" = "--check" ] && check_only=true

step "Project $PROJECT, region $REGION, account $(g config get-value account 2>/dev/null)"

if ! $check_only; then
  if [ -n "$DIRTY" ]; then
    echo "WARNING: uncommitted engine changes in twinejs-integrated - building them as $TAG;"
    echo "         commit them and deploy again for an image tagged with the commit"
  fi

  step "Engine tests"
  (cd "$ENGINE_DIR/engine" && npm test 2>&1 | grep -E '^# (tests|pass|fail)')

  step "Build $IMAGE"
  docker build --platform=linux/amd64 -f "$ENGINE_DIR/engine/Dockerfile" -t "$IMAGE" -t "$IMAGE_BASE:latest" "$ENGINE_DIR"

  step "Push"
  g auth print-access-token | docker login -u oauth2accesstoken --password-stdin "https://$REGION-docker.pkg.dev" >/dev/null
  docker push "$IMAGE"
  docker push "$IMAGE_BASE:latest"

  # Both engines: one worker per run, kept between its clicks (decided
  # 2026-12-17, ARCHITECTURE.md "Engines"; a fresh worker per click before).
  # At most 20 kept, and over 1400 MB in all the least recently used idle ones
  # are ended (MEMORY_GUARD_MB, 2026-12-18): a kept worker holds about 70 MB,
  # about 100 MB for a story at the 512 KB limit, so 2 GiB keeps about 16 or
  # 11 of them and room for four calls at once starting fresh workers. Both
  # ask Cloud Run to send a run's next click to the same instance (session
  # affinity; the backend keeps the cookie per run; engine-test since it may
  # have two); a click that lands elsewhere gets a fresh worker.
  # --no-cpu-throttling: spare workers start and kept ones are checked between
  # calls (measured 2026-11-22: with CPU only during requests a step took
  # 1.3-1.9 s). Billed while the instance is up; it still scales to zero.
  # Instances: set for the service (--min/--max, what the console shows, which
  # a deploy otherwise leaves as it is) and for the revision (--min-instances/
  # --max-instances) alike; where both are set, Cloud Run takes the lower
  # maximum (2026-12-18: a maximum set in the console had quietly overruled
  # the 20 below).
  step "Deploy engine-test (unreviewed stories: 0 to $TEST_MAX instances)"
  g run deploy engine-test --image "$IMAGE" --region "$REGION" \
    --service-account "$ENGINE_SA" \
    --no-allow-unauthenticated --min 0 --max "$TEST_MAX" --min-instances 0 --max-instances "$TEST_MAX" \
    --cpu 1 --memory 2Gi --set-env-vars WORKER_MODE=per-run,KEPT_MAX=20,MEMORY_GUARD_MB=1400 \
    --no-cpu-throttling --session-affinity \
    "${LOAD_FLAGS[@]}" "${NETWORK_FLAGS[@]}"

  step "Deploy engine-live (live stories: 0 to $LIVE_MAX instances, min 0 until players buy runs)"
  g run deploy engine-live --image "$IMAGE" --region "$REGION" \
    --service-account "$ENGINE_SA" \
    --no-allow-unauthenticated --min 0 --max "$LIVE_MAX" --min-instances 0 --max-instances "$LIVE_MAX" \
    --cpu 1 --memory 2Gi --set-env-vars WORKER_MODE=per-run,KEPT_MAX=20,MEMORY_GUARD_MB=1400 \
    --no-cpu-throttling --session-affinity \
    "${LOAD_FLAGS[@]}" "${NETWORK_FLAGS[@]}"

  step "Only the main service ($MAIN_SA) may call the engines"
  for svc in engine-test engine-live; do
    g run services add-iam-policy-binding "$svc" --region "$REGION" \
      --member "serviceAccount:$MAIN_SA" --role roles/run.invoker >/dev/null
    echo "$svc: run.invoker for $MAIN_SA"
  done
fi

step "Check: both engines answer (with your own login, as the project's owner)"
# Time limits, so nothing waits silently: gcloud may wait for a new login,
# and a call to an engine that doesn't start would wait for Cloud Run.
if ! token="$(timeout 60 gcloud --project "$PROJECT" --quiet auth print-identity-token)"; then
  echo "FAILED: no login token from gcloud within 60 s - run gcloud auth login, then rav run gcp_engine_check"
  exit 1
fi
for svc in engine-test engine-live; do
  url="$(timeout 60 gcloud --project "$PROJECT" --quiet run services describe "$svc" --region "$REGION" --format='value(status.url)')"
  printf '%-12s %s\n' "$svc" "$url"
  if ! curl -fsS --max-time 60 -H "Authorization: Bearer $token" "$url/health"; then
    echo
    echo "FAILED: $svc doesn't answer /health - see its log (Cloud Run > $svc > Logs)"
    exit 1
  fi
  echo
  printf '%-12s without a token: HTTP %s (must be 403)\n' "$svc" "$(curl -s --max-time 60 -o /dev/null -w '%{http_code}' "$url/health")"
done

step "Check: settings of the deployed engines"
for svc in engine-test engine-live; do
  g run services describe "$svc" --region "$REGION" \
    --format="value(spec.template.spec.serviceAccountName,spec.template.metadata.annotations['run.googleapis.com/vpc-access-egress'],spec.template.metadata.annotations['run.googleapis.com/network-interfaces'])" \
    | sed "s/^/$svc: /"
  load="$(g run services describe "$svc" --region "$REGION" \
    --format='value(spec.template.spec.containerConcurrency,spec.template.spec.timeoutSeconds)')"
  printf '%s: concurrency, timeout: %s\n' "$svc" "$load"
  if [ "$load" != "$(printf '4\t30')" ]; then
    echo "FAILED: $svc should take 4 requests at once and time out after 30 s - deploy again"
    exit 1
  fi
  # Instances for the service, as the console shows and changes them.
  want_max="$TEST_MAX"
  [ "$svc" = engine-live ] && want_max="$LIVE_MAX"
  scale="$(g run services describe "$svc" --region "$REGION" \
    --format='value(metadata.annotations["run.googleapis.com/minScale"],metadata.annotations["run.googleapis.com/maxScale"])')"
  min="$(printf '%s' "$scale" | cut -f1)"
  max="$(printf '%s' "$scale" | cut -f2)"
  printf '%s: instances (service): %s to %s\n' "$svc" "${min:-0}" "${max:-none}"
  if [ "${min:-0}" != 0 ] || [ "$max" != "$want_max" ]; then
    echo "FAILED: $svc should run 0 to $want_max instances - changed in the console? Deploy again, or change the script"
    exit 1
  fi
done

step "Check: nothing gets out of the engines' network (Cloud Run job engine-egress-check)"
deployed_image="$(g run services describe engine-test --region "$REGION" --format='value(spec.template.spec.containers[0].image)')"
g run jobs deploy engine-egress-check --image "$deployed_image" --region "$REGION" \
  --service-account "$ENGINE_SA" \
  --command node --args src/egress-check.js \
  --max-retries 0 --task-timeout 120s \
  "${NETWORK_FLAGS[@]}" >/dev/null
if g run jobs execute engine-egress-check --region "$REGION" --wait >/dev/null; then
  echo "OK: the job found no way out (its log: Cloud Run > Jobs > engine-egress-check)"
else
  echo "FAILED: the job got through to the internet (a connection or a name lookup) or didn't run -"
  echo "        read its log (Cloud Run > Jobs > engine-egress-check)"
  exit 1
fi

step "Check: engine-net has no route to the internet and answers no name lookups"
routes="$(g compute routes list --format='csv[no-heading](name,network.basename(),destRange)' \
  | awk -F, '$2 == "engine-net" && $3 == "0.0.0.0/0" {print $1}')"
if [ -n "$routes" ]; then
  echo "FAILED: engine-net has a route to the internet ($routes) - run scripts/setup_engine_network.sh"
  exit 1
fi
echo "no route to the internet"
policy="$(g dns policies describe engine-no-dns \
  --format='value(networks[].networkUrl.basename(),alternativeNameServerConfig.targetNameServers[].ipv4Address)' 2>/dev/null || true)"
if [[ "$policy" != *engine-net*10.255.255.254* ]]; then
  echo "FAILED: the DNS policy engine-no-dns is missing or changed ($policy) - run scripts/setup_engine_network.sh"
  exit 1
fi
echo "DNS policy engine-no-dns: $policy"

step "Done"
