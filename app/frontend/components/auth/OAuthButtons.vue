<script setup lang="ts">
// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.
import { safeRedirect } from '~/utils/redirect';
/**
 * OAuth sign-in buttons component.
 * Displays social login options when OAuth is enabled.
 */

const { t } = useI18n();
const oauth = useOAuth();
const route = useRoute();

// Check if OAuth is enabled
const oauthEnabled = ref(false);
const isLoading = ref(false);

onMounted(async () => {
    oauthEnabled.value = await oauth.isGoogleOAuthEnabled();
});

async function handleGoogleClick() {
    isLoading.value = true;
    // The login page carries its target in ?redirect; anywhere else (the auth modal) comes back to this page.
    const redirect = route.query.redirect ?? (route.path === '/login' ? '/' : route.fullPath);
    await oauth.startGoogleOAuth(safeRedirect(redirect));
    // Note: If OAuth starts successfully, user will be redirected away
    // If there's an error, isLoading will remain true briefly before error shows
    isLoading.value = false;
}
</script>

<template>
    <div v-if="oauthEnabled" class="flex flex-col gap-3">
        <UButton
            color="neutral"
            variant="outline"
            block
            :loading="isLoading"
            :disabled="isLoading"
            class="oauth-button"
            @click="handleGoogleClick"
        >
            <template #leading>
                <svg class="w-5 h-5" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
                    <path
                        d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                        fill="#4285F4"
                    />
                    <path
                        d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                        fill="#34A853"
                    />
                    <path
                        d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
                        fill="#FBBC05"
                    />
                    <path
                        d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
                        fill="#EA4335"
                    />
                </svg>
            </template>
            {{ t('core.oauth.continueWithGoogle') }}
        </UButton>

        <!-- Divider -->
        <div class="relative my-2">
            <div class="absolute inset-0 flex items-center">
                <div class="w-full border-t border-gray-200 dark:border-gray-700" />
            </div>
            <div class="relative flex justify-center text-sm">
                <span class="px-3 bg-white dark:bg-gray-900 text-gray-500 dark:text-gray-400">
                    {{ t('core.oauth.or') }}
                </span>
            </div>
        </div>
    </div>
</template>
