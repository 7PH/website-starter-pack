<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->
<script setup lang="ts">
import { CORE_ACCOUNT_TABS, type AccountTabItem } from '~/config/account-tabs';
import { PROJECT_ACCOUNT_TABS } from '~/config/account-tabs-ext';

definePageMeta({
    middleware: ['auth', 'nonmanaged-only'],
    auth: true,
});

const { t } = useI18n();
usePageTitle(() => t('core.account.title'));
const route = useRoute();
const router = useRouter();

// Merge, filter by condition, and sort tabs
const tabs = computed(() => {
    const allTabs: AccountTabItem[] = [...CORE_ACCOUNT_TABS, ...PROJECT_ACCOUNT_TABS];
    return allTabs
        .filter((tab) => !tab.condition || tab.condition())
        .sort((a, b) => (a.order ?? 100) - (b.order ?? 100));
});

// Convert tabs to UTabs format
const tabItems = computed(() => {
    return tabs.value.map((tab) => ({
        value: tab.id,
        label: t(tab.label),
        icon: tab.icon,
    }));
});

// Active tab state - use query param or default to first tab
const activeTabId = computed({
    get: () => {
        const tabParam = route.query.tab as string;
        const validTab = tabs.value.find((t) => t.id === tabParam);
        return validTab ? tabParam : tabs.value[0]?.id || 'account';
    },
    set: (value: string) => {
        router.replace({ query: { ...route.query, tab: value } });
    },
});

// Get the active tab configuration
const activeTab = computed(() => {
    return tabs.value.find((t) => t.id === activeTabId.value) || tabs.value[0];
});

// Handle tab change from UTabs
function onTabChange(key: string | number) {
    activeTabId.value = String(key);
}

// One under the other on a phone: side by side the last ones are off-screen, and nothing shows that the list scrolls.
const isPhone = useMediaQuery('(max-width: 639px)');

const tabsEl = useTemplateRef<{ $el: HTMLElement }>('tabsEl');
// With many tabs the list scrolls sideways: a link to ?tab=billing must not leave that tab off-screen.
watch(
    [tabsEl, activeTabId],
    () =>
        requestAnimationFrame(() =>
            tabsEl.value?.$el
                ?.querySelector?.('[aria-selected="true"]')
                ?.scrollIntoView({ block: 'nearest', inline: 'nearest' }),
        ),
    { flush: 'post' },
);

// An unknown ?tab= renders the first tab anyway; drop it so the URL matches what is on screen.
onMounted(() => {
    const tabParam = route.query.tab as string | undefined;
    if (tabParam && !tabs.value.some((t) => t.id === tabParam)) {
        const { tab: _unknownTab, ...rest } = route.query;
        router.replace({ query: rest });
    }
});
</script>

<template>
    <div class="page-box">
        <UiPageTitleBanner compact>
            {{ t('core.account.title') }}
            <template #subtitle>
                {{ t('core.account.subtitle') }}
            </template>
        </UiPageTitleBanner>

        <ClientOnly>
            <!-- Tab Navigation -->
            <!-- Triggers size to their label and the strip scrolls: an even split clips each one to an initial on a phone. -->
            <!-- content=false: the tab content renders below, an empty tab panel would only add a stop for keyboards. -->
            <UTabs
                ref="tabsEl"
                :items="tabItems"
                :model-value="activeTabId"
                :content="false"
                :orientation="isPhone ? 'vertical' : 'horizontal'"
                class="mb-6"
                :ui="{ list: 'overflow-x-auto max-sm:w-full', trigger: 'grow-0 shrink-0 max-sm:justify-start' }"
                @update:model-value="onTabChange"
            />

            <!-- Tab Content -->
            <component :is="activeTab?.component" v-if="activeTab" />

            <template #fallback>
                <div class="space-y-6">
                    <LoadingSkeleton class="h-48" />
                    <LoadingSkeleton class="h-48" />
                </div>
            </template>
        </ClientOnly>
    </div>
</template>
