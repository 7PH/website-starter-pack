<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->
<script setup lang="ts">
import { requestAccountDeletion } from '~/utils/api/users';
import { formatWait, getErrorStatus, getRetryAfter } from '~/utils/errors';

const { t } = useI18n();
const auth = useAuth();
const { showSuccess, showErrorWithTitle } = useToastHelpers();

const isModalOpen = ref(false);
const isSending = ref(false);
const confirmButton = useTemplateRef<{ $el: HTMLElement }>('confirmButton');

async function sendDeletionEmail() {
    isSending.value = true;
    try {
        await requestAccountDeletion();
        isModalOpen.value = false;
        showSuccess(t('core.account.privacy.requestModal.sentTitle'), t('core.account.privacy.requestModal.sentBody'));
    } catch (error) {
        // A rate limit says how long to wait; anything else points to support, the way out when the email can't be sent.
        const wait = getErrorStatus(error) === 429 ? getRetryAfter(error) : undefined;
        const message = wait
            ? t('core.errors.tryAgainIn', { wait: formatWait(wait) })
            : t('core.account.privacy.requestModal.failedBody');
        showErrorWithTitle(
            t('core.account.privacy.requestModal.failedTitle'),
            new Error(message),
            'core.account.privacy.requestModal.failedBody',
        );
        isSending.value = false;
        // The loading state disabled the button, which dropped focus.
        await nextTick();
        confirmButton.value?.$el?.focus();
    } finally {
        isSending.value = false;
    }
}
</script>

<template>
    <UCard>
        <template #header>
            <div>
                <h2 class="text-lg font-semibold">{{ t('core.account.privacy.deleteSection.title') }}</h2>
                <p class="text-sm text-gray-500 dark:text-gray-400">
                    {{ t('core.account.privacy.deleteSection.description') }}
                </p>
            </div>
        </template>

        <UAlert
            v-if="auth.user?.has_personal_subscription"
            color="warning"
            variant="subtle"
            icon="i-lucide-credit-card"
            :description="t('core.account.privacy.deleteSection.subscriptionNotice')"
            class="mb-4"
        />

        <div class="flex justify-end">
            <UButton
                color="error"
                variant="solid"
                icon="i-lucide-trash-2"
                :label="t('core.account.privacy.deleteSection.button')"
                @click="isModalOpen = true"
            />
        </div>

        <UModal v-model:open="isModalOpen" :title="t('core.account.privacy.requestModal.title')">
            <template #body>
                <p>{{ t('core.account.privacy.requestModal.body') }}</p>
            </template>
            <template #footer>
                <div class="flex w-full justify-end gap-2">
                    <UButton
                        color="neutral"
                        variant="ghost"
                        :label="t('core.common.cancel')"
                        :disabled="isSending"
                        @click="isModalOpen = false"
                    />
                    <UButton
                        ref="confirmButton"
                        color="error"
                        :label="t('core.account.privacy.requestModal.confirm')"
                        :loading="isSending"
                        @click="sendDeletionEmail"
                    />
                </div>
            </template>
        </UModal>
    </UCard>
</template>
