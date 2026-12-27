// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

const isAllCaps = (word: string) => word.length > 1 && word === word.toUpperCase() && word !== word.toLowerCase();

/**
 * Split one pasted name line into two fields. With spaces, the cut falls where an ALL-CAPS run (the
 * surname) meets the rest, so "DE LA TOUR Hugo" and "Jean Pierre MARTIN" stay whole; otherwise after the first word.
 */
export function splitNameLine(line: string, delimiter: string): [string, string] {
    if (delimiter !== ' ') {
        const [first = '', second = ''] = line.split(delimiter, 2);
        return [first.trim(), second.trim()];
    }
    const words = line.trim().split(/\s+/);
    const caps = words.map(isAllCaps);
    const boundary = caps.findIndex((c) => c !== caps[0]);
    const cut = boundary > 0 && caps.slice(boundary).every((c) => c === caps[boundary]) ? boundary : 1;
    return [words.slice(0, cut).join(' '), words.slice(cut).join(' ')];
}

const mostlyDigits = (values: string[]) => values.filter((v) => /[\d@]/.test(v)).length * 2 > values.length;
const oftenRepeated = (values: string[]) => new Set(values).size * 3 <= values.length * 2;

/**
 * True for an export with more columns than the name ("MARTIN;Alice;F;5B"): a class, a gender, a date... after it.
 * Lines of names ("Anna, Paul, Joan") hold no such column. Each is judged on the lines that have it: a title or an
 * incomplete line changes nothing.
 */
function hasOtherColumns(rows: string[][]): boolean {
    const width = Math.max(0, ...rows.map((row) => row.length));
    const columns = Array.from({ length: width }, (_, i) => rows.map((row) => row[i] ?? '').filter(Boolean));
    if (columns.slice(0, 2).some(mostlyDigits)) return false;
    return columns.slice(2).some((values) => values.length > 1 && (mostlyDigits(values) || oftenRepeated(values)));
}

// "1. Léa", "2) Tom", "3 - Hugo", "- Anna", "• Paul", but not "1-A" or "1.B"
const withoutMarker = (text: string) =>
    text.replace(/^\s*(?:\d+\s*[.)](?=\s|\p{L}{2})|\d+\s*-(?=\s)|[-–—•*·▪])\s*/u, '').trim();
const isNumber = (field: string) => /^\d+[.)]?$/.test(field);

const FIRST_NAME = '(?:prenoms?(?: de l eleve)?|first ?names?|given names?)';
const FULL_NAME =
    '(?:noms? (?:et )?prenoms?|prenoms? (?:et )?noms?|first (?:and )?last names?|noms? complets?|full ?names?)';
const NAME = `(?:${FIRST_NAME}|${FULL_NAME}|noms?(?: (?:usuel|de famille|d usage|de l eleve))?|(?:last |family )?names?|(?:last|sur)names?)`;
const PERSON = '(?:eleves?|students?)';
const OTHER = `(?:(?:n|no|num|numero|id)(?: eleves?)?|classes?|class|groupe?|sexe?|genre|gender|${PERSON}|et|and|e ?mail|telephone|tel|phone|age|ville|city)`;
const plain = (text: string) =>
    text
        .normalize('NFD')
        .replace(/\p{M}/gu, '')
        .toLowerCase()
        .replace(/\(s\)|[^a-z0-9]+/g, ' ')
        .trim();
const isHeading = (text: string, pattern: string) => new RegExp(`^${pattern}$`).test(plain(text));

/** The columns that hold the names, if this line is the headings of a table. */
function nameColumns(row: string[]): number[] | null {
    const names = row.flatMap((field, i) => (isHeading(field, NAME) ? [i] : []));
    const first = names.find((i) => isHeading(row[i]!, FIRST_NAME));
    const last = names.find((i) => !isHeading(row[i]!, `(?:${FIRST_NAME}|${FULL_NAME})`));
    if (first !== undefined && last !== undefined) return [first, last].sort((a, b) => a - b);
    // A single one could be someone's last name ("Nom, Anna"), unless the other fields are headings too.
    const allHeadings = row.length > 1 && row.every((field) => !field || isHeading(field, `(?:${NAME}|${OTHER})`));
    if (!allHeadings) return null;
    if (names.length) return names.slice(0, 2);
    const person = row.findIndex((field) => isHeading(field, PERSON));
    return person >= 0 && row.some((field) => field && !isHeading(field, PERSON)) ? [person] : null;
}

/**
 * How many lines of title the list starts with: one right above the headings ("Second year", then "Name;Class").
 * More could be names, with the headings of a second list under them.
 */
const titleLines = (headings: number, lines: string[]) => (headings === 1 && lines.length > 2 ? 1 : 0);

/**
 * The fields of each line of a pasted list, without the headings, a title above them, the list marks and a first
 * column of numbers.
 */
function readList(lines: string[], delimiter: string) {
    const rows = lines.map((line) => {
        if (delimiter === ' ') return withoutMarker(line).split(/\s+/);
        const [first = '', ...others] = line.split(delimiter).map((field) => field.trim());
        // Word puts a tab after its bullets.
        if (first && !isNumber(first) && !withoutMarker(first)) return others;
        // A number alone is a column, dropped below: without it the others would shift under the headings.
        return [isNumber(first) ? first : withoutMarker(first), ...others];
    });
    const headings = delimiter === ' ' || rows.length < 2 ? -1 : rows.findIndex(nameColumns);
    if (headings >= 0) {
        const header = rows[headings]!;
        const [a, b] = nameColumns(header) as [number, number?];
        const title = titleLines(headings, lines);
        const others = rows.filter((_, i) => i !== headings && i >= title);
        return {
            isTable: true,
            lastNameFirst: b === undefined ? undefined : isHeading(header[b]!, FIRST_NAME),
            // A line with one field may be a name without its other fields: kept, to be seen in the preview.
            rows: others.map((row) => {
                if (row.length === 1) return row;
                if (b !== undefined) return [row[a] ?? '', row[b] ?? ''];
                return isHeading(header[a]!, FIRST_NAME) ? [row[a] ?? '', ''] : [row[a] ?? ''];
            }),
            leftOut: [
                ...lines.slice(0, title),
                ...others.flatMap((row) =>
                    row.length > 1 ? row.filter((field, i) => i !== a && i !== b && !(i === 0 && isNumber(field))) : [],
                ),
            ],
        };
    }
    const heading =
        rows.length > 1
            ? rows.findIndex((row) => isHeading(row.join(' '), `(?:(?:${OTHER} )*${NAME}(?: ${OTHER})*)(?: ${NAME})*`))
            : -1;
    const title = titleLines(heading, lines);
    let names = rows.filter((_, i) => i !== heading && i >= title);
    const filled = names.filter((row) => row[0]);
    // "6 A" is a class. So is a number that comes back.
    const numbers = filled
        .filter(([first, ...others]) => isNumber(first!) && /\p{L}{2}/u.test(others.join(' ')))
        .map(([first]) => first);
    const isNumbered =
        numbers.length > 1 && numbers.length * 2 >= filled.length && new Set(numbers).size === numbers.length;
    if (isNumbered) {
        names = names.map((row) => (row.length > 1 && (!row[0] || isNumber(row[0])) ? row.slice(1) : row));
    }
    const isTable = delimiter === '\t' || hasOtherColumns(names);
    const others = isTable && delimiter !== ' ' ? names.flatMap((row) => row.slice(2)) : [];
    return {
        isTable,
        lastNameFirst: undefined,
        rows: names,
        leftOut: [...lines.slice(0, title), ...others],
    };
}

/** What `splitNames` leaves out, to show it before importing: the title and the other columns. */
export function leftOutFields(lines: string[], delimiter: string): string[] {
    return [...new Set(readList(lines, delimiter).leftOut.filter(Boolean))];
}

/** The names on a line that isn't from a table: one, or several as in "Anna, Paul, Joan". */
function namesOnLine(line: string): [string, string][] {
    const fields = line.split(line.includes(';') ? ';' : ',');
    const names = fields.map(withoutMarker).filter(Boolean);
    // "DOE, Anna; ROE, Joan"
    if (names.length > 1 && names.every((name) => name.includes(','))) {
        return names.map((name) => splitNameLine(name, ','));
    }
    if (names.length <= 2) return [[names[0] ?? '', names[1] ?? '']];
    // "Léa; Tom; Hugo, Jean"
    return names.flatMap((name) => name.split(',')).map((name) => splitNameLine(name, ' '));
}

/** The [first field, second field] of each name in a pasted list. */
export function splitNames(lines: string[], delimiter: string): [string, string][] {
    const { rows, isTable } = readList(lines, delimiter);
    const isOneColumn = rows.every((row) => row.length === 1);
    return rows.flatMap((row): [string, string][] => {
        if (delimiter === ' ') return [splitNameLine(row.join(' '), ' ')];
        if (!isTable) return namesOnLine(row.join(delimiter));
        const [first = '', second = ''] = row;
        // "Alice MARTIN" in one column. Next to a second column, it's a first or last name in two words.
        return [isOneColumn ? splitNameLine(first, ' ') : [first, second]];
    });
}

/**
 * Whether the last name comes first: as the headings say, or when most lines read like "MARTIN Alice", an ALL-CAPS
 * first field followed by one that isn't. School exports commonly write the surname first in capitals.
 */
export function detectLastNameFirst(lines: string[], delimiter: string): boolean {
    const { lastNameFirst } = readList(lines, delimiter);
    if (lastNameFirst !== undefined) return lastNameFirst;
    const pairs = splitNames(lines, delimiter).filter(([a, b]) => a && b);
    // Names typed by hand: one alone says nothing, and neither do "J. Martin", "JP Martin" or "ULIS 1".
    const isTyped = delimiter === ' ';
    if (isTyped && pairs.length < 2) return false;
    const votes = pairs.filter(
        ([a, b]) => isAllCaps(a) && !isAllCaps(b) && (!isTyped || (/\p{L}{3}/u.test(a) && /\p{L}{2}/u.test(b))),
    ).length;
    return pairs.length > 0 && votes > pairs.length / 2;
}

export interface ImportedName {
    first_name: string;
    last_name: string;
    display_name: string;
}

/**
 * The names a list gives. Without a separator they stay as typed ("Marie Lou" may be a first name), unless the last name
 * comes first: only then does a space have to tell the two apart.
 */
export function importedNames(
    lines: string[],
    delimiter: string,
    lastNameFirst: boolean,
    uppercaseLastNames: boolean,
): ImportedName[] {
    return splitNames(lines, delimiter)
        .map(([first, last]) => {
            if (delimiter === ' ' && !lastNameFirst) {
                return { first_name: '', last_name: '', display_name: `${first} ${last}`.trim() };
            }
            if (lastNameFirst && last) [first, last] = [last, first];
            // Like signup does: the first name with a capital, the last name in capitals unless the app turned that off.
            const niceFirst = first.charAt(0).toUpperCase() + first.slice(1);
            const niceLast = uppercaseLastNames ? last.toUpperCase() : last;
            const display_name = [niceFirst, niceLast].filter(Boolean).join(' ');
            return { first_name: niceFirst, last_name: niceLast, display_name };
        })
        .filter((name) => name.display_name);
}

/** The separator most lines hold. When two are as common, a comma may well be inside the fields. */
export function detectDelimiter(lines: string[]): '\t' | ';' | ',' | ' ' {
    const count = (delimiter: string) => lines.filter((line) => line.includes(delimiter)).length;
    const best = (['\t', ';', ','] as const).reduce((a, b) => (count(b) > count(a) ? b : a));
    return count(best) ? best : ' ';
}

/** Two names are the same whatever their case or the spaces around, like the server compares them. */
export const nameKey = (name: string) => name.trim().toLowerCase();

/** Why each name of a list won't be added: already in the group, or earlier in the list. */
export function duplicateNames(names: string[], existing: string[]): ('existing' | 'repeated' | null)[] {
    const inGroup = new Set(existing.map(nameKey));
    const seen = new Set<string>();
    return names.map((name) => {
        const key = nameKey(name);
        if (inGroup.has(key)) return 'existing';
        if (seen.has(key)) return 'repeated';
        seen.add(key);
        return null;
    });
}
