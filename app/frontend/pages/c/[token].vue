<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->

<script lang="ts" setup>
definePageMeta({
    layout: 'auth',
    middleware: ['managed-accounts-enabled'],
});

const { t } = useI18n();
const route = useRoute();
const api = useApi();
const pickerLink = usePickerLink();
const { code, codeError, isSigningIn, replacesAccount, confirmSwitch, openPersonalLink, signIn } = useCodeSignIn();

const token = computed(() => String(route.params.token));

const payload = ref<PublicPickerPayload | null>(null);
const isLoading = ref(true);
const notFound = ref(false);

const selectedId = ref<number | null>(null);

// A personal link (e.g. a printed QR code) carries `#a=<managed account id>&code=<code>`.
// It lives in the fragment so the code never reaches the server or its logs.
function personalLink(): FullCode | null {
    const params = new URLSearchParams(window.location.hash.slice(1));
    const id = Number(params.get('a'));
    const personalCode = params.get('code');
    return id && personalCode ? { id, code: personalCode } : null;
}

async function load() {
    isLoading.value = true;
    notFound.value = false;
    try {
        payload.value = await api.get<PublicPickerPayload>(`/c/${token.value}`);
        const link = personalLink();
        if (link && payload.value.members.some((m) => m.managed_account_id === link.id)) {
            selectedId.value = link.id;
            code.value = link.code;
            openPersonalLink(link);
            return;
        }
        // Pre-select the last name this browser used, if any.
        const remembered = pickerLink.read();
        if (remembered?.token === token.value && remembered.lastAccountId) {
            selectedId.value = remembered.lastAccountId;
        }
    } catch {
        notFound.value = true;
    } finally {
        isLoading.value = false;
    }
}

onMounted(load);

watchEffect(() => {
    // Not while asking: someone who goes back shouldn't find a name pre-selected next time.
    if (payload.value && token.value && !replacesAccount.value) {
        pickerLink.write({
            token: token.value,
            lastAccountId: selectedId.value,
            groupName: payload.value.group_name,
        });
    }
});

const selected = computed(() => payload.value?.members.find((m) => m.managed_account_id === selectedId.value) ?? null);

// Shortest code issued before full codes: below that, "28 9ZZ" is a short code typed with a space.
const SHORT_CODE_LENGTH = 5;

function submit() {
    if (!selectedId.value) return;
    const fullCode = readFullCode(code.value);
    // A full code signs in the account it names, whoever was picked.
    if (fullCode && fullCode.code.replace(/[\s-]/g, '').length >= SHORT_CODE_LENGTH) signIn(fullCode);
    else signIn({ id: selectedId.value, code: code.value });
}

function back() {
    selectedId.value = null;
    code.value = '';
}
</script>

<template>
    <div class="picker">
        <div v-if="isLoading" class="picker__state">
            <UIcon name="i-lucide-loader-circle" class="size-6 animate-spin" />
        </div>

        <EmptyState
            v-else-if="notFound"
            :title="t('core.managed_accounts.linkNotFoundTitle')"
            :description="t('core.managed_accounts.linkNotFoundDescription')"
            icon="i-lucide-link-2-off"
        />

        <ManagedAccountsSwitchWarning v-else-if="payload && replacesAccount" @confirm="confirmSwitch" />

        <template v-else-if="payload">
            <header class="picker__header">
                <h1 class="picker__title">{{ payload.group_name }}</h1>
                <p v-if="!selected" class="picker__subtitle">
                    {{ t('core.managed_accounts.findYourName') }}
                </p>
                <p v-else class="picker__subtitle">
                    {{ t('core.managed_accounts.enterYourCode') }}
                </p>
            </header>

            <div v-if="!selected">
                <EmptyState
                    v-if="!payload.members.length"
                    :title="t('core.managed_accounts.noNamesYet')"
                    :description="t('core.managed_accounts.noNamesYetDescription')"
                    icon="i-lucide-users"
                />
                <div v-else class="picker__grid">
                    <button
                        v-for="member in payload.members"
                        :key="member.managed_account_id"
                        type="button"
                        class="picker__name"
                        @click="selectedId = member.managed_account_id"
                    >
                        {{
                            member.display_name || t('core.user.display.fallback_id', { id: member.managed_account_id })
                        }}
                    </button>
                </div>
                <!-- For someone moved to another group: their name is gone from this list. -->
                <ManagedAccountsCodeLink class="mt-6" />
            </div>

            <div v-else class="picker__form">
                <div class="picker__selected">
                    <p class="picker__selected-name">
                        {{
                            selected.display_name ||
                            t('core.user.display.fallback_id', { id: selected.managed_account_id })
                        }}
                    </p>
                    <UButton color="neutral" variant="ghost" size="sm" @click="back">
                        {{ t('core.managed_accounts.notMe') }}
                    </UButton>
                </div>
                <ManagedAccountsCodeForm
                    v-model="code"
                    :error="codeError"
                    :loading="isSigningIn"
                    :placeholder="t('core.managed_accounts.codePlaceholder')"
                    @submit="submit"
                />
            </div>
        </template>
    </div>
</template>

<style scoped>
@reference "~/assets/css/main.css";

.picker {
    @apply mx-auto max-w-xl py-10 px-4 space-y-6;
}

.picker__state {
    @apply text-center py-10;
}

.picker__header {
    @apply text-center space-y-1;
}

.picker__title {
    @apply text-2xl font-semibold text-gray-900 dark:text-gray-100;
}

.picker__subtitle {
    @apply text-gray-500 dark:text-gray-400;
}

.picker__grid {
    @apply grid grid-cols-1 sm:grid-cols-2 gap-2;
}

.picker__name {
    @apply px-4 py-4 rounded-lg
           border border-gray-200 dark:border-gray-700
           bg-white dark:bg-gray-800
           text-base font-medium text-gray-900 dark:text-gray-100
           hover:border-primary-400 hover:bg-primary-50
           dark:hover:bg-primary-950
           transition-colors;
}

.picker__form {
    @apply space-y-4;
}

.picker__selected {
    @apply flex items-center justify-between gap-3 p-4 rounded-lg
           bg-primary-50 dark:bg-primary-950/30
           border border-primary-200 dark:border-primary-900;
}

.picker__selected-name {
    @apply text-lg font-medium text-gray-900 dark:text-gray-100;
}
</style>
