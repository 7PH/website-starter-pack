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

const toRows = (lines: string[], delimiter: string) =>
    lines.map((line) => line.split(delimiter).map((field) => field.trim()));

const canHoldSeveralNames = (rows: string[][], delimiter: string) =>
    (delimiter === ',' || delimiter === ';') && !hasOtherColumns(rows);

/** What `splitNames` leaves out of a list read as columns, to show it before importing. */
export function leftOutFields(lines: string[], delimiter: string): string[] {
    const rows = toRows(lines, delimiter);
    if (delimiter === ' ' || canHoldSeveralNames(rows, delimiter)) return [];
    return [...new Set(rows.flatMap((row) => row.slice(2)).filter(Boolean))];
}

/**
 * The [first field, second field] of each name in a pasted list. A line with three names or more, as in
 * "Anna, Paul, Joan", gives them all.
 */
export function splitNames(lines: string[], delimiter: string): [string, string][] {
    const rows = toRows(lines, delimiter);
    const canHoldSeveral = canHoldSeveralNames(rows, delimiter);
    return lines.flatMap((line, i) => {
        const names = rows[i]!.filter(Boolean);
        return canHoldSeveral && names.length > 2
            ? names.map((name) => splitNameLine(name, ' '))
            : [splitNameLine(line, delimiter)];
    });
}

/**
 * True when most lines read like "MARTIN Alice": an ALL-CAPS first field followed by one that isn't.
 * School exports commonly write the surname first in capitals.
 */
export function detectLastNameFirst(lines: string[], delimiter: string): boolean {
    const pairs = splitNames(lines, delimiter).filter(([a, b]) => a && b);
    const votes = pairs.filter(([a, b]) => isAllCaps(a) && !isAllCaps(b)).length;
    return pairs.length > 0 && votes > pairs.length / 2;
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
