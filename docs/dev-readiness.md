# Dev Readiness Notes

What would help contributors ramp up faster and catch regressions earlier. From a project review on 2026-07-10; status checked on 2026-12-12.

## Open

### 1. Tests - partly done

- **Backend:** a pytest suite in `tests/` (about 1,560 tests). It runs against the database that `MONGODB_URI` in `.env` points to and writes test records there, so point it at a database you don't mind tests writing to.
- **Editor:** the submodule has Twine's own Jest suite (`cd twinejs-integrated && npx jest`), with our tests added: all 1,770 pass (2026-12-12; 23 skipped and 42 todo are Twine's own). `npm run lint` there runs its own ESLint 8 (`ESLINT_USE_FLAT_CONFIG=false`, or it would read the app's `eslint.config.mjs`). The Electron desktop app in it is Twine's and unused: only `build:web` is built.
- **Website:** the Next.js app (`app/`) has no tests and no test runner.

### 2. No CI

The main repo has no `.github/workflows`: nothing runs `npm run type-check`, `npm run lint`, `npm run build` or the backend tests on a push or PR. A first job for type-check and lint would start green; the backend tests need a database of their own in CI. The editor submodule still carries Twine's original workflows, and its Jest workflow runs on every push to `develop` and fails on the tests above.

### 3. No pre-commit hooks

There is no husky (or equivalent). A hook running `type-check` and `lint` would catch issues before a push, but only on one machine (`git commit --no-verify` skips it), and the backend tests don't belong in it because they write to the database. Set up CI first.

## Done

- **`.env-example`** documents Firestore, the image bucket, Subscan and SMTP, and marks `FORAGING_DURATION_MINUTES` as dev-only (it shortens every player's foraging trips). Optional variables it doesn't list, all with defaults: `ASSETHUB_RPC`, `HYDRATION_RPC`, `IPFS_GATEWAY` and the dev-only `HEALING_INTERVAL_MINUTES`. Redis is gone: sessions and nonces live in Firestore with TTL indexes.
- **Error pages:** `app/not-found.tsx` (unknown addresses, 404), `app/error.tsx` (a page that throws; it shows only the error's reference code) and `app/global-error.tsx` (the root layout itself fails), sharing `app/styles/statusPage.module.css`.

## Checked and not an issue

`backend/main.py`'s CORS middleware allows only `http://localhost:3000` and `http://localhost:3001`. That looks alarming, but the browser never calls FastAPI directly: `next.config.ts` rewrites every `/api/:path*` request to `http://localhost:8000` on the server, the `Dockerfile` runs Next.js (port 3000) and FastAPI (port 8000) in one container, and Cloud Run exposes only port 3000. So the browser talks to one origin and `allow_origins` is never consulted. It matters only if the frontend and backend are ever deployed separately, or the browser starts calling FastAPI's own address.
