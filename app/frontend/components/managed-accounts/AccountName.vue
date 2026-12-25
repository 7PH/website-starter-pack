<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->

<script lang="ts" setup>
defineProps<{ account: ManagedAccountRead }>();

const { t } = useI18n();
</script>

<template>
    <span class="font-medium text-gray-900 dark:text-gray-100">
        {{ account.display_name || t('core.user.display.fallback_id', { id: account.id }) }}
    </span>
</template>
