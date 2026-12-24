#!/bin/bash
# Build the dashboard, then test its logic and click through it in a real browser.
# The browser is needed once: cd frontend && PLAYWRIGHT_BROWSERS_PATH=.browsers npx playwright install --only-shell chromium
cd "$(dirname "$0")/../frontend" || exit 1
npm run build --silent >/dev/null || exit 1
npm test --silent || exit 1
node e2e/pages.mjs "$@"
