// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import { describe, expect, it } from 'vitest';
import { changedCustomData, copyCustomData } from '~/utils/custom-data';

describe('changedCustomData', () => {
    const loaded = { theme: 'dark', phone: null as string | null, prefs: { sound: true } };

    it('leaves out what was not edited', () => {
        expect(changedCustomData(copyCustomData(loaded), loaded)).toEqual({});
        expect(changedCustomData({ ...copyCustomData(loaded), theme: 'light' }, loaded)).toEqual({ theme: 'light' });
    });

    it('sees a nested value changed in place', () => {
        const edited = copyCustomData(loaded);
        edited.prefs.sound = false;
        expect(changedCustomData(edited, loaded)).toEqual({ prefs: { sound: false } });
    });

    it('sends every field when nothing was loaded', () => {
        expect(changedCustomData({ theme: 'dark' }, copyCustomData(null))).toEqual({ theme: 'dark' });
    });
});
