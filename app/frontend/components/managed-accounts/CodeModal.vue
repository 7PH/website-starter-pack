<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->

<script lang="ts" setup>
import { renderSVG } from 'uqr';

const props = defineProps<{ id: number; name: string; code: string }>();
const isOpen = defineModel<boolean>('open', { required: true });

const { t } = useI18n();
const { showError, showSuccess } = useToastHelpers();

const fullCode = computed(() => writeFullCode(props));
const page = computed(() => (import.meta.client ? `${window.location.origin}/c` : ''));
const link = computed(() => `${page.value}#${fullCode.value}`);
const message = computed(() =>
    t('core.managed_accounts.codeMessage', { name: props.name, link: link.value, code: fullCode.value }),
);
// Drawn here, so the code never reaches another service. Dark on white in both themes, or some phones can't scan it.
const qrCode = computed(() => `data:image/svg+xml,${encodeURIComponent(renderSVG(link.value, { border: 3 }))}`);

const canShare = import.meta.client && 'share' in navigator;

// Not on the close button: a second Enter in the window before this one would close it before the code is read.
function focusWindow(event: Event) {
    event.preventDefault();
    (event.target as HTMLElement).focus();
}

async function share() {
    try {
        await navigator.share({ text: message.value });
    } catch (error) {
        // AbortError: the share menu was closed.
        if ((error as Error).name !== 'AbortError') showError(error, 'core.managed_accounts.codeShareFailed');
    }
}

async function copy() {
    try {
        await navigator.clipboard.writeText(message.value);
        showSuccess(t('core.managed_accounts.codeCopied'));
    } catch (error) {
        showError(error, 'core.managed_accounts.codeCopyFailed');
    }
}
</script>

<template>
    <UModal v-model:open="isOpen" :content="{ onOpenAutoFocus: focusWindow }">
        <template #content>
            <UCard>
                <template #header>
                    <UiModalHeader :title="t('core.managed_accounts.codeOf', { name })" @close="isOpen = false" />
                </template>

                <div class="flex flex-col items-center gap-4 text-center">
                    <img :src="qrCode" :alt="t('core.managed_accounts.qrCode')" class="size-56 rounded-lg" />
                    <code class="font-mono text-2xl tracking-wider text-gray-900 dark:text-gray-100">{{
                        fullCode
                    }}</code>
                    <p class="text-sm text-gray-500 dark:text-gray-400">
                        {{ t('core.managed_accounts.scanOrType', { page: page.replace(/^https?:\/\//, '') }) }}
                    </p>
                </div>

                <template #footer>
                    <UiFormActions>
                        <UButton
                            :label="t('core.managed_accounts.copyCode')"
                            icon="i-lucide-clipboard"
                            color="neutral"
                            variant="outline"
                            @click="copy"
                        />
                        <UButton
                            v-if="canShare"
                            :label="t('core.managed_accounts.shareCode')"
                            icon="i-lucide-send"
                            @click="share"
                        />
                    </UiFormActions>
                </template>
            </UCard>
        </template>
    </UModal>
</template>
