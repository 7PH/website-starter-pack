// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import { describe, expect, it } from 'vitest';
import {
    detectDelimiter,
    detectLastNameFirst,
    duplicateNames,
    importedNames,
    leftOutFields,
    splitNameLine,
    splitNames,
} from '~/utils/name-import';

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

describe('a list copied from a spreadsheet or a document', () => {
    /** What the window makes of a pasted text, before any choice by the owner. */
    function read(text: string): string[] {
        const lines = text.split('\n').map((line) => line.trim());
        const delimiter = detectDelimiter(lines);
        const lastFirst = detectLastNameFirst(lines, delimiter);
        return splitNames(lines, delimiter).map(([a, b]) => (lastFirst && b ? `${b} ${a}` : `${a} ${b}`.trim()));
    }
    const people = ['Alice Martin', 'Tom Roe'];

    it.each([
        ['headings', 'Nom;Prénom\nMartin;Alice\nRoe;Tom'],
        ['headings, first name first', 'First name,Last name\nAlice,Martin\nTom,Roe'],
        ['a column of numbers', 'N°\tNOM\tPrénom\n1\tMartin\tAlice\n2\tRoe\tTom'],
        ['numbers and a missing one', 'N°;Nom;Prénom\n1;Martin;Alice\n;Roe;Tom'],
        ['numbers without a heading', '1;Alice;Martin\n2;Tom;Roe'],
        ['numbers with a dot', 'N°\tNom\tPrénom\n1.\tMartin\tAlice\n2.\tRoe\tTom'],
        ['a column only its heading tells apart', 'Nom;Prénom;Ville\nMartin;Alice;Paris\nRoe;Tom;Lyon'],
        ['a numbered list', '1. Alice Martin\n2) Tom Roe'],
        ['dashes and bullets', '- Alice Martin\n• Tom Roe'],
        ['ids', 'N°;NOM;Prénom\n2024-001;Martin;Alice\n2024-002;Roe;Tom'],
        ['other columns first', '#;Civilité;Prénom;Nom;Classe\n1;Mme;Alice;Martin;CP\n2;M.;Tom;Roe;CE1'],
        ['the full name in one column', 'N°;Nom et prénom;Classe\n1;Alice Martin;5B\n2;Tom Roe;5B'],
        ['bullets followed by a tab', '•\tAlice Martin\n•\tTom Roe'],
        ['a full name next to its parts', 'Full name;First name;Last name\nA Martin;Alice;Martin\nT Roe;Tom;Roe'],
        ['a column of pupils', 'Élève;Classe\nAlice Martin;5B\nTom Roe;5B'],
        ['a heading above names', 'Nom et prénom\nAlice Martin\nTom Roe'],
        ['a numbered line', '1. Alice Martin, 2. Tom Roe, 3. Léa'],
        ['pairs on one line', 'MARTIN, Alice; ROE, Tom'],
    ])('reads %s', (_, text) => {
        expect(read(text).map((name) => name.toLowerCase())).toEqual(
            expect.arrayContaining(people.map((name) => name.toLowerCase())),
        );
        expect(read(text)).toHaveLength(text.includes('3. Léa') ? 3 : 2);
    });

    it.each([
        ['Second year - Wednesday 5pm\nFirst name, Last name\nAlice, Martin\nTom, Roe', 'Second year - Wednesday 5pm'],
        ['Classe 5B, 2026\nNom, Prénom\nMartin, Alice\nRoe, Tom', 'Classe 5B, 2026'],
        ['Classe 5B\nNom et prénom\nAlice Martin\nTom Roe', 'Classe 5B'],
    ])('leaves out a title above the headings, and says so', (text, title) => {
        const lines = text.split('\n');
        expect(read(text)).toHaveLength(2);
        expect(read(text)[0]!.toLowerCase()).toContain('martin');
        expect(leftOutFields(lines, detectDelimiter(lines))).toEqual([title]);
    });

    it.each([
        ['Martin;Alice\nRoe;Tom\nNom;Prénom\nPoe;Hugo', 3],
        ['Alice Martin\nTom Roe\nName\nHugo Poe', 3],
        ['Alice, Martin\nFirst name, Last name', 1],
    ])('keeps the names above headings: %s', (text, count) => {
        expect(read(text)).toHaveLength(count);
        expect(read(text)[0]!.toLowerCase()).toContain('alice');
    });

    it('keeps the first line of a list without headings', () => {
        expect(read('Second year\nAlice Martin')).toEqual(['Second year', 'Alice Martin']);
    });

    it('reads both separators on one line', () => {
        expect(read('Léa ; Tom; Hugo, Jean-Baptiste')).toEqual(['Léa', 'Tom', 'Hugo', 'Jean-Baptiste']);
        expect(read('DOE, Anna\nROE, Joan\nLéa; Tom; Max')).toEqual(['Anna DOE', 'Joan ROE', 'Léa', 'Tom', 'Max']);
    });

    it('keeps names that look like headings or numbers', () => {
        expect(read('Nom, Anna\nRoe, Joan')).toEqual(['Nom Anna', 'Roe Joan']);
        expect(read('Table 1\nTable 2')).toEqual(['Table 1', 'Table 2']);
        expect(read('Student 1, Student 2, Student 3\nStudent 4, Student 5, Student 6')).toHaveLength(6);
        expect(read('Student\nTeacher\nParent')).toEqual(['Student', 'Teacher', 'Parent']);
        expect(read('Élève1\nÉlève2')).toEqual(['Élève1', 'Élève2']);
        expect(read('1-A\n1-B\n2-A')).toEqual(['1-A', '1-B', '2-A']);
        expect(read('1, 2, 3, 4')).toHaveLength(4);
        expect(read('6 A\n6 B\n5 A\n5 B')).toEqual(['6 A', '6 B', '5 A', '5 B']);
        expect(read('6 A\n5 B\n4 C')).toEqual(['6 A', '5 B', '4 C']);
        expect(read('6 A\n5 A\n4 A')).toEqual(['6 A', '5 A', '4 A']);
        expect(read('6;A\n6;B\n5;A\n5;B')).toEqual(['6 A', '6 B', '5 A', '5 B']);
        expect(read('Léa\nTom\nHugo\n3 Mousquetaires')).toContain('3 Mousquetaires');
    });

    it('keeps a first or last name in two words when the other is missing', () => {
        expect(read('MARTIN\tLéa\t5B\nDE LA TOUR\t\t5B\nROE\tTom\t5B')).toContain('DE LA TOUR');
        const lines = ['Prénom;Classe', 'Jean Pierre;5B', 'Léa;5B'];
        expect(splitNames(lines, ';')).toEqual([
            ['Jean Pierre', ''],
            ['Léa', ''],
        ]);
    });

    it('keeps two first names after a last name', () => {
        expect(read('MARTIN;Léa, Marie\nROE;Tom')).toEqual(['Léa, Marie MARTIN', 'Tom ROE']);
    });
});

describe('leftOutFields', () => {
    it('gives what a list read as columns leaves out', () => {
        expect(leftOutFields(['MARTIN;Alice;F;5B', 'DUPONT;Léa;F;5B'], ';')).toEqual(['F', '5B']);
        expect(leftOutFields(['MARTIN\tAlice\tParis'], '\t')).toEqual(['Paris']);
        // Names, but one comes back in the same column.
        expect(leftOutFields(['Anna, Paul, Joan', 'Tom, Lea, Joan', 'Max, Eva, Ian'], ',')).toEqual(['Joan', 'Ian']);
    });

    it('gives the ages, not the numbers of the lines', () => {
        expect(leftOutFields(['N°;Nom;Prénom;Âge', '1;Martin;Alice;12'], ';')).toEqual(['12']);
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

describe('importedNames', () => {
    const read = (text: string, uppercase = true) => {
        const lines = text.split('\n');
        const delimiter = detectDelimiter(lines);
        return importedNames(lines, delimiter, detectLastNameFirst(lines, delimiter), uppercase).map(
            (name) => name.display_name,
        );
    };

    it('keeps typed names as they are, alone or not', () => {
        for (const name of ['Marie Lou', 'Léa M.', 'léa', 'DOE Anna', 'DJ Max', '6 A'])
            expect(read(name)).toEqual([name]);
        expect(read('Marie Lou\nLéa M.\nTom')).toEqual(['Marie Lou', 'Léa M.', 'Tom']);
        expect(read('Alice Martin\nJean Pierre MARTIN')).toEqual(['Alice Martin', 'Jean Pierre MARTIN']);
    });

    it.each(['J. Martin\nP. Durand', 'JP Martin\nTJ Smith', 'DJ Max\nMC Solaar', 'PC 1\nPC 2', 'ULIS A\nULIS B'])(
        'does not take initials for a last name: %s',
        (text) => expect(read(text)).toEqual(text.split('\n')),
    );

    it('puts the last name last', () => {
        expect(read('LI Anna\nMARTIN Alice\nROE Tom')).toEqual(['Anna LI', 'Alice MARTIN', 'Tom ROE']);
        expect(read('MARTIN Alice\nDE LA TOUR Hugo')).toEqual(['Alice MARTIN', 'Hugo DE LA TOUR']);
        expect(importedNames(['Martin Alice'], ' ', true, true)[0]!.display_name).toBe('Alice MARTIN');
    });

    it('writes the names of a table like signup does', () => {
        expect(read('alice;Martin\nTom;Roe')).toEqual(['Alice MARTIN', 'Tom ROE']);
        expect(read('alice;Martin\nTom;Roe', false)).toEqual(['Alice Martin', 'Tom Roe']);
    });
});
