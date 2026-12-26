// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import { describe, expect, it } from 'vitest';
import { detectLastNameFirst, duplicateNames, splitNameLine, splitNames } from '~/utils/name-import';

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
        expect(splitNames(['Table 1, Table 2, Table 3', 'Table 4, Table 5, Table 6'], ',')).toHaveLength(6);
    });

    it('keeps "last, first" as one name, next to such a line too', () => {
        expect(splitNames(['DOE, Anna', 'ROE, Joan,', 'Tom, Lea, Max'], ',').slice(0, 2)).toEqual([
            ['DOE', 'Anna'],
            ['ROE', 'Joan'],
        ]);
    });

    it('ignores the other columns of an export', () => {
        const names = [
            ['Nom', 'Prénom'],
            ['MARTIN', 'Alice'],
        ];
        expect(splitNames(['Nom;Prénom;Sexe;Classe', 'MARTIN;Alice;F;5B'], ';')).toEqual(names);
        expect(splitNames(['MARTIN;Alice;F', 'DUPONT;Léa;F', 'ROE;Tom;M', 'DOE;Max;M'], ';')).toHaveLength(4);
        expect(splitNames(['Nom\tPrénom\tSexe', 'MARTIN\tAlice\tF'], '\t')).toEqual(names);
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
