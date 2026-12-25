<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->

<script lang="ts" setup>
const { t } = useI18n();
const config = useRuntimeConfig();
</script>

<template>
    <p v-if="String(config.public.managedAccountsEnabled) === 'true'" class="text-center">
        <UButton
            :label="t('core.managed_accounts.haveCode')"
            to="/c"
            variant="link"
            icon="i-lucide-key-round"
            size="sm"
        />
    </p>
</template>
