// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import { beforeEach, describe, expect, it } from 'vitest';
import { createPinia, setActivePinia } from 'pinia';
import { STORAGE_OPEN_AS_PREVIOUS_KEY, STORAGE_TOKEN_KEY, useAuth } from '~/stores/useAuth';

const token = (accessToken: string) => ({ access_token: accessToken }) as UserTokenUpdate;

describe('dropRefusedToken', () => {
    beforeEach(() => {
        localStorage.clear();
        setActivePinia(createPinia());
    });

    it('goes back to the owner when an "open as" session is refused', () => {
        const auth = useAuth();
        auth.saveUserToken(token('owner'));
        auth.startOpenAs(token('managed'));

        auth.dropRefusedToken();

        expect(auth.token?.access_token).toBe('owner');
        expect(localStorage.getItem(STORAGE_OPEN_AS_PREVIOUS_KEY)).toBeNull();
    });

    it('logs out when there is nothing to go back to', () => {
        const auth = useAuth();
        auth.saveUserToken(token('user'));

        auth.dropRefusedToken();

        expect(auth.token).toBeNull();
        expect(localStorage.getItem(STORAGE_TOKEN_KEY)).toBeNull();
    });
});
