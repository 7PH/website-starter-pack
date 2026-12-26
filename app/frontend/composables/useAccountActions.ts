// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

/**
 * Composable for account actions (auth + user operations).
 * Combines authentication flows and user profile management.
 * Handles UI concerns: toasts, store updates, error handling.
 */

import * as authApi from '~/utils/api/auth';
import * as usersApi from '~/utils/api/users';

export function useAccountActions() {
    const auth = useAuth();
    const { t } = useI18n();
    const { showSuccess, showError } = useToastHelpers();
    const { trackEvent } = useAnalytics();

    // Rate limiting is generic across endpoints, so its message doesn't need a per-call key.
    const backendConfig = useBackendConfig();
    const DEFAULT_STATUS_KEYS: Record<number, string> = { 429: 'core.errors.tooManyRequests' };

    /**
     * Run an API call, toast success, return true on success.
     * Errors are toasted, or handed to `onError` so a form can show them in place.
     */
    async function withToast<T>(
        op: () => Promise<T>,
        successKey: string,
        errorKey = 'core.errors.generic',
        onSuccess?: (result: T) => void,
        // Status -> i18n key, for codes with one unambiguous cause on that endpoint.
        statusKeys?: Record<number, string>,
        onError?: (message: string, status?: number) => void,
    ): Promise<boolean> {
        try {
            const result = await op();
            // An empty key lets onSuccess show its own message.
            if (successKey) showSuccess(t(successKey));
            onSuccess?.(result);
            return true;
        } catch (error) {
            const status = getErrorStatus(error) ?? 0;
            const mapped = { ...DEFAULT_STATUS_KEYS, ...statusKeys }[status];
            const wait = status === 429 ? getRetryAfter(error) : undefined;
            const waitText = wait ? formatWait(wait) : '';
            // A call's own 429 key beats the generic "try again in", and gets the wait too.
            const message =
                statusKeys?.[status] || !wait
                    ? mapped && t(mapped, { wait: waitText })
                    : t('core.errors.tryAgainIn', { wait: waitText });
            if (onError) {
                onError(message || getErrorMessage(error, t(errorKey)), getErrorStatus(error));
            } else if (message) {
                showError(new Error(message), mapped ?? errorKey);
            } else {
                showError(error, errorKey);
            }
            return false;
        }
    }

    // ============================================
    // Auth Actions (from useAuthActions)
    // ============================================

    /**
     * Login with an identifier (email, or username when usernames are enabled).
     * Pass `onError` to show the failure in the form instead of a toast.
     */
    async function login(
        identifier: string,
        password: string,
        onError?: (message: string, status?: number) => void,
    ): Promise<boolean> {
        const usernamesEnabled = useBackendConfig().config?.usernames_enabled === true;
        const invalidKey = usernamesEnabled ? 'core.auth.invalidCredentialsUsername' : 'core.auth.invalidCredentials';
        return withToast(
            () => usersApi.login(identifier, password),
            'core.auth.loginSuccess',
            invalidKey,
            (data) => auth.saveUserToken(data),
            // The server's detail would otherwise win over the fallback key and
            // reach the user in English.
            { 401: invalidKey },
            onError,
        );
    }

    /**
     * Register a new user.
     * Pass `onError` to show the failure in the form instead of a toast.
     */
    async function signup(
        email: string,
        password: string,
        firstName: string,
        lastName: string,
        customData?: UserCustomData,
        username?: string,
        onError?: (message: string, status?: number) => void,
    ): Promise<boolean> {
        return withToast(
            () =>
                usersApi.signup({
                    email,
                    password,
                    // Empty when the app collects no names; the API rejects empty strings.
                    first_name: firstName || undefined,
                    last_name: lastName || undefined,
                    custom_data: customData,
                    ...(username ? { username } : {}),
                }),
            'core.auth.registerSuccess',
            'core.errors.generic',
            (response) => {
                auth.saveUserToken(response);
                trackEvent('signup', { method: 'password' });
                // Fire and forget: the account exists either way, and the user can resend from their account.
                // No mail service: nothing would be sent, so don't claim it was.
                if (backendConfig.config?.email_enabled !== false) sendVerificationEmail();
            },
            // A 409 here is either field, and the response can't say which, so the
            // message names both. Without usernames it can only be the email.
            { 409: username ? 'core.auth.signupConflict' : 'core.auth.emailTaken' },
            onError,
        );
    }

    /**
     * Request password reset email.
     * Only fails on errors that say nothing about the address (network, rate limit, server):
     * any other one shows success, to prevent email enumeration.
     * Pass `onError` to show the failure in the form instead of a toast.
     */
    async function requestPasswordReset(
        email: string,
        onError?: (message: string, status?: number) => void,
    ): Promise<boolean> {
        return withToast(
            async () => {
                try {
                    await authApi.requestPasswordReset(email);
                } catch (error) {
                    const status = getErrorStatus(error);
                    if (status === 429) throw error;
                    if (!status || status >= 500) throw new Error(t('core.auth.passwordResetRequestFailed'));
                }
            },
            '',
            'core.errors.generic',
            () => showSuccess(t('core.auth.passwordResetSent'), t('core.auth.passwordResetSentDescription')),
            undefined,
            onError,
        );
    }

    /**
     * Reset password with token from email link.
     * Pass `onError` to show the failure in the form instead of a toast.
     */
    async function resetPassword(
        token: string,
        password: string,
        onError?: (message: string, status?: number) => void,
    ): Promise<boolean> {
        return withToast(
            () => authApi.resetPassword(token, password),
            'core.auth.passwordResetSuccess',
            'core.errors.generic',
            // The reset ended this account's sessions: logs out if that includes the current one.
            () => auth.refreshToken(),
            // 404: the account was deleted since.
            { 400: 'core.auth.invalidResetLinkDescription', 404: 'core.auth.invalidResetLinkDescription' },
            onError,
        );
    }

    /**
     * Send (or resend) the email verification to the current user.
     */
    async function sendVerificationEmail(): Promise<boolean> {
        return withToast(
            () => authApi.sendVerificationEmail(),
            '',
            'core.errors.generic',
            () => showSuccess(t('core.auth.verificationEmailSentTo', { email: auth.user?.email ?? '' })),
            // Sign-up already sent one and started the cooldown.
            { 400: 'core.account.email.alreadyVerified', 429: 'core.auth.verificationAlreadySent' },
        );
    }

    /**
     * Verify email with token from email link.
     */
    async function verifyEmail(token: string): Promise<boolean> {
        // Refresh so pages gated on a confirmed email (invitations) see it right away.
        return withToast(
            () => authApi.verifyEmail(token),
            'core.auth.emailVerified',
            'core.errors.generic',
            () => auth.refreshToken(),
        );
    }

    /**
     * Confirm email change with token from email link.
     */
    async function confirmEmailChange(token: string): Promise<boolean> {
        return withToast(() => authApi.confirmEmailChange(token), 'core.account.email.changeSuccess');
    }

    /**
     * Logout and clear session. `redirectTo` keeps the user where they are on a public page.
     */
    function logout(redirectTo: string = '/'): void {
        auth.logout();
        showSuccess(t('core.auth.logoutSuccess'));
        navigateTo(redirectTo);
    }

    // ============================================
    // User Actions (from useUserActions)
    // ============================================

    /**
     * Update user profile (first name, last name, optional custom_data).
     */
    async function updateProfile(
        firstName: string,
        lastName: string,
        customData?: Partial<UserCustomData>,
        username?: string,
    ): Promise<boolean> {
        return withToast(
            () =>
                usersApi.updateProfile({
                    first_name: firstName || undefined,
                    last_name: lastName || undefined,
                    custom_data: customData,
                    ...(username ? { username } : {}),
                }),
            'core.account.profileSaved',
            'core.errors.generic',
            (updated) => auth.updateUser(updated),
            // The only 409 here is a taken handle; email changes use another route.
            { 409: 'core.auth.usernameTaken' },
        );
    }

    /**
     * Request email change. Sends confirmation email to the new address.
     */
    async function requestEmailChange(newEmail: string, password: string): Promise<boolean> {
        return withToast(
            () => usersApi.requestEmailChange({ new_email: newEmail, password }),
            'core.account.email.verificationSent',
        );
    }

    /**
     * Change password.
     */
    async function changePassword(oldPassword: string, newPassword: string): Promise<boolean> {
        return withToast(
            () => usersApi.changePassword({ old_password: oldPassword, new_password: newPassword }),
            'core.account.password.changeSuccess',
            'core.errors.generic',
            (token) => auth.saveUserToken(token),
            { 401: 'core.account.password.wrongCurrent' },
        );
    }

    return {
        // Auth actions
        login,
        signup,
        requestPasswordReset,
        resetPassword,
        sendVerificationEmail,
        verifyEmail,
        confirmEmailChange,
        logout,

        // User actions
        updateProfile,
        requestEmailChange,
        changePassword,
    };
}
