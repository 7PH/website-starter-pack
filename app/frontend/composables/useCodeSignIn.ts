// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

/** Sign-in form shared by `/c` (full code) and `/c/[token]` (name, then code). */
export function useCodeSignIn() {
    const { t } = useI18n();
    const auth = useAuth();
    const router = useRouter();
    const accessCode = useAccessCode();
    const { showError } = useToastHelpers();

    const code = ref('');
    // Inline under the field: a corner toast fades before a pupil reads it, and the backend detail is English.
    const codeError = ref('');
    const isSigningIn = ref(false);
    watch(code, () => (codeError.value = ''));

    // Signing in here replaces the session in every tab. An owner or admin opening their own group's link must be asked
    // first, or they're silently switched to a managed account. Managed accounts switching between themselves need no warning.
    const switchConfirmed = ref(false);
    const replacesAccount = computed(
        () => auth.isLoggedIn && auth.user?.managed_account_group_id == null && !switchConfirmed.value,
    );
    // Personal link waiting for that answer. Its code stays in the address bar until then, so a reload keeps it.
    let pendingLink: FullCode | null = null;

    async function confirmSwitch() {
        switchConfirmed.value = true;
        if (pendingLink) await openPersonalLink(pendingLink);
    }

    /** Sign in with the code of a personal link, once it's out of the address bar and history. */
    async function openPersonalLink(link: FullCode) {
        if (replacesAccount.value) {
            pendingLink = link;
            return;
        }
        pendingLink = null;
        // Not history.replaceState: the router keeps the address it knows and writes it back when leaving the page.
        await router.replace({ hash: '' });
        await signIn(link);
    }

    async function signIn({ id, code: secret }: FullCode) {
        codeError.value = '';
        isSigningIn.value = true;
        try {
            await accessCode.signInWithCode({ managedAccountId: id, code: secret.trim() });
            await router.push('/');
        } catch (error) {
            const status = getErrorStatus(error);
            const wait = getRetryAfter(error);
            if (status === 401) codeError.value = t('core.managed_accounts.signInFailed');
            else if (status !== 429) showError(error, 'core.managed_accounts.signInFailed');
            else if (wait) codeError.value = t('core.managed_accounts.tryAgainIn', { wait: formatWait(wait) });
            else codeError.value = t('core.errors.tooManyRequests');
        } finally {
            isSigningIn.value = false;
        }
    }

    return { code, codeError, isSigningIn, replacesAccount, confirmSwitch, openPersonalLink, signIn };
}
