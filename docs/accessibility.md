# Accessibility of the site

Target: WCAG 2.2 AA. This has not been audited or certified.

## Tested

- axe-core (WCAG 2.0, 2.1 and 2.2, A and AA) on the home, answer, example, draft, plans, plan form, settings and about screens, at desktop and phone sizes. No violations. These run in CI.
- Keyboard: submitting a question with Tab and Enter, and focus moving to the new answer.
- Lighthouse 12 on the live homepage, one run each on 26 December 2026: accessibility 100 on phone and desktop, performance 98 and 100. It checks only part of WCAG.
- No sideways scrolling at 320 px wide with text at 125%.

## Built in

- Status is given in words and a shape as well as colour.
- The campus map has a text version of the same path beside it. The homepage drawing is hidden from screen readers.
- Results, errors and saved changes are announced through live regions.
- Buttons and fields are at least 44 px tall. Citation links are at least 24 px wide.
- Animation stops when reduced motion is requested. Borders remain in forced-colours mode.

## Not done

- No testing with people who use assistive technology, or by hand with VoiceOver, NVDA or TalkBack.
- Text at 200% was not tested automatically.
- The first visit downloads about 15 MB, because the engine runs in the browser. The first check takes several seconds. It is announced, but it is slow on older phones and costly on metered data.
