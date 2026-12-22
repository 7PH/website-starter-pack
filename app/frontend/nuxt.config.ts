// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.
// https://nuxt.com/docs/api/configuration/nuxt-config
import { fileURLToPath } from 'node:url';
import tailwindcss from '@tailwindcss/vite';
import { ANALYTICS } from './config/analytics-ext';
import { CSP_EXT } from './config/csp-ext';
import { OPTIMIZE_DEPS_EXT } from './config/optimize-deps-ext';
import { ROUTE_RULES_EXT } from './config/route-rules-ext';
import { SECURITY_HEADERS_OVERRIDE } from './config/security-headers';
import sitemapExt from './config/sitemap-ext';

const PUBLIC_URL = process.env.PUBLIC_URL || '';

// When MOBILE_APP=1, build a static SPA bundle suitable for bundling into a Capacitor wrapper.
const IS_MOBILE_APP = process.env.MOBILE_APP === '1';

// When SITEMAP_ENABLED=false, the @nuxtjs/sitemap module registers no /sitemap.xml
// route. High-scale apps (precomputed XML, cron-driven indexing) can flip this off
// and serve /sitemap.xml their own way — via public/, a server route, or upstream Nginx.
const SITEMAP_ENABLED = process.env.SITEMAP_ENABLED !== 'false';

// CMS mode: public route for free pages and their sitemap entries (see `hooks`).
// Off = nothing registered, so a sub-app keeps its own catch-all page.
const CMS_ENABLED = process.env.CMS_ENABLED === 'true';
const localPath = (path: string) => fileURLToPath(new URL(path, import.meta.url));

// Content-Security-Policy, built from env so each app's media + analytics
// origins are allowed. Add sources in config/csp-ext.ts, override or remove it in config/security-headers.ts
// (set to ''); per-route exceptions (e.g. /embed needing `frame-ancestors *`)
// go in config/route-rules-ext.ts at a path more specific than '/**'.
const IS_DEV = process.env.NODE_ENV !== 'production';
const STATIC_ORIGIN = process.env.STATIC_ORIGIN || (PUBLIC_URL ? PUBLIC_URL.replace('://', '://static.') : '');
const CSP: Record<string, string[]> = {
    'default-src': ["'self'"],
    // 'unsafe-inline' is required by Nuxt SSR (no nonces); 'unsafe-eval' + ws: are dev-only (HMR).
    'script-src': ["'self'", "'unsafe-inline'", ...ANALYTICS.origins, IS_DEV ? "'unsafe-eval'" : ''],
    'style-src': ["'self'", "'unsafe-inline'"],
    'img-src': ["'self'", 'data:', 'blob:', STATIC_ORIGIN],
    // api.iconify.design: @nuxt/icon fetches icons from the Iconify CDN (see the `icon` config below).
    'connect-src': ["'self'", 'https://api.iconify.design', ...ANALYTICS.origins, IS_DEV ? 'ws: wss:' : ''],
    'frame-ancestors': ["'self'"],
    'base-uri': ["'self'"],
    'form-action': ["'self'"],
};
for (const [directive, sources = []] of Object.entries(CSP_EXT)) {
    CSP[directive] = [...(CSP[directive] ?? ["'self'"]), ...sources];
}
const CONTENT_SECURITY_POLICY = Object.entries(CSP)
    .map(([directive, sources]) => [directive, ...sources.filter(Boolean)].join(' '))
    .join('; ');

// Default security headers (merged with project overrides)
const DEFAULT_SECURITY_HEADERS: Record<string, string> = {
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'SAMEORIGIN',
    'X-XSS-Protection': '1; mode=block',
    'Referrer-Policy': 'strict-origin-when-cross-origin',
    'Permissions-Policy': 'geolocation=(), microphone=(), camera=()',
    'Content-Security-Policy': CONTENT_SECURITY_POLICY,
};

// Merge and filter out empty values (empty string = remove header)
const securityHeaders = Object.fromEntries(
    Object.entries({ ...DEFAULT_SECURITY_HEADERS, ...SECURITY_HEADERS_OVERRIDE }).filter(([, value]) => value !== ''),
);

export default defineNuxtConfig({
    compatibilityDate: '2025-01-01',

    ...(IS_MOBILE_APP && { ssr: false }),

    nitro: {
        ...(IS_MOBILE_APP && { preset: 'static' }),
        // .br/.gz next to each asset, for nginx's brotli_static/gzip_static
        compressPublicAssets: { gzip: true, brotli: true },
    },

    // Route-specific rules. Sub-app rules (config/route-rules-ext.ts) are
    // spread FIRST so starter's own rules win on conflict.
    routeRules: {
        ...ROUTE_RULES_EXT,
        // Security headers for all routes (customize in config/security-headers.ts)
        '/**': { headers: securityHeaders },
        // Disable SSR for auth/admin pages (auth is client-side, no SEO needed)
        '/admin/**': { ssr: false },
        '/login': { ssr: false },
        '/verify-email': { ssr: false },
        '/reset-password': { ssr: false },
    },

    hooks: CMS_ENABLED
        ? {
              // Catch-alls rank last in vue-router, so every app route wins over a CMS page.
              'pages:extend'(pages) {
                  // A top-level param route (pages/[slug].vue, pages/[...slug].vue) would take every address first.
                  if (pages.some((page) => /^\/:[^/]+$/.test(page.path))) {
                      console.warn(
                          "[cms] CMS pages are unreachable: your app's top-level dynamic route wins. Render CMS pages from it with useCmsPage(slug).",
                      );
                      return;
                  }
                  pages.push({
                      name: 'cms-page',
                      path: '/:slug(.*)*',
                      file: localPath('./components/cms/CmsPublicPage.vue'),
                  });
              },
              'nitro:config'(nitroConfig) {
                  nitroConfig.plugins = [...(nitroConfig.plugins ?? []), localPath('./server/cms-sitemap.ts')];
                  nitroConfig.handlers = [
                      ...(nitroConfig.handlers ?? []),
                      { middleware: true, handler: localPath('./server/cms-trailing-slash.ts') },
                  ];
              },
          }
        : {},

    app: {
        pageTransition: { name: 'page', mode: 'out-in' },
        // Analytics tracker(s) from config/analytics-ext.ts
        head: { script: ANALYTICS.scripts },
    },

    // Vite config for Docker/WSL2 file watching
    vite: {
        plugins: [tailwindcss()],
        // Pre-bundled at dev server start. Vite skips deps imported only from node_modules (reka-ui, via @nuxt/ui) and
        // finds others late, then reloads the page: a cold first load was ~1,600 requests and ~27 s on 2 CPUs.
        optimizeDeps: {
            include: [
                'reka-ui',
                '@nuxt/ui/locale',
                '@nuxt/ui/composables/useLocale',
                '@vue/devtools-core',
                '@vue/devtools-kit',
                ...OPTIMIZE_DEPS_EXT,
            ],
        },
        server: {
            watch: {
                usePolling: true,
                interval: 1000,
            },
        },
    },

    runtimeConfig: {
        // Server-only (NOT exposed to the browser). Used by useApi during SSR
        // to reach the backend over the Docker network rather than the public URL.
        apiInternal: '', // NUXT_API_INTERNAL — e.g. http://backend:80/v1
        trustedIpHeader: '', // NUXT_TRUSTED_IP_HEADER — set from TRUSTED_IP_HEADER, so SSR calls carry the visitor's IP
        public: {
            appName: 'My App', // NUXT_PUBLIC_APP_NAME
            apiBase: '/api/v1', // NUXT_PUBLIC_API_BASE - relative path, same origin
            baseUrl: PUBLIC_URL, // Reuses existing PUBLIC_URL — used for sitemap, canonical, schema.org absolute URLs
            stripeEnabled: false, // NUXT_PUBLIC_STRIPE_ENABLED - enable billing features
            organizationsEnabled: false, // NUXT_PUBLIC_ORGANIZATIONS_ENABLED - enable org features
            managedAccountsEnabled: false, // NUXT_PUBLIC_MANAGED_ACCOUNTS_ENABLED - enable managed-account groups (email-less code sign-in)
            orgSelfServiceSubscriptions: true, // NUXT_PUBLIC_ORG_SELF_SERVICE_SUBSCRIPTIONS - allow org admins to subscribe
            orgSelfServiceCreation: true, // NUXT_PUBLIC_ORG_SELF_SERVICE_CREATION - allow users to create orgs
            orgInvitationsEnabled: false, // NUXT_PUBLIC_ORG_INVITATIONS_ENABLED - use email invitations instead of direct-add
            cmsEnabled: false, // NUXT_PUBLIC_CMS_ENABLED - CMS mode (editor role, media library, pages)
            adminerUrl: '', // NUXT_PUBLIC_ADMINER_URL - external URL to Adminer
            defaultLocale: '', // NUXT_PUBLIC_DEFAULT_LOCALE
            mobileApp: IS_MOBILE_APP, // true when bundled inside a Capacitor wrapper
        },
    },

    modules: ['@pinia/nuxt', '@nuxt/ui', '@nuxtjs/i18n', '@vueuse/nuxt', '@nuxtjs/sitemap'],

    site: {
        url: PUBLIC_URL,
        name: process.env.NUXT_PUBLIC_APP_NAME || 'My App',
    },

    sitemap: {
        enabled: SITEMAP_ENABLED,
        // Disable auto-discovery; ship explicit URLs so private pages don't leak.
        // Sub-apps add their own public URLs via config/sitemap-ext.ts.
        excludeAppSources: true,
        urls: async () => {
            const defaults = [
                { loc: '/' },
                { loc: '/legal/privacy' },
                { loc: '/legal/terms' },
                { loc: '/legal/cookies' },
            ];
            const extra = await sitemapExt();
            return [...defaults, ...extra];
        },
    },

    colorMode: {
        preference: 'system',
        fallback: 'light',
        classSuffix: '',
        storageKey: 'color-mode',
    },

    icon: {
        // Use Iconify CDN to avoid /api conflict with backend proxy
        provider: 'iconify',
        serverBundle: 'remote',
        clientBundle: {
            scan: true,
        },
    },

    i18n: {
        // baseUrl + per-locale `language` enable hreflang emission. Currently a no-op
        // because strategy='no_prefix' means both locales share the same URL. To
        // ship translated content with proper hreflang, switch strategy to
        // 'prefix_except_default' (or similar) so each locale has a distinct URL.
        baseUrl: PUBLIC_URL,
        locales: [
            { code: 'fr', name: 'Français', language: 'fr-FR' },
            { code: 'en', name: 'English', language: 'en-US' },
        ],
        defaultLocale: (process.env.NUXT_PUBLIC_DEFAULT_LOCALE || 'en') as 'fr' | 'en',
        strategy: 'no_prefix',
        vueI18n: '~/config/i18n.ts',
        detectBrowserLanguage: {
            useCookie: true,
            cookieKey: 'i18n_locale',
            redirectOn: 'root',
        },
    },

    css: ['~/assets/css/main.css'],
});
