---
name: test-site-geolocation
description: Run the authorized Rowdy Rewards test workflow in a connected Chromium browser by resolving an event venue, applying its coordinates in DevTools Sensors, evaluating displayed prerequisites, and verifying the resulting location-aware state. Use for Rowdy Rewards QA with Codex or Claude, not general geolocation testing.
---

# Rowdy Rewards Test

Use the user's live Chromium browser session because Rowdy Rewards may require authenticated state. Codex should use its connected browser integration. Claude Code should use Claude in Chrome with `--chrome`. Chrome, Edge, Brave, Arc, Vivaldi, and Opera are acceptable when the active agent can control them and their DevTools include Sensors. This skill is for the user-authorized Rowdy Rewards test environment. If the target is no longer `utrowdyrewards.com`, stop and ask whether the skill should be adapted before continuing.

## Inputs

Obtain or infer:

- The event to test. If the user does not name one, use the relevant upcoming event visible on the home page.
- The expected location-aware behavior, if the user states one.

Do not hard-code a venue or coordinates from an earlier run.

## Workflow

1. Open `https://utrowdyrewards.com/home`, select the event being tested, and open its detail page. Record the displayed venue and any explicit test prerequisites, such as an eligible time window, required action, or stay-late threshold.
2. Find the exact venue in Google Maps. Open its place page, right-click the intended point, and copy the latitude and longitude. Verify that the place name and city match the event before using the coordinates.
3. Return to the event tab. Open the browser's DevTools by right-clicking the page and choosing **Inspect**.
4. In DevTools, open **Customize and control DevTools**, choose **More tools**, then **Sensors**. Reuse the Sensors panel if it is already open.
5. Under **Location**, choose **Other...**. Split the copied `latitude, longitude` pair and enter each value into the matching field. Set **Accuracy** to 1 meter.
6. Reload the event page while DevTools remains open and wait for it to finish loading.
7. Evaluate every prerequisite displayed by the test page. Complete a prerequisite only when the page provides a clear action that is available in the authorized test flow. Do not invent completion, alter the clock, or claim a prerequisite passed when it did not. If a prerequisite cannot be satisfied, report it as the blocker.
8. Inspect the requested location-dependent UI or behavior and capture the observable result.
9. Report the event URL, simulated venue, coordinates, accuracy, prerequisite results, and final observed state. Keep expected and observed behavior distinct.
10. Set Sensors **Location** back to **No override** when testing is complete, unless the user explicitly asks to keep the override active for continued testing.

## Boundaries

- Stop after verification unless the user explicitly asks for a further action in the authorized test environment.
- Do not reuse coordinates solely because they appeared in the recording. Resolve them from the current target venue each time.
- If the venue search is ambiguous, verify the address or ask the user rather than guessing.
- If the page does not react after reload, check site location permission, confirm the override remains selected, and verify the coordinates before concluding the feature is broken.
- Claude Code browser automation is not supported through WSL. On Windows, run Claude Code natively and connect a supported Chromium browser.
