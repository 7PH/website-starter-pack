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

/**
 * The [first field, second field] of each name in a pasted list. A line with three names or more, as in
 * "Anna, Paul, Joan", gives them all. In an export with more columns ("MARTIN;Alice;5B"), only the first two are the name.
 */
export function splitNames(lines: string[], delimiter: string): [string, string][] {
    const rows = lines.map((line) => line.split(delimiter).map((field) => field.trim()));
    // A class, a date or an email after two names. Checked on the whole list, so the header line is read the same way.
    const hasColumns = rows.some(
        ([a = '', b = '', ...others]) => !/\d/.test(a + b) && others.some((field) => /[\d@]/.test(field)),
    );
    return lines.flatMap((line, i) => {
        const names = rows[i]!.filter(Boolean);
        const severalNames = (delimiter === ',' || delimiter === ';') && !hasColumns && names.length > 2;
        return severalNames ? names.map((name) => splitNameLine(name, ' ')) : [splitNameLine(line, delimiter)];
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
