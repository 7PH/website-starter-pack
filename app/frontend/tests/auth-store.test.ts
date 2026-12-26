// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { createPinia, setActivePinia } from 'pinia';
import { STORAGE_OPEN_AS_PREVIOUS_KEY, STORAGE_TOKEN_KEY, useAuth } from '~/stores/useAuth';

const token = (accessToken: string, parentUserId: number | null = null) =>
    ({ access_token: accessToken, token_parsed: { parent_user_id: parentUserId } }) as UserTokenUpdate;
const stash = () => localStorage.getItem(STORAGE_OPEN_AS_PREVIOUS_KEY);

beforeEach(() => {
    localStorage.clear();
    setActivePinia(createPinia());
});

describe('dropRefusedToken', () => {
    it('goes back to the owner when an "open as" session is refused', () => {
        const auth = useAuth();
        auth.saveUserToken(token('owner'));
        auth.startOpenAs(token('managed', 1));

        auth.dropRefusedToken();

        expect(auth.token?.access_token).toBe('owner');
        expect(stash()).toBeNull();
    });

    it('logs out when there is nothing to go back to', () => {
        const auth = useAuth();
        auth.saveUserToken(token('user'));

        auth.dropRefusedToken();

        expect(auth.token).toBeNull();
        expect(localStorage.getItem(STORAGE_TOKEN_KEY)).toBeNull();
    });
});

describe('"open as" session', () => {
    function openAs() {
        const auth = useAuth();
        auth.saveUserToken(token('owner'));
        auth.startOpenAs(token('managed', 1));
        return auth;
    }

    it('goes back to the owner, also after a token refresh', () => {
        const auth = openAs();
        auth.saveUserToken(token('managed-refreshed', 1));
        expect(auth.isOpenAsManagedAccount).toBe(true);

        auth.stopOpenAs();

        expect(auth.token?.access_token).toBe('owner');
        expect(auth.isOpenAsManagedAccount).toBe(false);
        expect(stash()).toBeNull();
    });

    it('keeps the owner when a double tap opens a second one', () => {
        const auth = openAs();
        auth.startOpenAs(token('managed-2', 1));

        auth.stopOpenAs();

        expect(auth.token?.access_token).toBe('owner');
    });

    it('forgets the owner once someone signs in', () => {
        const auth = openAs();
        auth.saveUserToken(token('visitor'));
        expect(stash()).toBeNull();
        expect(auth.isOpenAsManagedAccount).toBe(false);

        auth.stopOpenAs();
        expect(auth.token?.access_token).toBe('visitor');
    });

    it('never restores a stash left by an earlier session', () => {
        const auth = openAs();
        auth.token = token('visitor');
        localStorage.setItem(STORAGE_TOKEN_KEY, JSON.stringify(auth.token));

        auth.dropRefusedToken();

        expect(auth.token).toBeNull();
        expect(stash()).toBeNull();
    });

    it('follows a sign-in made in another tab', () => {
        const auth = openAs();
        localStorage.setItem(STORAGE_TOKEN_KEY, JSON.stringify(token('visitor')));
        localStorage.removeItem(STORAGE_OPEN_AS_PREVIOUS_KEY);

        auth.stopOpenAs();

        expect(auth.token?.access_token).toBe('visitor');
    });
});

describe('refreshToken', () => {
    const user = (id: number, accessToken: string) => ({ ...token(accessToken), user: { id } }) as UserTokenUpdate;
    let answers: { resolve: (token: UserTokenUpdate) => void; reject: (error: unknown) => void }[];

    beforeEach(() => {
        answers = [];
        vi.stubGlobal('useRuntimeConfig', () => ({ public: { apiBase: '' } }));
        vi.stubGlobal('$fetch', () => new Promise((resolve, reject) => answers.push({ resolve, reject })));
    });
    afterEach(() => vi.unstubAllGlobals());

    function refreshAsOwner() {
        const auth = useAuth();
        auth.saveUserToken(user(1, 'owner'));
        return { auth, refresh: auth.refreshToken() };
    }

    it('ignores an answer that arrives after someone else signed in', async () => {
        const { auth, refresh } = refreshAsOwner();
        auth.saveUserToken(user(2, 'visitor'));
        answers[0]!.resolve(user(1, 'owner-refreshed'));
        await refresh;
        expect(auth.token?.access_token).toBe('visitor');
    });

    it('does not overwrite a sign-in made in another tab', async () => {
        const { refresh } = refreshAsOwner();
        localStorage.setItem(STORAGE_TOKEN_KEY, JSON.stringify(user(2, 'visitor')));
        answers[0]!.resolve(user(1, 'owner-refreshed'));
        await refresh;
        expect(localStorage.getItem(STORAGE_TOKEN_KEY)).toContain('visitor');
    });

    it('does not bring "open as" back once the same account signed in by itself', async () => {
        const auth = useAuth();
        auth.startOpenAs({ ...user(2, 'opened'), token_parsed: token('', 1).token_parsed });
        const refresh = auth.refreshToken();
        auth.saveUserToken(user(2, 'visitor'));
        answers[0]!.resolve({ ...user(2, 'opened-refreshed'), token_parsed: token('', 1).token_parsed });
        await refresh;
        expect(auth.token?.access_token).toBe('visitor');
    });

    it('does not sign out someone who signed in before the old token was refused', async () => {
        const { auth, refresh } = refreshAsOwner();
        auth.saveUserToken(user(2, 'visitor'));
        answers[0]!.reject({ response: { status: 401 } });
        await refresh;
        expect(auth.token?.access_token).toBe('visitor');
    });

    it('keeps the last answer when two refreshes overlap', async () => {
        const { auth, refresh } = refreshAsOwner();
        const second = auth.refreshToken();
        answers[0]!.resolve(user(1, 'first'));
        await refresh;
        answers[1]!.resolve(user(1, 'second'));
        await second;
        expect(auth.token?.access_token).toBe('second');
    });
});
