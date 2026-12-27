// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import { describe, expect, it } from 'vitest';
import { readCodes, writeFullCode } from '~/utils/full-code';

/** "4821-K7P2M9A" for each reading */
const read = (text: string, pickedId?: number) =>
    readCodes(text, pickedId).map(({ id, code }) => `${id}-${code.replace(/[\s-]/g, '').toUpperCase()}`);

describe('readCodes', () => {
    it('reads what writeFullCode writes', () => {
        const code = { id: 4821, code: 'K7P2M9A' };
        expect(writeFullCode(code)).toBe('4821-K7P2M9A');
        expect(readCodes('4821-K7P2M9A')).toEqual([code]);
    });

    it.each([
        '  4821-k7p2m9a ',
        '4821 k7p2m9a',
        '4821 - k7p2m9a',
        '4821–k7p2m9a',
        '4821—k7p2m9a',
        '482l-k7p2m9a',
        '4821-K7P–2M9A',
        '4821K7P2M9A',
        '482lk7p 2m9a',
        '4821K7P-2M9A',
        '4821 K7P 2M9A',
    ])('reads "%s"', (typed) => expect(read(typed)).toEqual(['4821-K7P2M9A']));

    it.each(['48 21K7P2M9A', '4 8 2 1 K 7 P 2 M 9 A'])('reads "%s" first as one text', (typed) =>
        expect(read(typed)[0]).toBe('4821-K7P2M9A'),
    );

    it('reads O, I and L as digits in the id only', () => {
        expect(readCodes('lOi-OIL42')).toEqual([{ id: 101, code: 'OIL42' }]);
    });

    it('gives the newer length first when an older code is possible', () => {
        expect(read('4821289ZZ')).toEqual(['48-21289ZZ', '4821-289ZZ']);
        expect(read('4821-289ZZ')).toEqual(['4821-289ZZ']);
        expect(read('4821 289ZZ')).toEqual(['4821-289ZZ']);
    });

    it('keeps codes of another length, with their dashes', () => {
        expect(readCodes('4821-ABC-DEF')).toEqual([{ id: 4821, code: 'ABC-DEF' }]);
        expect(read('4821 ABCDEF')).toContain('4821-ABCDEF');
    });

    it.each(['', 'K7P2M9A', '28K7P2M', '4821', '4821-', '4821 - ', 'ABC-K7P2M9A', '0-K7P2M9A', '99999999999-K7P2M9A'])(
        'refuses "%s"',
        (typed) => expect(readCodes(typed)).toEqual([]),
    );

    it.each([
        ['K7M4P', ['7-K7M4P']],
        ['28 9ZZ', ['7-289ZZ']],
        ['28 9ZZAB', ['7-289ZZAB']],
        ['28K7P2M', ['7-28K7P2M']],
        ['4821-K7P2M9A', ['4821-K7P2M9A']],
        ['4821K7P2M9A', ['4821-K7P2M9A', '7-4821K7P2M9A']],
        // Their own full code: a typo is one failure, not two.
        ['7K7P2M9A', ['7-K7P2M9A']],
        ['K7P2M9AXYZ', ['7-K7P2M9AXYZ']],
    ])('reads "%s" for a picked account', (typed, expected) => expect(read(typed, 7)).toEqual(expected));
});
