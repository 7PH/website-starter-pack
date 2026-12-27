<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->

<script lang="ts" setup>
/**
 * Add one or several accounts: names typed one per line, or a pasted list.
 *
 * Names on lines without a separator stay as typed. In a table the separator is detected (comma, semicolon, tab), and
 * names are written "First LASTNAME". "Last name first" turns on by itself when the list reads like "MARTIN Alice".
 *
 * Names already in the group or repeated in the list are marked and left out.
 */

const props = defineProps<{
    open: boolean;
    groupId: number;
    /** Accounts already in the group */
    accounts: ManagedAccountRead[];
}>();

const emit = defineEmits<{
    'update:open': [value: boolean];
    imported: [result: ManagedAccountBulkCreated];
}>();

const { t } = useI18n();
const { showError, showSuccess } = useToastHelpers();
const composable = useManagedAccountGroup();
const backendConfig = useBackendConfig();
const uppercaseLastNames = computed(() => backendConfig.config?.uppercase_last_names !== false);

type Delimiter = ',' | ';' | '\t' | ' ';

// ~1000 typical name lines, well under any browser textarea perf cliff.
const MAX_CSV_CHARS = 32_000;

const isOpen = computed({
    get: () => props.open,
    // Not while saving, or a refused list would be lost.
    set: (v: boolean) => !submitting.value && emit('update:open', v),
});

const csvText = ref('');
const lastNameFirst = ref(false);
const submitting = ref(false);
const userOverrodeDelimiter = ref(false);
const userOverrodeOrder = ref(false);
const selectedDelimiter = ref<Delimiter>(',');

const delimiterOptions = computed<{ label: string; value: Delimiter }[]>(() => [
    { label: t('core.managed_accounts.import.delimiterComma'), value: ',' },
    { label: t('core.managed_accounts.import.delimiterSemicolon'), value: ';' },
    { label: t('core.managed_accounts.import.delimiterTab'), value: '\t' },
    { label: t('core.managed_accounts.import.delimiterSpace'), value: ' ' },
]);

const lines = computed(() =>
    csvText.value
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean),
);

watch(lines, (lines) => {
    if (!lines.length) return;
    if (!userOverrodeDelimiter.value) selectedDelimiter.value = detectDelimiter(lines);
    if (!userOverrodeOrder.value) lastNameFirst.value = detectLastNameFirst(lines, selectedDelimiter.value);
});

// Reset state every time the modal re-opens.
watch(isOpen, (open) => {
    if (open) {
        csvText.value = '';
        lastNameFirst.value = false;
        userOverrodeDelimiter.value = false;
        userOverrodeOrder.value = false;
        selectedDelimiter.value = ',';
    }
});

function onDelimiterChange(value: Delimiter) {
    selectedDelimiter.value = value;
    userOverrodeDelimiter.value = true;
}

const leftOut = computed(() => leftOutFields(lines.value, selectedDelimiter.value));

const preview = computed(() =>
    importedNames(lines.value, selectedDelimiter.value, lastNameFirst.value, uppercaseLastNames.value),
);

const duplicates = computed(() =>
    duplicateNames(
        preview.value.map((p) => p.display_name),
        props.accounts.map((a) => a.display_name ?? ''),
    ),
);
const toAdd = computed(() => preview.value.filter((_, i) => !duplicates.value[i]));
const isSplit = computed(() => preview.value.some((p) => p.last_name));
// Kept once used, or a wrong choice would hide the way back.
const showDelimiter = computed(() => userOverrodeDelimiter.value || (isSplit.value && selectedDelimiter.value !== ' '));
const showOrder = computed(
    () =>
        userOverrodeDelimiter.value ||
        userOverrodeOrder.value ||
        isSplit.value ||
        // Not for a single name typed in two words.
        preview.value.filter((p) => p.display_name.includes(' ')).length > 1,
);

const canSubmit = computed(() => !submitting.value && toAdd.value.length > 0);

async function submit() {
    if (!canSubmit.value) return;
    submitting.value = true;
    try {
        // canSubmit guarantees toAdd is non-empty; cast satisfies the
        // generated [ManagedAccountCreate, ...ManagedAccountCreate[]] tuple.
        const accounts = toAdd.value.map((p) => ({ display_name: p.display_name })) as [
            ManagedAccountCreate,
            ...ManagedAccountCreate[],
        ];
        const result = await composable.bulkCreateAccounts(props.groupId, { accounts });
        // For a single account, the page shows its code.
        if (result.accounts.length !== 1) {
            showSuccess(
                t('core.managed_accounts.import.importSuccess', {
                    n: result.accounts.length,
                    skipped: preview.value.length - result.accounts.length,
                }),
            );
        }
        emit('imported', result);
        emit('update:open', false);
    } catch (error) {
        showError(error, 'core.managed_accounts.import.importFailed');
    } finally {
        submitting.value = false;
    }
}
</script>

<template>
    <UModal v-model:open="isOpen">
        <template #content>
            <UCard>
                <template #header>
                    <UiModalHeader :title="t('core.managed_accounts.import.importTitle')" @close="isOpen = false" />
                </template>

                <div class="import-form">
                    <p class="text-sm text-gray-500 dark:text-gray-400">
                        {{ t('core.managed_accounts.import.importHelp') }}
                    </p>

                    <UTextarea
                        v-model="csvText"
                        :aria-label="t('core.managed_accounts.import.importHelp')"
                        :placeholder="t('core.managed_accounts.import.importPlaceholder')"
                        :rows="5"
                        autofocus
                        :readonly="submitting"
                        :maxlength="MAX_CSV_CHARS"
                        class="w-full font-mono text-sm"
                        @keydown.ctrl.enter="submit"
                        @keydown.meta.enter="submit"
                    />

                    <div v-if="showDelimiter || showOrder" class="import-options">
                        <UFormField v-if="showDelimiter" :label="t('core.managed_accounts.import.delimiter')">
                            <USelect
                                :model-value="selectedDelimiter"
                                :items="delimiterOptions"
                                value-key="value"
                                size="sm"
                                @update:model-value="onDelimiterChange"
                            />
                        </UFormField>
                        <UCheckbox
                            v-if="showOrder"
                            v-model="lastNameFirst"
                            :label="t('core.managed_accounts.import.lastNameFirst')"
                            @update:model-value="userOverrodeOrder = true"
                        />
                    </div>

                    <p v-if="leftOut.length" class="text-sm text-amber-700 dark:text-amber-400">
                        {{
                            t('core.managed_accounts.import.leftOut', {
                                fields: leftOut.slice(0, 5).join(', ') + (leftOut.length > 5 ? '…' : ''),
                            })
                        }}
                    </p>

                    <div v-if="preview.length > 0" class="preview-table">
                        <table>
                            <thead>
                                <tr>
                                    <template v-if="isSplit">
                                        <th>{{ t('core.managed_accounts.import.colFirstName') }}</th>
                                        <th>{{ t('core.managed_accounts.import.colLastName') }}</th>
                                    </template>
                                    <th>{{ t('core.managed_accounts.import.colDisplayName') }}</th>
                                    <th />
                                </tr>
                            </thead>
                            <tbody>
                                <tr v-for="(row, i) in preview" :key="i">
                                    <template v-if="isSplit">
                                        <td>{{ row.first_name }}</td>
                                        <td class="font-semibold">{{ row.last_name }}</td>
                                    </template>
                                    <td class="text-gray-500 dark:text-gray-400">{{ row.display_name }}</td>
                                    <td>
                                        <span v-if="duplicates[i]" class="text-amber-700 dark:text-amber-400">
                                            {{ t(`core.managed_accounts.import.${duplicates[i]}`) }}
                                        </span>
                                    </td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                    <p v-else-if="csvText.trim()" class="text-sm text-gray-500 dark:text-gray-400">
                        {{ t('core.managed_accounts.import.importEmpty') }}
                    </p>
                </div>

                <template #footer>
                    <UiFormActions>
                        <UButton
                            color="neutral"
                            variant="outline"
                            :label="t('core.common.cancel')"
                            @click="isOpen = false"
                        />
                        <UButton
                            :label="
                                toAdd.length
                                    ? t('core.managed_accounts.import.importSubmit', { n: toAdd.length })
                                    : t('core.managed_accounts.addAccount')
                            "
                            :loading="submitting"
                            :disabled="!canSubmit"
                            @click="submit"
                        />
                    </UiFormActions>
                </template>
            </UCard>
        </template>
    </UModal>
</template>

<style scoped>
@reference "~/assets/css/main.css";

.import-form {
    @apply flex flex-col gap-4;
}

.import-options {
    @apply flex flex-wrap items-end gap-4;
}

.preview-table {
    @apply max-h-48 overflow-y-auto border border-gray-200 dark:border-gray-700 rounded-lg text-sm;
}

.preview-table table {
    @apply w-full;
}

.preview-table thead {
    @apply sticky top-0 bg-gray-50 dark:bg-gray-800;
}

.preview-table th {
    @apply text-left px-3 py-1.5 text-gray-500 dark:text-gray-400 font-medium;
}

.preview-table tbody {
    @apply divide-y divide-gray-100 dark:divide-gray-800;
}

.preview-table td {
    @apply px-3 py-1.5 text-gray-700 dark:text-gray-300;
}
</style>
