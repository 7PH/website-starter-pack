/**
 * Extra npm packages for Vite to pre-bundle when the dev server starts, added to the core list in nuxt.config.ts.
 *
 * List a package here when the dev server logs "new dependencies optimized: ... reloading" on a cold start: Vite found it
 * late and reloaded the page mid-load, which slows down e2e on CI (its dev server always starts cold).
 *
 * @example
 * export const OPTIMIZE_DEPS_EXT = ['@capacitor/core', '@capacitor/app'];
 */
export const OPTIMIZE_DEPS_EXT: string[] = [];
