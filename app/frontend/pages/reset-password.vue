<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->
<script setup lang="ts">
/**
 * Password reset page.
 * Reads token from URL fragment (#token) and opens reset modal.
 */

const modal = useModalStore();
const router = useRouter();
const { t } = useI18n();

const status = ref<'loading' | 'closed' | 'no-token'>('loading');

async function openResetModal() {
    const token = window.location.hash.substring(1);
    if (!token) {
        status.value = 'no-token';
        return;
    }

    const success = await modal.open<boolean>('auth', {
        initialMode: 'reset-password',
        resetToken: token,
    });

    if (success) {
        router.push('/');
    } else {
        status.value = 'closed';
    }
}

onMounted(openResetModal);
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
                    <UButton :label="t('core.auth.requestNewLink')" to="/login?mode=forgot-password" />
                    <UButton :label="t('core.common.goToHome')" color="neutral" variant="outline" to="/" />
                </div>
            </div>

            <div v-else class="py-8">
                <UIcon name="i-lucide-key-round" class="text-5xl text-gray-400" />
                <h2 class="mt-4 text-xl font-semibold">{{ t('core.auth.passwordNotChanged') }}</h2>
                <p class="mt-2 text-gray-600 dark:text-gray-400">{{ t('core.auth.passwordNotChangedDescription') }}</p>
                <div class="mt-4 flex flex-wrap justify-center gap-2">
                    <UButton :label="t('core.auth.resetPassword')" @click="openResetModal" />
                    <UButton
                        :label="t('core.auth.requestNewLink')"
                        color="neutral"
                        variant="outline"
                        to="/login?mode=forgot-password"
                    />
                </div>
            </div>
        </UCard>
    </div>
</template>
