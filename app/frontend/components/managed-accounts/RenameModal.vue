<!-- ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack. -->

<script lang="ts" setup>
const props = defineProps<{
    title: string;
    label: string;
    name: string;
    /** Saves the new name. An error message keeps the window open and shows it. */
    save: (name: string) => Promise<string | undefined>;
}>();
const emit = defineEmits<{ close: [] }>();

const { t } = useI18n();
const newName = ref(props.name);
const error = ref('');
const isSaving = ref(false);
watch(newName, () => (error.value = ''));

async function submit() {
    const name = newName.value.trim();
    if (!name || isSaving.value) return;
    if (name === props.name) return emit('close');
    isSaving.value = true;
    error.value = (await props.save(name)) ?? '';
    isSaving.value = false;
    if (!error.value) emit('close');
}
</script>

<template>
    <UModal open @update:open="$emit('close')">
        <template #content>
            <UCard>
                <template #header>
                    <UiModalHeader :title="title" @close="$emit('close')" />
                </template>

                <form @submit.prevent="submit">
                    <UFormField :label="label" :error="error || undefined" required>
                        <UInput v-model="newName" autofocus :maxlength="255" class="w-full" />
                    </UFormField>
                    <button type="submit" class="hidden" tabindex="-1" aria-hidden="true" />
                </form>

                <template #footer>
                    <UiFormActions>
                        <UButton
                            color="neutral"
                            variant="outline"
                            :label="t('core.common.cancel')"
                            @click="$emit('close')"
                        />
                        <UButton
                            :label="t('core.managed_accounts.save')"
                            :loading="isSaving"
                            :disabled="!newName.trim()"
                            @click="submit"
                        />
                    </UiFormActions>
                </template>
            </UCard>
        </template>
    </UModal>
</template>
