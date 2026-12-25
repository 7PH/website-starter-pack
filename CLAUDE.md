<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->

# Website Starter Pack

Full-stack web app template: Nuxt 3 frontend + FastAPI backend + PostgreSQL + Traefik reverse proxy.

To check if you are in the starterpack or a sub-app, run `git remote get-url origin`.

## Validation (Before Claiming Done)

```bash
npm run lint:frontend && npm run lint:backend && npm run typecheck:frontend
npm run test:unit:backend && npm run test:unit:frontend
bash scripts/_core/validate-core-files.sh  # If modifying core files
npm run build                               # If modifying dependencies/Dockerfile
```

## Quick Commands

```bash
npm run dev      # Start development (hot reload, app on :PUBLIC_PORT, Traefik dashboard on :TRAEFIK_DASHBOARD_PORT)
npm run start    # Start production (Nginx, TLS-ready)
npm run stop     # Stop all containers
npm run restart  # Stop + dev
npm run build    # Rebuild containers
npm run logs     # View logs
```

### E2E Testing

```bash
npm run test:e2e:start   # Spin up isolated test env on port 13001
npm run test:e2e         # Run Playwright tests
npm run test:e2e:stop    # Tear down test env
```

### Checking If Running

```bash
docker compose ps                                # List running containers
curl http://localhost/api/v1/healthcheck          # Backend health (dev)
curl http://localhost:13001/api/v1/healthcheck    # Backend health (e2e)
```

Traefik dashboard: `http://localhost:${TRAEFIK_DASHBOARD_PORT:-8080}` (dev only, bound to localhost). Override `TRAEFIK_DASHBOARD_PORT`, `BACKEND_DEBUG_PORT`, `PUBLIC_PORT`, and `COMPOSE_PROJECT_NAME` in `.env` to run multiple starterpacks side by side.

## Stack

- **Frontend**: Nuxt 3, Pinia, @nuxt/ui, @nuxtjs/i18n
- **Backend**: FastAPI, SQLAlchemy, Pydantic
- **Database**: PostgreSQL 15 (`npm run db-connect` for psql access)
- **Proxy**: Traefik (handles TLS, routing)
- **Env vars**: See `.env.template` for all available config
- **`.env.preview.app`** (optional, app-owned): extra env vars appended in PR previews only. Not loaded by e2e tests.

### Feature Flags

Toggle features via env vars: `STRIPE_ENABLED`, `ORGANIZATIONS_ENABLED`, `OAUTH_ENABLED`, `LLM_ENABLED`.

## Key Concepts

### Core Files
Files with `⚠️ STARTERPACK CORE — DO NOT MODIFY` header are synced from starterpack. Don't modify directly.
- Manifest: `starter-pack-files.txt`
- Sync: `bash scripts/_core/core-update.sh`

### Public repo
The starterpack repo is public. Never name a sub-app (name, domain, repo, paths, data) in anything that goes to it: code, tests, comments, commits, PRs, issues. Describe the case generically, eg "a sub-app with ~400k pages".

### Component Overrides
Sub-apps can replace core components via `config/component-overrides.ts`. Override components must match original props/events. Use `useOverridable()` to add new override points.

### URL Routing
`/` → Frontend, `/api/*` → Backend (prefix stripped), Subdomains: `static.*`, `adminer.*`

### Email templates
`app/backend/src/templates/email/` is synced from the starterpack. To translate or rebrand an email, put a file with the same name in the app-owned `app/backend/src/templates_app/email/`; it wins over the core one. Add `<name>.subject` there to override the subject line (Jinja, same context as the body). A `<name>_<locale>` file (eg `password_reset_fr.txt`, locale from `DEFAULT_LOCALE`) wins over `<name>`, for bodies and subjects.

### CMS mode
`CMS_ENABLED` (off by default, also read at frontend build time): a site its client edits. Guide in README "CMS mode".
- In an app: templates go in `cms_templates_ext.py`, page looks in a `CmsPageContent` override. Never add a top-level dynamic page (`pages/[slug].vue`, `pages/[...slug].vue`): it shadows CMS pages.
- In core: CMS admin screens are client-facing, so unlike other admin pages they're translated (`cms.*` keys). With the flag off, nothing may change for existing apps.

### DB sessions
`get_session` hands out a session only once one of a few slots is free (`DB_RESERVED_CONNECTIONS`, `DB_SLOT_WAIT_SECONDS`), so a burst queues instead of deadlocking the pool. The session closes once the response is built:
- Background tasks and streaming responses open their own `SessionLocal()` and take IDs, never the request's session or objects loaded with it (they're detached). Using the session after it closed raises.
- A yield dependency's code after its `yield` runs after the close too: commit in the endpoint, not there.
- An endpoint about to wait on an outside service (LLM, slow API) calls `give_back(session)` first, and gives the call a timeout.
- One session per request: `Depends(get_session, use_cache=False)` takes a second slot and can stall a burst. WebSocket routes don't depend on it (directly or through `get_current_user`), it would hold a slot for the socket's life: open a `SessionLocal()` per message.

### Migrations
Manual SQL in `app/backend/migrations/`. Name new migrations `YYYY-MM-DD-vNEXT-description.sql` — the release skill rewrites `vNEXT` to the target version at release time. Use `IF NOT EXISTS`. Define indexes in both models and migrations.

## Testing

**Philosophy**: Unit tests for complex logic only. E2E for critical user flows. Skip simple CRUD (rely on types + linting).

- Backend: `app/backend/tests/` (pytest)
- Frontend: `app/frontend/tests/` (vitest)
- E2E: `app/frontend/e2e/` (Playwright)

## Visual validation (Claude UI checks)

For frontend changes, don't claim done until you've actually looked at the result. The repo ships a Playwright MCP server (see `.mcp.json`) that exposes browser tools to Claude.

- **Dev URL**: read from `.env` — `PUBLIC_URL`, or `http://${PUBLIC_WEBSITE_HOST}:${PUBLIC_PORT}` if not set. Don't hardcode the port.
- **Workflow**: start `npm run dev`, then use `browser_navigate` → `browser_snapshot` (cheap, structured) to find elements → `browser_take_screenshot` only when you need to *see* layout.
- **Margins/spacing**: prefer `browser_evaluate` running `getComputedStyle(el)` or `el.getBoundingClientRect()` over eyeballing pixels.
- **Auth-gated pages**: run `npm run dev-mint-token` (no args → first admin user) or `npm run dev-mint-token -- <email>` for a specific user. The script calls `POST /api/v1/internal/mint-token` (gated by `INTERNAL_API_KEY` in `.env`, plus `INTERNAL_API_ENABLED=true` in prod; the route is unregistered otherwise) and prints a JS snippet — `() => { localStorage.setItem('user-token', '...'); return 'ok'; }` — that you paste straight into `browser_evaluate`. Then navigate to the protected route. The token sits in `localStorage` and persists across tool calls in one Claude Code session. Add `--jwt` for a bare access token (curl) or `--json` for the raw payload.
- **First-time setup** (one shot, prompts sudo): `npx playwright install --with-deps chromium`.

## Preview user seeding

Preview stacks and `npm run seed-preview-users` upsert a roster via `/api/v1/internal/seed-users` (idempotent). Default roster (password = `preview-<role>`): `admin@preview.app` (admin), `user@preview.app`, `premium@preview.app` (premium). Override with `PREVIEW_SEED_USERS` in `.env.preview.app` — see the commented example there for the schema.

## i18n

ALL user-facing text must be translated. Never hardcode user-visible strings.

- **Admin pages** (`/admin/*`): English-only, no translations needed
- **User-facing pages**: Use `const { t } = useI18n()` then `t('key')`
- **Locale files**: `locales/core-{en,fr}.json` (starterpack-managed) + `locales/{en,fr}.json` (app-specific, deep merged)
- **Locale switching**: `useAppLocale()` composable
- **App-owned layouts**: wrap them in `<UApp :locale="uiLocale">` (from `useAppLocale()`) like the core ones, or Nuxt UI's own labels (Close, Show password...) stay in English

## Styling

- **@nuxt/ui components**: Use as-is (dark mode automatic)
- **Custom styling**: Tailwind with `dark:` variants
- **Colors**: `primary-*` for brand, `gray-*` for neutrals, semantic colors for states
- **Inline utilities first**: write Tailwind classes directly on the element. Don't reach for `<style scoped>` + `@apply` for one-off styling — it adds a name-to-rule indirection that obscures the actual CSS and breaks Tailwind IntelliSense.
- **`<style scoped>` is for what utilities can't express**: `:hover`/`:focus`-within compounds, animations/keyframes, or a class repeated 3+ times in the same file (extracting it then beats DRY violations).
- **Avoid `:deep()`**: it pierces component encapsulation and breaks when the child's markup changes between versions. Use the component's documented styling API instead — for Nuxt UI, that's the `:ui` prop with slot keys (`:ui="{ base: 'font-mono text-center' }"`), or class-forwarding props the component exposes. If a child component genuinely doesn't surface what you need, extract that styling concern into a wrapper component or file an issue against the library.
- **Repeated patterns** across files: pull them into a small Vue component, not a shared CSS class. Components compose; classes don't.
- **`main.css` stays minimal**: theme tokens, page layout primitives (`page-box`, `page-content-width`), and that's it. No utility-shorthand classes.

## Premium gating

Frontend `<PremiumGate>` (with `#teaser` / `#gated` slots) is UX, not security. Real entitlement is server-side: every premium write endpoint must depend on `require_premium`. Apps own this helper — pattern mirrors `get_current_admin` in `app/backend/src/helpers/auth.py`. Resolve effective premium via `is_premium_effective(session, db_user)` so managed accounts inherit from their group owner:

```python
async def require_premium(
    session: Session = Depends(get_session),
    user: UserRead = Depends(get_current_user),
) -> UserRead:
    db_user = get_user_by_id(session, user.id)
    if not db_user or not is_premium_effective(session, db_user):
        raise HTTPException(status_code=402, detail="Premium required")
    return user
```

Use `usePremiumStatus()` for entitlement reads outside markup; use `<PremiumBadge>` to mark premium content visually.

Premium decided by the app (a trial, a plan that doesn't cover managed accounts): answer the `PremiumResolution` hook, fired by `is_premium_effective`. Don't write `users.is_premium`, it's recomputed from Stripe and organizations.

Premium arranged outside Stripe (invoices, purchase orders, partners): return it from `config/premium-ext.ts`. The header, the account billing tab and both organization billing tabs then show it instead of selling a Stripe subscription.

## Type Generation

Types auto-generated from Pydantic schemas. Run `bash scripts/_core/convert-models.sh` after schema changes.

## Upgrades

Use `/upgrade-starterpack`. See `docs/upgrades/` for version-specific notes.

## Deployment

Behind a host reverse proxy (nginx, optionally Cloudflare)? Run `npm run setup-host-proxy` to generate the nginx config and wire up real-client-IP resolution. Topologies and manual steps: `docs/deployment/reverse-proxy.md`.

## App-Specific Instructions

@CLAUDE.app.md
