<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->

<script lang="ts" setup>
const props = defineProps<{ error: string; loading: boolean; placeholder: string }>();
defineEmits<{ submit: [] }>();
const code = defineModel<string>({ required: true });

const { t } = useI18n();
const input = useTemplateRef<{ inputRef?: HTMLInputElement }>('input');

// Back in the field, so the next try starts by typing (the button keeps focus otherwise).
watch(
    () => props.error,
    (error) => {
        if (error) input.value?.inputRef?.focus();
    },
);
</script>

<template>
    <form class="space-y-4" @submit.prevent="$emit('submit')">
        <UFormField :label="t('core.managed_accounts.code')" :error="error || undefined" class="w-full">
            <UInput
                ref="input"
                v-model="code"
                autofocus
                autocomplete="off"
                autocapitalize="characters"
                spellcheck="false"
                :placeholder="placeholder"
                size="lg"
                class="w-full"
                :ui="{ base: 'font-mono tracking-widest text-center' }"
            />
        </UFormField>
        <UButton type="submit" color="primary" block size="lg" :loading="loading" :disabled="!code.trim()">
            {{ t('core.managed_accounts.signIn') }}
        </UButton>
    </form>
</template>
