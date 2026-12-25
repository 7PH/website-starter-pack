// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import { describe, expect, it } from 'vitest';
import { readFullCode, writeFullCode } from '~/utils/full-code';

describe('readFullCode', () => {
    it('reads what writeFullCode writes', () => {
        const code = { id: 4821, code: 'K7P2M9A' };
        expect(writeFullCode(code)).toBe('4821-K7P2M9A');
        expect(readFullCode('4821-K7P2M9A')).toEqual(code);
    });

    it.each(['  4821-k7p2m9a ', '4821 k7p2m9a', '4821 - k7p2m9a', '4821–k7p2m9a', '4821—k7p2m9a', '482l-k7p2m9a'])(
        'reads "%s"',
        (typed) => expect(readFullCode(typed)).toEqual({ id: 4821, code: 'k7p2m9a' }),
    );

    it('reads O, I and L as digits in the id only', () => {
        expect(readFullCode('lOi-OIL42')).toEqual({ id: 101, code: 'OIL42' });
    });

    it.each(['', 'K7P2M9A', '4821K7P2M9A', '4821-', '4821 - ', 'ABC-K7P2M9A', '0-K7P2M9A', '99999999999-K7P2M9A'])(
        'refuses "%s"',
        (typed) => expect(readFullCode(typed)).toBeNull(),
    );
});
