<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->
<script setup lang="ts">
/**
 * Password reset page.
 * Reads token from URL fragment (#token) and opens reset modal.
 */

const modal = useModalStore();
const route = useRoute();
const router = useRouter();
const { t } = useI18n();

const status = ref<'loading' | 'closed' | 'no-token'>('loading');

// Read each time: opening a newer link in this tab only changes the hash, the page stays mounted.
const getToken = () => window.location.hash.substring(1);

async function openAuthModal(initialMode: 'reset-password' | 'forgot-password') {
    const success = await modal.open<boolean>('auth', { initialMode, resetToken: getToken() });
    if (success) {
        router.push('/');
    } else if (getToken()) {
        status.value = 'closed';
    }
}

onMounted(() => {
    if (getToken()) {
        openAuthModal('reset-password');
    } else {
        status.value = 'no-token';
    }
});
// Another link opened in the same tab only changes the hash. Closed first, so the window starts over with the new token.
watch(
    () => route.hash,
    async () => {
        if (!getToken()) return;
        modal.close('auth');
        await nextTick();
        openAuthModal('reset-password');
    },
);
</script>

<template>
    <div class="min-h-screen flex items-center justify-center p-4">
        <!-- The modal renders over this -->
        <p v-if="status === 'loading'" class="text-gray-600 dark:text-gray-400">{{ t('core.common.loading') }}</p>

        <UCard v-else class="max-w-md w-full text-center">
            <div v-if="status === 'no-token'" class="py-8">
                <UIcon name="i-lucide-x-circle" class="text-5xl text-red-500" />
                <h2 class="mt-4 text-xl font-semibold">{{ t('core.auth.invalidResetLink') }}</h2>
                <p class="mt-2 text-gray-600 dark:text-gray-400">{{ t('core.auth.invalidResetLinkDescription') }}</p>
                <div class="mt-4 flex flex-wrap justify-center gap-2">
                    <UButton :label="t('core.auth.requestNewLink')" @click="openAuthModal('forgot-password')" />
                    <UButton :label="t('core.common.goToHome')" color="neutral" variant="outline" to="/" />
                </div>
            </div>

            <div v-else class="py-8">
                <UIcon name="i-lucide-key-round" class="text-5xl text-gray-400" />
                <h2 class="mt-4 text-xl font-semibold">{{ t('core.auth.passwordNotChanged') }}</h2>
                <p class="mt-2 text-gray-600 dark:text-gray-400">{{ t('core.auth.passwordNotChangedDescription') }}</p>
                <div class="mt-4 flex flex-wrap justify-center gap-2">
                    <UButton :label="t('core.auth.resetPassword')" @click="openAuthModal('reset-password')" />
                    <UButton
                        :label="t('core.auth.requestNewLink')"
                        color="neutral"
                        variant="outline"
                        @click="openAuthModal('forgot-password')"
                    />
                </div>
            </div>
        </UCard>
    </div>
</template>
