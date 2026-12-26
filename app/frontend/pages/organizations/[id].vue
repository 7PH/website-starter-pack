<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->

<script lang="ts" setup>
definePageMeta({
    middleware: ['auth'],
    auth: true,
});

const { t } = useI18n();
usePageTitle(() => t('core.organizations.title'));
</script>

<template>
    <div class="page-box">
        <UiPageTitleBanner compact>
            {{ t('core.organizations.title') }}
            <template #subtitle>
                {{ t('core.organizations.description') }}
            </template>
        </UiPageTitleBanner>

        <OrganizationsDetail
            :is-admin-view="false"
            back-link="/account?tab=organizations"
            :back-link-text="t('core.organizations.backToAccount')"
        />
    </div>
</template>
