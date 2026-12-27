// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

/** What a managed account needs to sign in without its group's link: `<account id>-<code>`, eg "4821-K7P2M9A". */
export interface FullCode {
    id: number;
    code: string;
}

export const writeFullCode = ({ id, code }: FullCode) => `${id}-${code}`;

const readId = (text: string) => Number(text.replace(/o/gi, '0').replace(/[il]/gi, '1'));

/** Read a typed full code: any case, any dash or a space between the two parts, O, I and L as digits in the id. */
export function readFullCode(text: string): FullCode | null {
    const match = /^([\dOIL]{1,9})(?:\s*[-‐-―−]\s*|\s+)(.*[a-z\d].*)$/i.exec(text.trim());
    if (!match?.[1] || !match[2]) return null;
    const id = readId(match[1]);
    // The API reads the code itself the same way (case, spaces, look-alikes).
    return id ? { id, code: match[2] } : null;
}

export const withoutSeparators = (text: string) => text.replace(/[\s\-‐-―−]/g, '');

// Codes issued now, and before v6.22.
export const CODE_LENGTHS = [7, 5] as const;

/**
 * The full codes a text without a dash between the two parts can be: "4821K7P2M9A". Often one. Two when the code could be
 * an older, shorter one: only the server can tell.
 */
export function readUndashedCode(text: string): FullCode[] {
    const typed = withoutSeparators(text);
    return CODE_LENGTHS.flatMap((length) => {
        const [id, code] = [typed.slice(0, -length), typed.slice(-length)];
        return /^[\dOIL]{1,9}$/i.test(id) && readId(id) && /^[a-z\d]+$/i.test(code) ? [{ id: readId(id), code }] : [];
    });
}
