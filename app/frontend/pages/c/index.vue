<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->

<script lang="ts" setup>
definePageMeta({
    layout: 'auth',
    middleware: ['managed-accounts-enabled'],
});

const { t } = useI18n();
const route = useRoute();
const { code, codeError, isSigningIn, replacesAccount, confirmSwitch, openPersonalLink, signIn } = useCodeSignIn();
usePageTitle(() => t('core.managed_accounts.codeSignInTitle'));

// Who is signed in is only known in the browser.
const isLoading = ref(true);

// A personal link (e.g. a QR code) is `/c#<full code>`: in the fragment, the code never reaches the server or its logs.
async function openHash() {
    const link = readFullCode(route.hash.slice(1));
    if (!link) return;
    code.value = writeFullCode(link);
    await openPersonalLink(link);
}

onMounted(async () => {
    await openHash();
    isLoading.value = false;
});
// Another link opened in the same tab only changes the hash.
watch(() => route.hash, openHash);

function submit() {
    const fullCode = readFullCode(code.value);
    if (fullCode) signIn(fullCode);
    else codeError.value = t('core.managed_accounts.notFullCode');
}
</script>

<template>
    <div class="mx-auto max-w-xl space-y-6 px-4 py-10">
        <div v-if="isLoading" class="py-10 text-center">
            <UIcon name="i-lucide-loader-circle" class="size-6 animate-spin" />
        </div>

        <ManagedAccountsSwitchWarning v-else-if="replacesAccount" @confirm="confirmSwitch" />

        <template v-else>
            <header class="space-y-1 text-center">
                <h1 class="text-2xl font-semibold text-gray-900 dark:text-gray-100">
                    {{ t('core.managed_accounts.codeSignInTitle') }}
                </h1>
                <p class="text-gray-500 dark:text-gray-400">{{ t('core.managed_accounts.codeSignInHelp') }}</p>
            </header>

            <ManagedAccountsCodeForm
                v-model="code"
                :error="codeError"
                :loading="isSigningIn"
                :placeholder="t('core.managed_accounts.fullCodePlaceholder')"
                @submit="submit"
            />
        </template>
    </div>
</template>
