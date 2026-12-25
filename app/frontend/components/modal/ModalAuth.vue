<script setup lang="ts">
// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import type { ModalOptions } from '~/types/modal';

type AuthModalMode = 'login' | 'signup' | 'forgot-password' | 'reset-password';

interface AuthModalOptions extends ModalOptions {
    initialMode?: AuthModalMode;
    email?: string;
    resetToken?: string;
    onSuccess?: () => void;
    redirectTo?: string;
}

const MODAL_NAME = 'auth';

const auth = useAuth();
const route = useRoute();
const { t } = useI18n();
const accountActions = useAccountActions();
const { isOpen, options, close } = useStoreModal<AuthModalOptions>(MODAL_NAME);

const mode = ref<AuthModalMode>('login');

const {
    usernamesEnabled,
    realNamesEnabled,
    loginForm,
    signupForm,
    forgotPasswordForm,
    resetPasswordForm,
    isLoading,
    errors,
    accountExists,
    showFormError,
    carryEmail,
    clearErrors,
    setEmail,
    validateLogin,
    validateSignup,
    validateForgotPassword,
    validateResetPassword,
    withLoading,
} = useAuthForms();

const signupMetadataRef = ref<{ validate: () => boolean } | null>(null);

// Reset forms when modal opens
watch(isOpen, (open) => {
    if (open) {
        // Reset to initial mode or default
        const opts = options.value;
        mode.value = opts?.initialMode || 'login';
        clearErrors();
        isLoading.value = false;
        if (opts?.email) setEmail(opts.email);
    }
});

// A reset link must work while logged in too.
const showAccount = computed(
    () => auth.isLoggedIn && mode.value !== 'reset-password' && mode.value !== 'forgot-password',
);

// Computed title
const title = computed(() => {
    if (showAccount.value) {
        return t('core.auth.account');
    }
    switch (mode.value) {
        case 'login':
            return t('core.auth.login');
        case 'signup':
            return t('core.auth.register');
        case 'forgot-password':
            return t('core.auth.forgotPassword');
        case 'reset-password':
            return t('core.auth.resetPassword');
    }
});

function handleLogout() {
    accountActions.logout(route.meta.auth ? '/' : route.fullPath);
    close(false);
}

function validateSignupWithMetadata(): boolean {
    const baseValid = validateSignup();
    const metadataValid = signupMetadataRef.value?.validate() ?? true;
    return baseValid && metadataValid;
}

function onAuthSuccess() {
    options.value.onSuccess?.();
    close(true);
}

async function handleLogin() {
    if (!validateLogin()) return;
    if (await withLoading(() => accountActions.login(loginForm.identifier, loginForm.password, showFormError))) {
        onAuthSuccess();
    }
}

async function handleSignup() {
    if (!validateSignupWithMetadata()) return;
    const success = await withLoading(() =>
        accountActions.signup(
            signupForm.email,
            signupForm.password,
            signupForm.firstName,
            signupForm.lastName,
            signupForm.customData,
            usernamesEnabled.value ? signupForm.username.trim() : undefined,
            showFormError,
        ),
    );
    if (success) onAuthSuccess();
}

async function handleForgotPassword() {
    if (!validateForgotPassword()) return;
    if (await withLoading(() => accountActions.requestPasswordReset(forgotPasswordForm.email, showFormError))) {
        mode.value = 'login';
    }
}

const resetLinkInvalid = ref(false);

async function handleResetPassword() {
    if (!validateResetPassword()) return;
    const token = options.value.resetToken;
    if (!token) {
        resetLinkInvalid.value = true;
        errors.value.general = t('core.auth.invalidResetLink');
        return;
    }
    const success = await withLoading(() =>
        accountActions.resetPassword(token, resetPasswordForm.password, (message, status) => {
            resetLinkInvalid.value = status === 400 || status === 404;
            showFormError(message, status);
        }),
    );
    if (success) close(true);
}

function switchMode(newMode: AuthModalMode) {
    carryEmail();
    clearErrors();
    mode.value = newMode;
}
</script>

<template>
    <UModal v-model:open="isOpen" :title="title" class="sm:max-w-md">
        <template #body>
            <!-- Logged In View -->
            <div v-if="showAccount" class="flex flex-col gap-5">
                <div class="text-center">
                    <div
                        class="w-16 h-16 rounded-full bg-primary-100 dark:bg-primary-900 flex items-center justify-center mx-auto mb-3"
                    >
                        <UIcon name="i-lucide-user" class="w-8 h-8 text-primary-500" />
                    </div>
                    <p class="font-medium text-gray-900 dark:text-gray-100">
                        {{ auth.user?.display_label }}
                    </p>
                    <p class="text-sm text-gray-500 dark:text-gray-400">
                        {{ auth.user?.email }}
                    </p>
                </div>

                <div class="border-t border-gray-200 dark:border-gray-700 my-2" />

                <UButton
                    :label="t('core.auth.logout')"
                    color="error"
                    variant="soft"
                    icon="i-lucide-log-out"
                    block
                    @click="handleLogout"
                />
            </div>

            <template v-else>
                <!-- OAuth Buttons (shown for login and signup modes) -->
                <AuthOAuthButtons v-if="mode === 'login' || mode === 'signup'" />

                <!-- Login Form -->
                <form v-if="mode === 'login'" class="flex flex-col gap-5" @submit.prevent="handleLogin">
                    <UAlert v-if="errors.general" color="error" role="alert" :title="errors.general" />

                    <UFormField
                        :label="usernamesEnabled ? t('core.auth.usernameOrEmail') : t('core.auth.email')"
                        :error="errors.identifier || !!errors.general"
                    >
                        <UInput
                            v-model="loginForm.identifier"
                            autofocus
                            :type="usernamesEnabled ? 'text' : 'email'"
                            :autocomplete="usernamesEnabled ? 'username' : 'email'"
                            :placeholder="usernamesEnabled ? t('core.auth.usernameOrEmail') : t('core.auth.email')"
                            :color="errors.identifier || errors.general ? 'error' : undefined"
                            class="w-full"
                        />
                    </UFormField>

                    <UFormField :label="t('core.auth.password')" :error="errors.password || !!errors.general">
                        <UiPasswordInput
                            v-model="loginForm.password"
                            autocomplete="current-password"
                            :placeholder="t('core.auth.password')"
                            :error="!!(errors.password || errors.general)"
                        />
                    </UFormField>

                    <div class="flex items-center justify-between">
                        <UCheckbox v-model="loginForm.rememberMe" :label="t('core.auth.rememberMe')" />
                        <UButton
                            :label="t('core.auth.forgotPassword')"
                            variant="link"
                            color="primary"
                            size="sm"
                            @click="switchMode('forgot-password')"
                        />
                    </div>

                    <UButton type="submit" :label="t('core.auth.login')" :loading="isLoading" block />

                    <div class="border-t border-gray-200 dark:border-gray-700 my-2" />

                    <p class="text-center text-sm text-gray-500">
                        {{ t('core.auth.noAccount') }}
                        <UButton
                            :label="t('core.auth.createAccount')"
                            variant="link"
                            color="primary"
                            size="sm"
                            @click="switchMode('signup')"
                        />
                    </p>
                    <ManagedAccountsCodeLink @click="close(false)" />
                </form>

                <!-- Signup Form -->
                <form v-else-if="mode === 'signup'" class="flex flex-col gap-5" @submit.prevent="handleSignup">
                    <UAlert
                        v-if="errors.general"
                        color="error"
                        role="alert"
                        :title="errors.general"
                        :actions="
                            accountExists
                                ? [
                                      {
                                          label: t('core.auth.loginInstead'),
                                          color: 'neutral',
                                          variant: 'solid',
                                          onClick: () => switchMode('login'),
                                      },
                                      {
                                          label: t('core.auth.forgotPassword'),
                                          color: 'neutral',
                                          variant: 'outline',
                                          onClick: () => switchMode('forgot-password'),
                                      },
                                  ]
                                : undefined
                        "
                    />

                    <div v-if="realNamesEnabled" class="flex gap-3">
                        <UFormField :label="t('core.auth.firstName')" :error="errors.firstName" class="flex-1">
                            <UInput
                                v-model="signupForm.firstName"
                                autofocus
                                autocomplete="given-name"
                                :placeholder="t('core.auth.firstName')"
                                :color="errors.firstName ? 'error' : undefined"
                                class="w-full"
                            />
                        </UFormField>

                        <UFormField :label="t('core.auth.lastName')" :error="errors.lastName" class="flex-1">
                            <UInput
                                v-model="signupForm.lastName"
                                autocomplete="family-name"
                                :placeholder="t('core.auth.lastName')"
                                :color="errors.lastName ? 'error' : undefined"
                                class="w-full"
                            />
                        </UFormField>
                    </div>

                    <UFormField
                        v-if="usernamesEnabled"
                        :label="t('core.auth.username')"
                        :error="errors.username"
                        :help="t('core.auth.usernameHelp')"
                    >
                        <UInput
                            v-model="signupForm.username"
                            :autofocus="!realNamesEnabled"
                            type="text"
                            autocomplete="username"
                            :placeholder="t('core.auth.username')"
                            :color="errors.username ? 'error' : undefined"
                            class="w-full"
                        />
                    </UFormField>

                    <UFormField :label="t('core.auth.email')" :error="errors.email">
                        <UInput
                            v-model="signupForm.email"
                            :autofocus="!realNamesEnabled && !usernamesEnabled"
                            type="email"
                            autocomplete="email"
                            :placeholder="t('core.auth.email')"
                            :color="errors.email ? 'error' : undefined"
                            class="w-full"
                        />
                    </UFormField>

                    <UFormField :label="t('core.auth.password')" :error="errors.password">
                        <UiPasswordInput
                            v-model="signupForm.password"
                            autocomplete="new-password"
                            :placeholder="t('core.auth.password')"
                            :error="!!errors.password"
                        />
                    </UFormField>

                    <UFormField :label="t('core.auth.confirmPassword')" :error="errors.confirmPassword">
                        <UiPasswordInput
                            v-model="signupForm.confirmPassword"
                            autocomplete="new-password"
                            :placeholder="t('core.auth.confirmPassword')"
                            :error="!!errors.confirmPassword"
                        />
                    </UFormField>

                    <UsersSignupMetadataFields
                        ref="signupMetadataRef"
                        :custom-data="signupForm.customData"
                        @update:custom-data="signupForm.customData = $event"
                        @validate="(metaErrors) => Object.assign(errors, metaErrors)"
                    />

                    <UButton type="submit" :label="t('core.auth.createAccount')" :loading="isLoading" block />

                    <div class="border-t border-gray-200 dark:border-gray-700 my-2" />

                    <p class="text-center text-sm text-gray-500">
                        {{ t('core.auth.hasAccount') }}
                        <UButton
                            :label="t('core.auth.login')"
                            variant="link"
                            color="primary"
                            size="sm"
                            @click="switchMode('login')"
                        />
                    </p>
                </form>

                <!-- Forgot Password Form -->
                <form
                    v-else-if="mode === 'forgot-password'"
                    class="flex flex-col gap-5"
                    @submit.prevent="handleForgotPassword"
                >
                    <UAlert
                        color="info"
                        :title="t('core.auth.passwordResetTitle')"
                        :description="t('core.auth.forgotPasswordMessage')"
                    />

                    <UAlert v-if="errors.general" color="error" role="alert" :title="errors.general" />

                    <UFormField :label="t('core.auth.email')" :error="errors.email">
                        <UInput
                            v-model="forgotPasswordForm.email"
                            autofocus
                            type="email"
                            autocomplete="email"
                            :placeholder="t('core.auth.email')"
                            :color="errors.email ? 'error' : undefined"
                            class="w-full"
                        />
                    </UFormField>

                    <UButton type="submit" :label="t('core.auth.sendResetLink')" :loading="isLoading" block />

                    <div class="border-t border-gray-200 dark:border-gray-700 my-2" />

                    <p class="text-center">
                        <UButton
                            :label="t('core.auth.backToLogin')"
                            variant="link"
                            color="neutral"
                            @click="switchMode('login')"
                        />
                    </p>
                </form>

                <!-- Reset Password Form -->
                <form
                    v-else-if="mode === 'reset-password'"
                    class="flex flex-col gap-5"
                    @submit.prevent="handleResetPassword"
                >
                    <UAlert
                        v-if="errors.general"
                        color="error"
                        role="alert"
                        :title="errors.general"
                        :actions="
                            resetLinkInvalid
                                ? [
                                      {
                                          label: t('core.auth.requestNewLink'),
                                          color: 'neutral',
                                          variant: 'solid',
                                          onClick: () => switchMode('forgot-password'),
                                      },
                                  ]
                                : undefined
                        "
                    />

                    <UFormField :label="t('core.auth.password')" :error="errors.password">
                        <UiPasswordInput
                            v-model="resetPasswordForm.password"
                            autofocus
                            autocomplete="new-password"
                            :placeholder="t('core.auth.password')"
                            :error="!!errors.password"
                        />
                    </UFormField>

                    <UFormField :label="t('core.auth.confirmPassword')" :error="errors.confirmPassword">
                        <UiPasswordInput
                            v-model="resetPasswordForm.confirmPassword"
                            autocomplete="new-password"
                            :placeholder="t('core.auth.confirmPassword')"
                            :error="!!errors.confirmPassword"
                        />
                    </UFormField>

                    <UButton type="submit" :label="t('core.auth.resetPassword')" :loading="isLoading" block />
                </form>
            </template>
        </template>
    </UModal>
</template>
