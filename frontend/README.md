# EarTwin frontend

Next.js 15 App Router, React 19, React Three Fiber. Reads the precomputed JSON the
Python pipeline emits into `public/data` and the Z-Anatomy derived glbs in
`public/assets/atlas`. Nothing derives a clinical value at request time.

Read `docs/ARCHITECTURE.md` first, then `docs/DATA_CONTRACT.md`. The golden rules in
the former are enforced by code here, not by convention.

## Running it

```bash
npm install
npm run dev        # http://localhost:3000
npm run build      # prerenders every case page
npm run typecheck
npm run lint
npm test           # vitest, the server seam only — see tests/
```

`tests/session-route.test.ts` drives the two route handlers with `next/headers`
mocked, and every case in it is a fail-closed assertion: no passcode configured, no
signing secret, an edited expiry, a rotated secret, an expired token, an NHANES case
requested with a valid session. It runs with no `EARTWIN_*` variables set on purpose —
setting them would hide the failures the file exists to catch. There are no component
tests; `typecheck` plus `build` is the honest gate for rendering, and a jsdom harness
around an R3F canvas would test the mock rather than the app.

`package.json` carries `overrides` for `postcss` and `sharp`. Next 15.5 pins versions
of both that carry high-severity advisories, and the only npm-blessed fix is a major
bump to Next 16. Neither is reachable here — `sharp` is only loaded by `next/image`,
which the app does not use, and postcss processes first-party CSS modules at build
time — but pinning forward keeps `npm audit --audit-level=high` a usable signal
instead of permanent noise. Drop the overrides when Next 16 lands.

## Layout

```
app/
  page.tsx                       case browser
  cases/[case_id]/page.tsx       one case: explorer + evidence + findings (SSG)
  disorders/page.tsx             catalog, with citation debt on the surface
  atlas/page.tsx                 the explorer with no case loaded
  api/identity/[case_id]/route.ts  the only route that knows identities exist
  api/session/route.ts           issues the cookie that route checks
components/
  atlas/       AtlasViewer (the app's only WebGL context), AtlasLayer, StructurePanel
  cases/       CaseWorkspace, DerivedFindings, IdentityPanel, CaseBrowser
  evidence/    Audiogram, TympanogramPanel, OtoscopyPanel — all SVG, no canvas
lib/
  types.ts     TypeScript mirror of /contract/schema
  data.ts      content loaders, memoized, filesystem not self-fetch
  atlas.ts     frame, layer and camera constants from the export manifest
  identity.ts  AES-256-GCM decrypt and session check, fails closed
```

## Things that will bite you

**`NEEDS_SOURCE` is a value, not a bug.** It appears in real catalog files and means no
citation exists yet. Render it as a visible pending marker. Never blank it, never
replace it with prose. `lib/types.ts` exports `isPending()` and
`components/Citation.tsx` handles all three forms (`PMID:`, `DOI:`, `NEEDS_SOURCE`,
`TODO(ent-review)`).

**Null means not measured.** `bone_conduction_db` and `air_bone_gap_db` are null on
every NHANES case because NHANES has no bone conduction in any cycle. `acoustic_reflex`
is null as a whole block on some ears, which is distinct from `{detected: false}` — a
tested-and-absent reflex is a finding, an untested one is not. Neither renders as zero.

**`insufficient_input` is not padding.** It is how a case says which rules were
considered and could not run. A disorder missing from the findings list may be missing
because it was never testable on this tier, not because it was ruled out, and the UI
has to say so.

**Node name equals `structure_id`.** Picking a structure in 3D is a raycast to a node
plus a material swap. Verified 1:1 against `public/assets/atlas/node-manifest.json`: 63
nodes, 63 structures, no gaps in either direction. If that ever drifts, picking breaks
silently — the contract validator's `--assets` check is what catches it.

**Scene units are millimetres and the stapes is ~3 mm.** The canvas sets a per-view
near and far plane for this reason — the cutaway view runs 0.4 to 2000, a 5000:1 ratio.
`logarithmicDepthBuffer`, which `docs/ARCHITECTURE.md` offers as the alternative, is
deliberately **not** enabled: it does not compose with the AO pass, and the per-view
planes already cover the precision it was there for. Verify any camera change on the
stapes specifically, not on the head.

**The cutaway is a clipping plane, not geometry.** Applied to `head-shell` and
`temporal-bone` only; the ear layers are never clipped, because the cutaway exists to
reveal them.

## Identity

`lib/identity.ts` plus the two API routes are the single seam. Everything fails closed:
missing key, missing blob, bad auth tag or bad cookie signature all return a status and
no data. The blob is decrypted per request and never cached.

Required environment variables — none have defaults, and the routes return 503 rather
than degrade if they are absent:

| Variable | What it is |
|---|---|
| `EARTWIN_IDENTITY_BLOB` | base64 of `iv(12) ‖ ciphertext ‖ tag(16)`, AES-256-GCM over a `{case_id: Identity}` JSON map |
| `EARTWIN_IDENTITY_KEY` | base64 of a 32-byte key |
| `EARTWIN_SESSION_SECRET` | HMAC secret for the session cookie |
| `EARTWIN_STAFF_PASSCODE` | shared staff passcode for `POST /api/session` |

The shared passcode is the POC's auth, not the production story. A deployment replaces
`app/api/session/route.ts` with the clinic's SSO and touches nothing else — which is
the entire reason the check lives in one place.

NHANES cases have no identity entry and return 404 from the identity route regardless
of session state.

To exercise the whole path locally, build the clinic tier and its blob:

```bash
python backend/derive/build_clinic_tier.py \
    --export backend/derive/fixtures/clinic-demo-export.json \
    --identities-out ~/eartwin-private/identities.json
python backend/derive/build_identity_blob.py --new-key
python backend/derive/build_identity_blob.py \
    --identities ~/eartwin-private/identities.json --key "<that key>"
```

Put the printed key, blob, a session secret and a passcode in `frontend/.env.local`,
then open `/cases/efp-001`: the identity panel is locked, `/staff` signs in, the panel
reveals, signing out locks it again. The two `efp-` cases are synthetic demonstration
records and say so in the source line under the case title.

## Deploying

The deploy root is `frontend/`, not the repository root — the Python pipeline and the
NHANES sources are inputs that produced `public/data`, and the app only reads outputs.
`.vercelignore` in this directory is what keeps tests, lint config and docs out of the
upload.

```bash
cd frontend
npx vercel          # preview deployment
npx vercel --prod   # promote to production
```

Deploy with no `EARTWIN_*` variables set the first time. That is not a shortcut: the
public tier must not depend on them, the identity panel must degrade to a "not
configured" state rather than 500, and a deployment that works without them is the
proof. Add them afterwards, in the Vercel project's environment settings, never in a
committed file. If the project is linked to the git repo instead of deployed from the
CLI, set its Root Directory to `frontend`.
