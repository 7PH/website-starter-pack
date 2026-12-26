// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

/** A copy to edit in a form. Fields may change nested values in place, so it shares none with the loaded data. */
export const copyCustomData = <T extends object>(data: T | null | undefined): T =>
    JSON.parse(JSON.stringify(data ?? {}));

/** The fields edited since loading. Sending the others would put old values back over what was saved elsewhere since. */
export function changedCustomData<T extends object>(edited: T, loaded: T | null | undefined): Partial<T> {
    return Object.fromEntries(
        Object.entries(edited).filter(
            ([key, value]) => JSON.stringify(value) !== JSON.stringify(loaded?.[key as keyof T]),
        ),
    ) as Partial<T>;
}
