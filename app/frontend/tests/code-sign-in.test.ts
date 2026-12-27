// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils';
import { createPinia, setActivePinia } from 'pinia';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as vue from 'vue';
import { STORAGE_OPEN_AS_PREVIOUS_KEY, useAuth } from '~/stores/useAuth';
import { useAccessCode } from '~/composables/useAccessCode';
import * as fullCode from '~/utils/full-code';
import * as errors from '~/utils/errors';

const route = vue.reactive({ hash: '', params: { token: 'group' } });
const router = { push: vi.fn(), replace: vi.fn(async (to: { hash: string }) => void (route.hash = to.hash)) };
const post = vi.fn();
const navigateTo = vi.fn();
const session = (id: number, groupId: number | null, ownerId: number | null = null) =>
    ({ user: { id, managed_account_group_id: groupId }, token_parsed: { parent_user_id: ownerId } }) as UserTokenUpdate;

// What Nuxt imports by itself
const globals: Record<string, unknown> = {
    ...vue,
    ...fullCode,
    ...errors,
    useAuth,
    useAccessCode,
    navigateTo,
    definePageMeta: () => {},
    usePageTitle: () => {},
    useI18n: () => ({ t: (key: string) => key.split('.').pop() }),
    useRoute: () => route,
    useRouter: () => router,
    useApi: () => ({ post, get: async () => ({ group_name: 'Group', members: [{ managed_account_id: 7 }] }) }),
    useToastHelpers: () => ({ showError: vi.fn() }),
    usePickerLink: () => ({ read: () => ({ token: 'group', lastAccountId: 7 }), write: vi.fn() }),
};
for (const [name, value] of Object.entries(globals)) vi.stubGlobal(name, value);
vi.stubGlobal('useCodeSignIn', (await import('~/composables/useCodeSignIn')).useCodeSignIn);
const CodePage = (await import('~/pages/c/index.vue')).default;
const GroupPage = (await import('~/pages/c/[token].vue')).default;

const CodeForm = {
    name: 'CodeForm',
    props: ['modelValue', 'error'],
    emits: ['submit', 'update:modelValue'],
    template: '<i />',
};
const SwitchWarning = { name: 'SwitchWarning', emits: ['confirm'], template: '<i />' };
async function open(page: vue.Component) {
    const stubs = { ManagedAccountsCodeForm: CodeForm, ManagedAccountsSwitchWarning: SwitchWarning };
    const wrapper = mount(page, {
        global: { stubs: { ...stubs, UIcon: true, UButton: true, EmptyState: true, ManagedAccountsCodeLink: true } },
    });
    await flushPromises();
    return wrapper;
}
async function type(wrapper: Awaited<ReturnType<typeof open>>, text: string) {
    const form = wrapper.findComponent(CodeForm);
    form.vm.$emit('update:modelValue', text);
    form.vm.$emit('submit');
    await flushPromises();
}
const refusal = (status: number) => Object.assign(new Error('refused'), { status });
const sent = () => post.mock.calls.map(([, body]) => body);

enableAutoUnmount(afterEach);
beforeEach(() => {
    localStorage.clear();
    setActivePinia(createPinia());
    vi.clearAllMocks();
    post.mockResolvedValue(session(4821, 7));
    route.hash = '';
    window.location.hash = '';
});

describe('/c', () => {
    it('signs in with a typed code', async () => {
        await type(await open(CodePage), ' 482l k7p2m9a');
        expect(sent()).toEqual([{ managed_account_id: 4821, code: 'k7p2m9a' }]);
        expect(router.push).toHaveBeenCalledWith('/');
    });

    it('signs in without the dash', async () => {
        await type(await open(CodePage), '4821K7P2M9A');
        expect(sent()).toEqual([{ managed_account_id: 4821, code: 'K7P2M9A' }]);
    });

    it.each([401, 429])(
        'tries the older length when the first reading gets a %i, then says why it failed',
        async (status) => {
            post.mockRejectedValueOnce(refusal(status));
            const wrapper = await open(CodePage);
            await type(wrapper, '4821289ZZ');
            expect(sent()).toEqual([
                { managed_account_id: 48, code: '21289ZZ' },
                { managed_account_id: 4821, code: '289ZZ' },
            ]);
            expect(router.push).toHaveBeenCalledOnce();
            expect(wrapper.findComponent(CodeForm).props('error')).toBe('');

            // The last one counts: the first may be someone else's account, locked.
            post.mockRejectedValueOnce(refusal(status)).mockRejectedValueOnce(refusal(401));
            await type(wrapper, '4821289ZZ');
            expect(wrapper.findComponent(CodeForm).props('error')).toBe('signInFailed');
        },
    );

    it('asks for the whole code without calling the API', async () => {
        const wrapper = await open(CodePage);
        await type(wrapper, 'K7P2M9A');
        expect(wrapper.findComponent(CodeForm).props('error')).toBe('notFullCode');
        expect(post).not.toHaveBeenCalled();
    });

    it('signs in with a link, its code out of the address first', async () => {
        route.hash = '#4821-K7P2M9A';
        post.mockImplementation(async () => {
            expect(route.hash).toBe('');
            return session(4821, 7);
        });
        await open(CodePage);
        expect(sent()).toEqual([{ managed_account_id: 4821, code: 'K7P2M9A' }]);
        expect(router.push).toHaveBeenCalledWith('/');
    });

    it('cleans an unreadable link too, and says what is missing', async () => {
        route.hash = '#4821-';
        const wrapper = await open(CodePage);
        expect(route.hash).toBe('');
        expect(wrapper.findComponent(CodeForm).props('error')).toBe('notFullCode');
    });

    it('asks before replacing another account, the code already out of the address', async () => {
        useAuth().saveUserToken(session(1, null));
        route.hash = '#4821-K7P2M9A';
        const wrapper = await open(CodePage);
        expect(route.hash).toBe('');
        expect(post).not.toHaveBeenCalled();

        wrapper.findComponent(SwitchWarning).vm.$emit('confirm');
        await flushPromises();
        expect(sent()).toEqual([{ managed_account_id: 4821, code: 'K7P2M9A' }]);
    });

    it('drops the owner\'s kept session when it ends "open as", without asking', async () => {
        const auth = useAuth();
        auth.saveUserToken(session(1, null));
        auth.startOpenAs(session(9, 7, 1));
        route.hash = '#4821-K7P2M9A';
        await open(CodePage);
        expect(auth.user?.id).toBe(4821);
        expect(auth.isOpenAsManagedAccount).toBe(false);
        expect(localStorage.getItem(STORAGE_OPEN_AS_PREVIOUS_KEY)).toBeNull();
    });
});

describe('/c/[token]', () => {
    it('takes the short code of the picked name, or a full code naming someone else', async () => {
        const wrapper = await open(GroupPage);
        await type(wrapper, 'K7M4P');
        await type(wrapper, '4821-K7P2M9A');
        await type(wrapper, '28 9ZZ');
        expect(sent()).toEqual([
            { managed_account_id: 7, code: 'K7M4P' },
            { managed_account_id: 4821, code: 'K7P2M9A' },
            { managed_account_id: 7, code: '28 9ZZ' },
        ]);
    });

    it('takes a full code without its dash, or else a longer code of the picked name', async () => {
        const wrapper = await open(GroupPage);
        await type(wrapper, '4821K7P2M9A');
        await type(wrapper, '21P2M9A');
        await type(wrapper, 'K7P2M9AXYZ');
        expect(sent()).toEqual([
            { managed_account_id: 4821, code: 'K7P2M9A' },
            { managed_account_id: 7, code: '21P2M9A' },
            { managed_account_id: 7, code: 'K7P2M9AXYZ' },
        ]);
    });

    it('hands an old personal link over to /c', async () => {
        window.location.hash = '#a=4821&code=K7M4P';
        await open(GroupPage);
        expect(navigateTo).toHaveBeenCalledWith('/c#4821-K7M4P', { replace: true });
    });
});
