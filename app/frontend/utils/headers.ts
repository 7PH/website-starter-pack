// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

/** The one header `name` out of a request's headers (lowercase keys), or nothing when either is missing. */
export function pickHeader(headers: Record<string, string | undefined>, name: string): Record<string, string> {
    const value = headers[name.toLowerCase()];
    return value ? { [name]: value } : {};
}
