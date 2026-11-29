// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import { formatWait, getErrorCode, getErrorStatus, getRetryAfter } from '~/utils/errors';

/** The translated message for a failed invite or add-member call, or undefined to fall back to a generic one. */
export function useOrgMemberError() {
    const { t, te } = useI18n();
    const backendConfig = useBackendConfig();

    return (error: unknown, email: string): string | undefined => {
        const wait = getErrorStatus(error) === 429 ? getRetryAfter(error) : undefined;
        if (wait) return t('core.errors.tryAgainIn', { wait: formatWait(wait) });
        const key = `core.organizations.errors.${getErrorCode(error)}`;
        return te(key) ? t(key, { email, max: backendConfig.config?.org_max_members }) : undefined;
    };
}
