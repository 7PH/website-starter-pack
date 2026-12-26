// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import { defineStore } from 'pinia';

export const STORAGE_TOKEN_KEY = 'user-token';
// Set when an owner uses "open as" on one of their managed accounts. Holds
// the owner's original token so we can restore it on "back to my account".
export const STORAGE_OPEN_AS_PREVIOUS_KEY = 'user-token-before-open-as';

function storedToken(): UserTokenUpdate | null {
    try {
        return JSON.parse(localStorage.getItem(STORAGE_TOKEN_KEY) ?? 'null');
    } catch {
        return null;
    }
}

/** Whose session a token is, and who opened it. Stays the same when the token is refreshed. */
function sessionOf(token: UserTokenUpdate | null): string {
    return [token?.user?.id, token?.token_parsed?.parent_user_id, token?.token_parsed?.real_admin_id].join();
}

/**
 * Authentication store for managing user sessions.
 * Handles token persistence in localStorage and provides auth state.
 */
export const useAuth = defineStore('auth', {
    state: () => ({
        token: null as UserTokenUpdate | null,
    }),
    getters: {
        isLoggedIn(): boolean {
            return !!this.token;
        },

        user(): UserRead | null {
            return this.token ? this.token.user : null;
        },

        isImpersonating(): boolean {
            return this.token?.token_parsed?.real_admin_id != null;
        },

        /**
         * True when the current token came from owner-initiated "open as" on a
         * managed account. The original owner token is stashed in localStorage
         * under STORAGE_OPEN_AS_PREVIOUS_KEY for `stopOpenAs()` to restore.
         * Reads the token, not the stash: the account may since have signed in by itself.
         */
        isOpenAsManagedAccount(): boolean {
            return this.token?.token_parsed?.parent_user_id != null;
        },
    },
    actions: {
        /**
         * Initialize auth state from localStorage on app startup (client-side
         * only). The token is already loaded synchronously via getInitialToken;
         * this just refreshes it to extend the session.
         */
        init(): Promise<void> {
            return this.refreshToken();
        },

        /**
         * Clear the user session and remove token from storage.
         */
        logout(): void {
            if (import.meta.server) {
                return;
            }
            localStorage.removeItem(STORAGE_TOKEN_KEY);
            localStorage.removeItem(STORAGE_OPEN_AS_PREVIOUS_KEY);
            this.token = null;
        },

        /**
         * The server refused our token. Another tab may have stored a newer one
         * (eg after a password change), or an "open as" session may have a stashed
         * owner token: switch to it, and only log out without one.
         */
        dropRefusedToken(): void {
            if (import.meta.server) {
                return;
            }
            const stored = storedToken();
            if (stored && stored.access_token !== this.token?.access_token) {
                this.token = stored;
                return;
            }
            // An "open as" session ending leaves the owner's own one, stashed and still valid
            if (!this.restoreOwner()) this.logout();
        },

        /**
         * Save a new token and update user state.
         * @param token - The authentication token response
         */
        saveUserToken(token: UserTokenUpdate): void {
            this.token = token;
            if (import.meta.server) {
                return;
            }
            localStorage.setItem(STORAGE_TOKEN_KEY, JSON.stringify(token));
            // Any other sign-in ends "open as": whoever it is must not get back to the owner's account
            if (!this.isOpenAsManagedAccount) localStorage.removeItem(STORAGE_OPEN_AS_PREVIOUS_KEY);
        },

        /**
         * Update the user data in the current token without refreshing.
         * Useful after profile updates where we already have the fresh data.
         */
        updateUser(user: UserRead): void {
            if (!this.token) {
                return;
            }
            this.token = {
                ...this.token,
                user,
            };
            if (import.meta.server) {
                return;
            }
            localStorage.setItem(STORAGE_TOKEN_KEY, JSON.stringify(this.token));
        },

        /**
         * Begin owner "open as managed account" by stashing the current owner
         * token, then swapping in the freshly-minted managed-account token.
         */
        startOpenAs(newToken: UserTokenUpdate): void {
            // Already in an "open as" session (eg a double tap): the stash holds the owner, keep it
            if (this.token && !this.isOpenAsManagedAccount && !import.meta.server) {
                localStorage.setItem(STORAGE_OPEN_AS_PREVIOUS_KEY, JSON.stringify(this.token));
            }
            this.saveUserToken(newToken);
        },

        /**
         * Leave "open as" for the owner's session. Without a stash, another tab
         * already left it: follow that tab.
         */
        stopOpenAs(): void {
            if (import.meta.server || !this.isOpenAsManagedAccount) return;
            if (!this.restoreOwner()) this.dropRefusedToken();
        },

        /**
         * Restore the owner token stashed by `startOpenAs`, if there is one and
         * the current session is still the one it was stashed for.
         */
        restoreOwner(): boolean {
            const stashed = localStorage.getItem(STORAGE_OPEN_AS_PREVIOUS_KEY);
            if (!stashed || !this.isOpenAsManagedAccount) return false;
            try {
                this.saveUserToken(JSON.parse(stashed) as UserTokenUpdate);
                return true;
            } catch {
                return false;
            }
        },

        /**
         * Refresh the current token to get updated user data.
         * Useful after actions that change user state (e.g., subscription changes).
         */
        async refreshToken(): Promise<void> {
            if (import.meta.server || !this.token) {
                return;
            }

            const sent = this.token;
            try {
                const apiBase = useRuntimeConfig().public.apiBase;
                const freshToken = await $fetch<UserTokenUpdate>(`${apiBase}/users/me/token`, {
                    method: 'PUT',
                    headers: {
                        Authorization: `Bearer ${sent.access_token}`,
                    },
                });
                // Someone may have signed in or out meanwhile, maybe in another tab: don't put this session back
                if (sessionOf(storedToken()) === sessionOf(sent)) this.saveUserToken(freshToken);
            } catch (error) {
                // Only a 401 means the token is dead. Network errors and 5xx must not log out:
                // logout() wipes localStorage, so one blip would force a real re-login.
                const status = (error as { response?: { status?: number } })?.response?.status;
                if (status === 401 && this.token?.access_token === sent.access_token) {
                    this.dropRefusedToken();
                }
            }
        },
    },
});
