// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import { describe, expect, it } from 'vitest';
import { detectLastNameFirst, duplicateNames, leftOutFields, splitNameLine, splitNames } from '~/utils/name-import';

describe('detectLastNameFirst', () => {
    it('detects ALL-CAPS surnames written first', () => {
        expect(detectLastNameFirst(['MARTIN Alice', 'DUPONT Léa', 'Paul Durand'], ' ')).toBe(true);
    });

    it('keeps the default order for "First LAST" and plain names', () => {
        expect(detectLastNameFirst(['Alice MARTIN', 'Léa DUPONT'], ' ')).toBe(false);
        expect(detectLastNameFirst(['Alice Martin', 'Léa Dupont'], ' ')).toBe(false);
    });

    it('ignores initials, all-caps lines and single names', () => {
        expect(detectLastNameFirst(['A Martin', 'ALICE MARTIN', 'Alice'], ' ')).toBe(false);
    });

    it('works with other delimiters', () => {
        expect(detectLastNameFirst(['ÉLOI;Jean', 'MARTIN;Alice'], ';')).toBe(true);
    });
});

describe('splitNameLine', () => {
    it('splits on runs of spaces or on the delimiter', () => {
        expect(splitNameLine('  MARTIN   Alice ', ' ')).toEqual(['MARTIN', 'Alice']);
        expect(splitNameLine('Martin, Alice', ',')).toEqual(['Martin', 'Alice']);
    });

    it('keeps compound names whole around the ALL-CAPS surname', () => {
        expect(splitNameLine('DE LA TOUR Hugo', ' ')).toEqual(['DE LA TOUR', 'Hugo']);
        expect(splitNameLine('Jean Pierre MARTIN', ' ')).toEqual(['Jean Pierre', 'MARTIN']);
        expect(splitNameLine('Marie Anne Dupont', ' ')).toEqual(['Marie', 'Anne Dupont']);
    });
});

describe('splitNames', () => {
    it('makes several names of a line with two separators or more', () => {
        const names = [
            ['Anna', ''],
            ['Paul', ''],
            ['Joan', ''],
        ];
        expect(splitNames(['Anna, Paul, Joan'], ',')).toEqual(names);
        expect(splitNames(['Anna; Paul; Joan;'], ';')).toEqual(names);
        expect(splitNames(['Anna DOE, Paul MARTIN, Joan ROE'], ',')[1]).toEqual(['Paul', 'MARTIN']);
        expect(splitNames(['Anna, Paul, Joan, Lucas 2'], ',')).toHaveLength(4);
        expect(splitNames(['Anna, Paul, Joan,', 'Tom, Lea, Max,'], ',')).toHaveLength(6);
        expect(splitNames(['Anna, Paul, Joan', 'Tom, Lea, Table 4'], ',')).toHaveLength(6);
        expect(splitNames(['Table 1, Table 2, Table 3', 'Table 4, Table 5, Table 6'], ',')).toHaveLength(6);
    });

    it('keeps "last, first" as one name, next to such a line too', () => {
        expect(splitNames(['DOE, Anna', 'ROE, Joan,', 'Tom, Lea, Max'], ',').slice(0, 2)).toEqual([
            ['DOE', 'Anna'],
            ['ROE', 'Joan'],
        ]);
    });

    it.each([
        ['a header', ['Nom;Prénom;Sexe;Classe', 'MARTIN;Alice;F;5B', 'DUPONT;Léa;F;5B']],
        ['a title', ['Classe 5B', 'MARTIN;Alice;F;5B', 'DUPONT;Léa;F;5B']],
        ['an incomplete line', ['MARTIN;Alice;F;5B', 'ROE;Tom;M;5B', 'DUPONT;Léa']],
        ['a gender only', ['MARTIN;Alice;F', 'DUPONT;Léa;F', 'ROE;Tom;M']],
        ['dates', ['MARTIN;Alice;12/03/2015', 'DUPONT;Léa;01/09/2015']],
    ])('ignores the other columns of an export with %s', (_, lines) => {
        const names = splitNames(lines, ';');
        expect(names).toHaveLength(lines.length);
        expect(names).toContainEqual(['MARTIN', 'Alice']);
        expect(names).toContainEqual(['DUPONT', 'Léa']);
    });

    it('takes the first two columns of a spreadsheet', () => {
        expect(splitNames(['MARTIN\tAlice\tParis'], '\t')).toEqual([['MARTIN', 'Alice']]);
    });
});

describe('leftOutFields', () => {
    it('gives what a list read as columns leaves out', () => {
        expect(leftOutFields(['MARTIN;Alice;F;5B', 'DUPONT;Léa;F;5B'], ';')).toEqual(['F', '5B']);
        expect(leftOutFields(['MARTIN\tAlice\tParis'], '\t')).toEqual(['Paris']);
        // Names, but one comes back in the same column.
        expect(leftOutFields(['Anna, Paul, Joan', 'Tom, Lea, Joan', 'Max, Eva, Ian'], ',')).toEqual(['Joan', 'Ian']);
    });

    it('is empty when every name is read', () => {
        expect(leftOutFields(['Anna, Paul, Joan', 'DOE, Anna'], ',')).toEqual([]);
        expect(leftOutFields(['Marie Anne Dupont'], ' ')).toEqual([]);
    });
});

describe('duplicateNames', () => {
    it('marks names already in the group, then repeats, whatever the case', () => {
        expect(duplicateNames(['Alice', 'LÉA', 'Bob', ' bob ', 'léa'], ['Léa'])).toEqual([
            null,
            'existing',
            null,
            'repeated',
            'existing',
        ]);
    });
});
