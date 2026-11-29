// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

/**
 * A post-login redirect target, or "/" when it isn't a same-origin path.
 * Blocks open redirects: `//host` and `/\host` are other sites to a browser, and it drops tabs and newlines first.
 */
export function safeRedirect(value: unknown): string {
    if (typeof value !== 'string' || !value.startsWith('/')) return '/';
    // eslint-disable-next-line no-control-regex
    if (/[\u0000-\u001f\u007f]/.test(value) || value.startsWith('//') || value.startsWith('/\\')) return '/';
    return value;
}
