<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->

<script lang="ts" setup>
defineEmits<{ confirm: [] }>();

const { t } = useI18n();
const auth = useAuth();
</script>

<template>
    <UCard>
        <div class="flex flex-col gap-4 text-center">
            <UIcon name="i-lucide-user-round-x" class="mx-auto size-10 text-warning" />
            <p class="text-base font-medium">
                {{ t('core.managed_accounts.switchWarning', { name: auth.user?.display_label ?? auth.user?.email }) }}
            </p>
            <div class="flex flex-wrap justify-center gap-2">
                <!-- replace: the address may hold a code, which would stay in the history. -->
                <UButton
                    :label="t('core.managed_accounts.switchBack')"
                    color="neutral"
                    variant="outline"
                    to="/"
                    replace
                />
                <UButton :label="t('core.managed_accounts.switchContinue')" color="warning" @click="$emit('confirm')" />
            </div>
        </div>
    </UCard>
</template>
