<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->
<script setup lang="ts">
import { PREMIUM_SOURCE, useOrganizationStatus } from '~/composables/organizations/useOrganizationStatus';
import { useUserExternalPremium } from '~/config/premium-ext';

const { t, locale } = useI18n();
const route = useRoute();
const router = useRouter();
const { showSuccess, showWarning } = useToastHelpers();
const auth = useAuth();
const stripe = useStripe();
const config = useRuntimeConfig();
const { isPremium, loading, refresh, cancelAtPeriodEnd, expiresAt, currentPeriodEnd, plan } = stripe;
const {
    organizations,
    adminOrgs,
    firstOrg,
    firstAdminOrg,
    premiumOrg,
    isOrgAdmin,
    isAdminOfPremiumOrg,
    premiumSource,
} = useOrganizationStatus();
const backendConfig = useBackendConfig();

const stripeEnabled = computed(() => String(config.public.stripeEnabled) === 'true');
// Without a personal plan to sell, the subscribe button would open an empty plan list.
const userPlansEnabled = computed(() => backendConfig.config?.user_plans_enabled === true);
const adminOrgNames = computed(() =>
    new Intl.ListFormat(locale.value, { type: 'conjunction' }).format(adminOrgs.value.map((o) => o.organization_name)),
);
// Premium arranged outside Stripe: say so, and don't offer a subscription that would be paid twice.
const externalPremium = useUserExternalPremium();
// Premium without a source of ours comes from the app itself (PremiumResolution hook): it can say where from.
const shownExternal = computed(() => (isPremium.value && premiumSource.value ? null : externalPremium.value));

const formatDay = (date: Date | null) =>
    date?.toLocaleDateString(locale.value, { day: 'numeric', month: 'long', year: 'numeric' }) ?? '';
const formattedExpiresAt = computed(() => formatDay(expiresAt.value));
const formattedNextCharge = computed(() => formatDay(currentPeriodEnd.value));

// What an app adds to the account (`extra`) comes from Stripe's webhook, which can land after the customer.
async function waitForWebhook() {
    const before = JSON.stringify(auth.user?.extra);
    for (let tries = 0; tries < 5 && JSON.stringify(auth.user?.extra) === before; tries++) {
        await new Promise((resolve) => setTimeout(resolve, 2000));
        await auth.refreshToken();
    }
}

// Stripe Checkout returns here with ?subscription=success|canceled. refresh() re-syncs premium from Stripe
// (and the token), so the nav updates without waiting for the webhook or a reload.
onMounted(() => {
    const outcome = route.query.subscription;
    if (outcome === 'success') {
        showSuccess(t('core.billing.subscriptionSuccess'), t('core.billing.subscriptionSuccessDescription'));
        waitForWebhook();
    } else if (outcome === 'canceled') {
        showWarning(t('core.billing.subscriptionCanceled'), t('core.billing.subscriptionCanceledDescription'));
    }
    if (outcome) {
        const { subscription: _outcome, ...rest } = route.query;
        router.replace({ query: rest });
    }
    refresh();
});

const {
    showSubscribeModal,
    plans,
    isLoadingPlans,
    subscribingPriceId,
    openSubscribeModal,
    subscribeToPlan,
    openBillingPortal,
    loadPlans,
} = useUserSubscription();

// The personal plan, matched in the plan list: its name and price, shown with the next charge date.
const hasPersonal = computed(
    () => premiumSource.value === PREMIUM_SOURCE.PERSONAL || premiumSource.value === PREMIUM_SOURCE.BOTH,
);
const currentPlan = computed(() => plans.value.find((p) => p.price_id === plan.value) ?? null);
watch(
    () => hasPersonal.value && !!plan.value,
    (show) => {
        if (show) loadPlans().catch(() => {});
    },
    { immediate: true },
);

const openingPortal = ref(false);
async function onOpenBillingPortal() {
    openingPortal.value = true;
    try {
        await openBillingPortal();
    } finally {
        openingPortal.value = false;
    }
}

const sourceLabel = computed(() => {
    if (premiumSource.value === PREMIUM_SOURCE.BOTH && premiumOrg.value) {
        return t('core.billing.sourceBoth', { orgName: premiumOrg.value.organization_name });
    }
    if (premiumSource.value === PREMIUM_SOURCE.PERSONAL) {
        return t('core.billing.sourcePersonal');
    }
    if (premiumSource.value === PREMIUM_SOURCE.ORGANIZATION && premiumOrg.value) {
        return t('core.billing.sourceViaOrg', { orgName: premiumOrg.value.organization_name });
    }
    return shownExternal.value?.label ?? t('core.billing.sourceNone');
});
</script>

<template>
    <div class="space-y-4">
        <div v-if="loading" class="loading">
            <USkeleton class="h-6 w-48 mb-2" />
            <USkeleton class="h-4 w-32" />
        </div>

        <UCard v-else>
            <div class="flex items-center gap-4 mb-4">
                <div class="icon-box" :class="isPremium ? 'premium' : 'free'">
                    <UIcon name="i-lucide-star" class="text-xl" />
                </div>
                <div class="flex-1">
                    <h3 class="heading">{{ t('core.billing.yourPremiumAccess') }}</h3>
                    <p class="source-line">{{ t('core.billing.sourceLine', { source: sourceLabel }) }}</p>
                    <p v-if="hasPersonal && currentPlan" class="source-line">
                        {{
                            t('core.billing.planLine', {
                                name: currentPlan.name,
                                price: formatPrice(currentPlan.amount, currentPlan.currency, locale),
                                interval: t(`core.billing.intervalName.${currentPlan.interval}`),
                            })
                        }}
                        <!-- expires_at is only set while canceling, so the next charge is the period end. -->
                        <template v-if="!cancelAtPeriodEnd && formattedNextCharge">
                            · {{ t('core.billing.nextCharge', { date: formattedNextCharge }) }}
                        </template>
                    </p>
                </div>
                <UBadge
                    :label="isPremium ? t('core.billing.premium') : t('core.billing.free')"
                    :color="isPremium ? 'warning' : 'neutral'"
                />
            </div>

            <UAlert
                v-if="
                    cancelAtPeriodEnd &&
                    (premiumSource === PREMIUM_SOURCE.PERSONAL || premiumSource === PREMIUM_SOURCE.BOTH)
                "
                color="warning"
                variant="subtle"
                icon="i-lucide-alert-triangle"
                :title="t('core.billing.subscriptionCanceling')"
                :description="t('core.billing.subscriptionCancelingDescription', { date: formattedExpiresAt })"
                class="mb-4"
            />

            <UAlert
                v-if="shownExternal"
                color="info"
                variant="subtle"
                icon="i-lucide-clock"
                :title="shownExternal.label"
                :description="shownExternal.description"
                :actions="
                    shownExternal.to
                        ? [
                              {
                                  label: t('core.billing.seeDetails'),
                                  to: shownExternal.to,
                                  color: 'neutral',
                                  variant: 'outline',
                              },
                          ]
                        : []
                "
                class="mb-4"
            />

            <p v-else-if="premiumSource === PREMIUM_SOURCE.BOTH" class="hint">
                {{ t('core.billing.bothSourcesHint') }}
            </p>

            <p v-else-if="!isPremium && isOrgAdmin && firstAdminOrg" class="hint">
                {{ t('core.billing.youAreOrgOwner', { orgName: adminOrgNames }) }} —
                {{ t('core.billing.manageOrgPrompt') }}
            </p>

            <p v-else-if="!isPremium && firstOrg" class="hint">
                {{ t('core.billing.contactOrgOwners') }}
            </p>

            <div class="actions">
                <UButton
                    v-if="
                        stripeEnabled &&
                        (premiumSource === PREMIUM_SOURCE.PERSONAL || premiumSource === PREMIUM_SOURCE.BOTH)
                    "
                    :label="t('core.billing.managePersonalBilling')"
                    :loading="openingPortal"
                    icon="i-lucide-credit-card"
                    color="neutral"
                    variant="outline"
                    @click="onOpenBillingPortal"
                />

                <NuxtLink
                    v-if="isAdminOfPremiumOrg && premiumOrg"
                    :to="organizationLink(premiumOrg.organization_id, 'billing')"
                >
                    <UButton
                        :label="t('core.billing.manageOrganization')"
                        icon="i-lucide-building-2"
                        color="neutral"
                        variant="outline"
                    />
                </NuxtLink>

                <NuxtLink
                    v-else-if="!isPremium && isOrgAdmin && firstAdminOrg"
                    :to="organizationLink(firstAdminOrg.organization_id, 'billing')"
                >
                    <UButton :label="t('core.billing.manageOrganization')" icon="i-lucide-building-2" color="primary" />
                </NuxtLink>

                <UButton
                    v-if="stripeEnabled && userPlansEnabled && !isPremium && !shownExternal"
                    :label="t('core.billing.subscribePersonally')"
                    icon="i-lucide-sparkles"
                    :color="organizations.length > 0 ? 'neutral' : 'primary'"
                    :variant="organizations.length > 0 ? 'outline' : 'solid'"
                    @click="openSubscribeModal"
                />
            </div>
        </UCard>

        <AccountSubscribeModal
            v-model:open="showSubscribeModal"
            :plans="plans"
            :is-loading="isLoadingPlans"
            :subscribing-price-id="subscribingPriceId"
            @subscribe="subscribeToPlan"
        />
    </div>
</template>

<style scoped>
@reference "~/assets/css/main.css";

.loading {
    @apply p-4;
}

.icon-box {
    @apply w-12 h-12 rounded-full flex items-center justify-center;
}

.icon-box.premium {
    @apply bg-amber-100 text-amber-600 dark:bg-amber-900/30 dark:text-amber-300;
}

.icon-box.free {
    @apply bg-gray-100 text-gray-500 dark:bg-gray-800 dark:text-gray-400;
}

.heading {
    @apply font-semibold text-gray-900 dark:text-gray-100 m-0;
}

.source-line {
    @apply text-sm text-gray-600 dark:text-gray-400 mt-1;
}

.hint {
    @apply text-sm text-gray-600 dark:text-gray-400 mb-4;
}

.actions {
    @apply flex flex-wrap gap-3;
}
</style>
