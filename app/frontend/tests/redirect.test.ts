// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.
import { describe, expect, it } from 'vitest';
import { safeRedirect } from '~/utils/redirect';

describe('safeRedirect', () => {
    it.each(['/', '/account?tab=billing', '/a/b?x=1&y=2#top'])('keeps the same-origin path %s', (path) => {
        expect(safeRedirect(path)).toBe(path);
    });

    it.each([
        undefined,
        null,
        ['/a'],
        '',
        'account',
        'https://evil.example',
        'javascript:alert(1)',
        '//evil.example',
        '/\\evil.example',
        '/\t/evil.example',
        '/\n/evil.example',
    ])('falls back to / for %j', (value) => {
        expect(safeRedirect(value)).toBe('/');
    });
});
