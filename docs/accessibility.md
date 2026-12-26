# Accessibility of the site

Target: WCAG 2.2 AA. This has not been audited or certified.

## Tested

- axe-core (WCAG 2.0, 2.1 and 2.2, A and AA) on the home, answer, example, draft, plans, plan form, settings and about screens, at desktop and phone sizes. No violations. These run in CI.
- Keyboard: submitting a question with Tab and Enter, and focus moving to the new answer.
- No sideways scrolling at 320 px wide with text at 125%.

## Built in

- Status is given in words and a shape as well as colour.
- The campus map has a text version of the same path beside it. The homepage drawing is hidden from screen readers.
- Results, errors and saved changes are announced through live regions.
- Buttons and fields are at least 44 px tall. Citation links are at least 24 px wide.
- Animation stops when reduced motion is requested. Borders remain in forced-colours mode.

## Not done

- No testing with people who use assistive technology, or by hand with VoiceOver, NVDA or TalkBack.
- Lighthouse was not run.
- Text at 200% was not tested automatically.
- The first check takes several seconds while the engine loads. It is announced, but it is slow on older phones.
