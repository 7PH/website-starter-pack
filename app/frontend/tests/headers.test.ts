// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import { describe, expect, it } from 'vitest';
import { pickHeader } from '~/utils/headers';

describe('pickHeader', () => {
    const headers = { 'x-client-ip': '203.0.113.9', cookie: 'secret' };

    it('finds the header whatever the case of its name, and passes nothing else on', () => {
        expect(pickHeader(headers, 'X-Client-IP')).toEqual({ 'X-Client-IP': '203.0.113.9' });
    });

    it('sends nothing without a configured name or a value', () => {
        expect(pickHeader(headers, '')).toEqual({});
        expect(pickHeader({}, 'X-Client-IP')).toEqual({});
    });
});
