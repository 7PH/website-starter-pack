// ⚠️ STARTERPACK CORE — DO NOT MODIFY. This file is managed by the starterpack.

import { chromium, type FullConfig } from '@playwright/test';

// Loads the home page once before the tests: a cold dev server (always the case on CI) compiles every module on that
// first load, which can take longer than a test's timeout on a 2 vCPU runner.
export default async function globalSetup(config: FullConfig) {
    const baseURL = config.projects[0]?.use.baseURL;
    if (!baseURL) return;
    const browser = await chromium.launch();
    try {
        const page = await browser.newPage();
        await page.goto(baseURL, { timeout: 180_000 });
    } finally {
        await browser.close();
    }
}
