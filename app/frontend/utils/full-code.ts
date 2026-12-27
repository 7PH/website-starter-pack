// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

/** What a managed account needs to sign in without its group's link: `<account id>-<code>`, eg "4821-K7P2M9A". */
export interface FullCode {
    id: number;
    code: string;
}

export const writeFullCode = ({ id, code }: FullCode) => `${id}-${code}`;

// Codes issued now, and before v6.22.
const LENGTH = 7;
const OLD_LENGTH = 5;

const withoutSeparators = (text: string) => text.replace(/[\s-]/g, '');

/** O, I and L are read as digits in the id. The API reads the code itself the same way (case, spaces, look-alikes). */
function fullCode(id: string, code: string): FullCode[] {
    const number = /^[\dOIL]{1,9}$/i.test(id) ? Number(id.replace(/o/gi, '0').replace(/[il]/gi, '1')) : 0;
    return number && /[a-z\d]/i.test(code) ? [{ id: number, code }] : [];
}

/**
 * What a typed text can mean, the likeliest first. Often one reading. Without a dash there can be several, as the id has
 * no fixed length: only the server can tell.
 *
 * With `pickedId`, the text can also be the code alone of that account.
 */
export function readCodes(text: string, pickedId?: number): FullCode[] {
    const typed = text.trim().replace(/[‐-―−]/g, '-');
    const joined = withoutSeparators(typed);
    const own = pickedId ? [{ id: pickedId, code: typed }] : [];

    const [, id = '', separator = '', code = ''] = /^([^\s-]+)([\s-]+)(.*)$/.exec(typed) ?? [];
    const separated = fullCode(id, code);
    const codeLength = withoutSeparators(code).length;
    // "28-9ZZ" for a picked account is an old code with a dash in it.
    if (separated.length && separator.includes('-') && (!pickedId || codeLength >= OLD_LENGTH)) return separated;
    if (pickedId && joined.length <= LENGTH) return own;
    if (separated.length && [LENGTH, OLD_LENGTH].includes(codeLength)) return separated;

    // Not when it's short enough to be a code without its id.
    const cut = (length: number) =>
        joined.length > LENGTH ? fullCode(joined.slice(0, -length), joined.slice(-length)) : [];
    const readings = [...cut(LENGTH), ...cut(OLD_LENGTH), ...separated];
    // Twice the same account would count one typo as two failures.
    return readings.some((reading) => reading.id === pickedId) ? readings : [...readings, ...own];
}
