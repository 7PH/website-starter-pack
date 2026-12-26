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

// "1. ", "2) ", "- ", "• " before a name
const withoutMarker = (text: string) => text.replace(/^\s*(?:\d+\s*[.)-](?=\s|\p{L})|[-–—•*·▪])\s*/u, '').trim();
const isNumber = (field: string) => /^\d+[.)]?$/.test(field);

const plain = (field: string) =>
    field
        .normalize('NFD')
        .replace(/\p{M}/gu, '')
        .toLowerCase()
        .replace(/[^a-z]+/g, ' ')
        .trim();
const isNumberHeading = (field: string) => /^(n|no|num|numero|number|id)$/.test(plain(field));
const isFirstNameHeading = (field: string) => /^(prenoms?|prenom s|first ?names?|given names?)$/.test(plain(field));
const isNameHeading = (field: string) =>
    isFirstNameHeading(field) ||
    /^(prenoms? (et )?noms?|noms?|nom (s|complet|usuel|(et )?prenoms?|de famille|d usage|de l eleve)|names?|(last|full|family) ?names?|surnames?|eleves?|students?)$/.test(
        plain(field),
    );
const isHeading = (field: string) =>
    isNameHeading(field) || /^(classes?|class|groupe?|sexe|sex|gender|genre|e ?mail)$/.test(plain(field));

/** The fields of each line of a pasted list, without what isn't a name: list markers, a column of numbers, headings. */
function readList(lines: string[], delimiter: string) {
    let rows = lines.map((line) => {
        const text = withoutMarker(line);
        // One line may use the other separator, or both: "Léa; Tom; Hugo, Jean"
        const separator = delimiter === ',' || delimiter === ';' ? (text.includes(';') ? ';' : ',') : delimiter;
        return text.split(separator === ' ' ? /\s+/ : separator).map((field) => field.trim());
    });
    const hasNumberHeading = ([first = '', second = '']: string[]) => isNumberHeading(first) && isNameHeading(second);
    const columns = rows.filter((row) => row.length > 1);
    const isNumbered =
        rows.some(hasNumberHeading) || columns.filter((row) => isNumber(row[0]!)).length * 2 >= columns.length;
    rows = rows.map((row) => {
        const isNumberFirst = isNumbered && row.length > 1 && (!row[0] || isNumber(row[0]));
        return isNumberFirst || hasNumberHeading(row) ? row.slice(1) : row;
    });
    const isHeader = (row: string[]) => isNameHeading(row[0]!) && (row.length === 1 || isHeading(row[1]!));
    const header = rows.length > 1 ? rows.find(isHeader) : undefined;
    if (header) rows = rows.filter((row) => !isHeader(row));
    const isTable = delimiter === '\t' || (header?.length ?? 0) > 1 || hasOtherColumns(rows);
    return { rows, header, isTable };
}

/** What `splitNames` leaves out of a list read as columns, to show it before importing. */
export function leftOutFields(lines: string[], delimiter: string): string[] {
    const { rows, isTable } = readList(lines, delimiter);
    if (delimiter === ' ' || !isTable) return [];
    return [...new Set(rows.flatMap((row) => row.slice(2)).filter(Boolean))];
}

/**
 * The [first field, second field] of each name in a pasted list. A line with three names or more, as in
 * "Anna, Paul, Joan", gives them all.
 */
export function splitNames(lines: string[], delimiter: string): [string, string][] {
    const { rows, isTable } = readList(lines, delimiter);
    return rows.flatMap((row): [string, string][] => {
        if (delimiter === ' ') return [splitNameLine(row.join(' '), ' ')];
        if (isTable) return [[row[0] ?? '', row[1] ?? '']];
        const names = row.filter(Boolean).map(withoutMarker);
        const withComma = names.filter((name) => name.includes(','));
        if (names.length <= 2 && !withComma.length) return [[names[0] ?? '', names[1] ?? '']];
        // "DOE, Anna; ROE, Joan"
        if (withComma.length === names.length) return names.map((name) => splitNameLine(name, ','));
        return names.flatMap((name) => name.split(',')).map((name) => splitNameLine(name, ' '));
    });
}

/**
 * Whether the last name comes first: as the headings say, or when most lines read like "MARTIN Alice", an ALL-CAPS
 * first field followed by one that isn't. School exports commonly write the surname first in capitals.
 */
export function detectLastNameFirst(lines: string[], delimiter: string): boolean {
    const [first = '', second = ''] = readList(lines, delimiter).header ?? [];
    if (isFirstNameHeading(first) !== isFirstNameHeading(second)) return isFirstNameHeading(second);
    const pairs = splitNames(lines, delimiter).filter(([a, b]) => a && b);
    const votes = pairs.filter(([a, b]) => isAllCaps(a) && !isAllCaps(b)).length;
    return pairs.length > 0 && votes > pairs.length / 2;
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
