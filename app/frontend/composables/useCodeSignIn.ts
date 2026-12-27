// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

/** Sign-in form shared by `/c` (full code) and `/c/[token]` (name, then code). */
export function useCodeSignIn() {
    const { t } = useI18n();
    const auth = useAuth();
    const router = useRouter();
    const accessCode = useAccessCode();
    const { showError } = useToastHelpers();

    const code = ref('');
    // Inline under the field: a corner toast fades before anyone reads it, and the backend detail is English.
    const codeError = ref('');
    const isSigningIn = ref(false);
    // sync: a check made right after setting the code keeps its error.
    watch(code, () => (codeError.value = ''), { flush: 'sync' });

    // Signing in here replaces the session in every tab. An owner or admin opening their own group's link must be asked
    // first, or they're silently switched to a managed account. Managed accounts switching between themselves need no warning.
    const switchConfirmed = ref(false);
    const replacesAccount = computed(
        () => auth.isLoggedIn && auth.user?.managed_account_group_id == null && !switchConfirmed.value,
    );

    /** Tries each reading of what was typed until one signs in. */
    async function signIn(readings: FullCode[]) {
        codeError.value = '';
        isSigningIn.value = true;
        try {
            const failure = await tryEach(readings);
            if (failure) showFailure(failure);
            else await router.push('/');
        } finally {
            isSigningIn.value = false;
        }
    }

    /** Why none worked, or nothing. */
    async function tryEach(readings: FullCode[]): Promise<unknown> {
        let failure: unknown;
        for (const { id, code: secret } of readings) {
            try {
                await accessCode.signInWithCode({ managedAccountId: id, code: secret.trim() });
                return;
            } catch (error) {
                const status = getErrorStatus(error);
                // Having to wait says more than a wrong code.
                if (!failure || status !== 401) failure = error;
                if (status !== 401 && status !== 429) break;
            }
        }
        return failure;
    }

    function showFailure(error: unknown) {
        const status = getErrorStatus(error);
        const wait = getRetryAfter(error);
        if (status === 401) codeError.value = t('core.managed_accounts.signInFailed');
        else if (status !== 429) showError(error, 'core.managed_accounts.signInFailed');
        else if (wait) codeError.value = t('core.managed_accounts.tryAgainIn', { wait: formatWait(wait) });
        else codeError.value = t('core.errors.tooManyRequests');
    }

    return { code, codeError, isSigningIn, replacesAccount, switchConfirmed, signIn };
}
