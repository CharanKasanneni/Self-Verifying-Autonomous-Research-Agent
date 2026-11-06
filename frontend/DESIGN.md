# Design: research agent web app

This file gives the visual rules for the web app. All pages must obey these rules. The CSS tokens are in `src/styles/tokens.css`. The base styles are in `src/styles/base.css`.

## 1. Direction: "the reeded glass"

The app shows the work of a research agent. Two layers make the page:

- **The field.** A soft, motion-blurred colour field in sky blue with a hot pink core, under a fine vertical reeded-glass texture. It stays fixed behind every page. It is the one bold element. A scrim darkens it, so that white text on it passes AA.
- **The sheets.** Solid white panels for all reading content: the form, the answer, claims, passages, tables, and charts. Long text is never on the field or on glass.

Between the two: **glass**. A frosted panel with white text for short items that stay beside the work: the run facts and the page navigation.

- Page titles stand on the field: very large, light (weight 300), white, at the left.
- Pink means "this is the current thing or the main action": the Ask button, the active page dot, the current step, the selected citation, the agent row in charts. Pink is about 10% of the page. Do not use it for decoration.

Do not use:
- Lighter tints of sky blue in the field (white text fails on them). Pink text on blue (1.2:1).
- Glass for long text. Grids of identical cards.
- Labels in all capitals. Tracked-out small labels above each heading.
- A monospace face for small data labels. Arrows added to the end of link or button text.
- Emoji as icons.

## 2. Type

| Role | Face | Source |
|---|---|---|
| Page titles, headings, controls, navigation, tables, numbers, badges | Hanken Grotesk (weights 300, 400, 500, 600) | Google Fonts |
| Reading text: leads, the question, the answer, claims, passages, notes | Newsreader (optical sizes 6 to 72, weights 400, 500, 600, italic 400) | Google Fonts |
| Fallback sans | system-ui, "Segoe UI", Roboto, sans-serif | System |
| Fallback serif | Georgia, "Times New Roman", serif | System |

Rules:
- Use the serif for text that a person reads. Use the sans for text that a person operates or compares, and for titles.
- Page titles (`h1`) use weight 300 and tight letter spacing (-0.03em). The Ask title uses `--display`. Other pages use `--display-s`.
- Use `font-variant-numeric: tabular-nums` for all counts, times, and scores.
- Use sentence case for all headings, buttons, and labels.
- Do not make one word in a heading a different color, weight, or style.

Type scale (base 1rem = 16 px):

| Token | Size | Use |
|---|---|---|
| `--step--1` | 0.8125rem | Footnote numbers, small notes |
| `--step-0` | 1rem | Controls, tables (sans) |
| `--step-1` | 1.125rem | Body text (serif), line height 1.65 |
| `--step-2` | 1.4rem | Small headings, run ids |
| `--step-3` | 1.75rem | Section headings (`h2`, weight 400) |
| `--step-4` | 2.25rem | The question (title) on a wide screen |
| `--display-s` | 2.25 to 3.75rem | Page titles |
| `--display` | 2.75 to 5.25rem | The Ask page title |

Line length: the reading column is 68ch maximum (`--measure`). Serif text has line height 1.65. Sans text has line height 1.5. Headings have line height 1.12 or less.

## 3. Palette

The user set the palette: sky blue `#0593C6` (60%, the field), white `#FCFFFF` (30%, the sheets), hot pink `#D83995` (10%, the accent).

| Token | Light | Dark | Use |
|---|---|---|---|
| `--field` | `#0593C6` | `#035272` | Field base |
| `--field-deep` | `#046F98` | `#022F45` | Deep areas of the field |
| `--field-pink` | `#D83995` | `#A8286F` | The pink core of the field |
| `--scrim` | `#021C2E` at 25% | at 35% | Darkens the field for white text |
| `--glass` | `#03202F` at 42% | `#021420` at 50% | Glass panel fill (with an 18 px backdrop blur) |
| `--on-field`, `--on-field-2` | `#FCFFFF`, `#D4ECF6` | same | Text on the field and on glass |
| `--sheet` | `#FCFFFF` | `#0C1F2B` | Sheets, inputs, popovers |
| `--paper` | `#EEF6F9` | `#08161F` | Quiet fills in a sheet |
| `--ink` | `#0E2A3B` | `#E3F1F7` | Main text on a sheet |
| `--ink-2` | `#3B5666` | `#A9C3CF` | Secondary text |
| `--ink-3` | `#557080` | `#86A2AF` | Quiet text, times |
| `--rule` | `#D3E3EA` | `#1F3A49` | Lines and borders |
| `--accent` | `#036C94` | `#6CC8EE` | Links and citation numbers on a sheet (sky blue, darker for AA) |
| `--accent-soft` | `#E3F3FA` | `#10303F` | Quiet accent fill (hover and selected rows) |
| `--focus` | `#036C94` | `#6CC8EE` | Focus ring on a sheet (white on the field and on glass) |
| `--glass-light` | `#FCFFFF` at 16% | at 10% | Light fill of glass controls |
| `--glass-edge` | `#FCFFFF` at 26% | at 18% | 1 px edge of glass panels |
| `--shadow-sheet` | soft, blue-tinted | darker | Shadow of sheets |
| `--pink` | `#D83995` | `#D83995` | Brand pink: the active-page dot, the current-step dot, marks, the field core, the agent row in charts |
| `--pink-hover` | `#C02A80` | `#C02A80` | The Ask button (white text 5.4:1) |
| `--pink-press` | `#A82470` | `#A82470` | The Ask button on hover |
| `--pink-ink` | `#B02470` | `#F08CC6` | Pink text on a sheet (hover of a run link) |
| `--mark` | `#D83995` | `#F08CC6` | The 3 px pink band under the current item |
| `--agent` | `#D83995` | `#F08CC6` | The agent row in charts |
| `--supported` | `#1D6B45` | `#6CC795` | Supported claims, "Answered" |
| `--not-supported` | `#8A5A00` | `#E2B256` | Not supported claims, "Partial" |
| `--contradicted` | `#A7271F` | `#F08A80` | Contradicted claims, errors |
| `--neutral` | `#55606E` | `#A3ACB9` | "Abstained", "Not checked" |

Each status color has a `-bg` token: the same hue at a very low strength, for the badge fill and banners.

Contrast (measured, light theme): white on the field with the scrim 5.2:1, white on glass 6.7:1, `--on-field-2` on glass 5.5:1, `--ink-3` on a sheet 5.2:1, `--accent` on a sheet 5.8:1. White on `#D83995` is 4.2:1, so brand pink is not a text background. The Ask button uses `--pink-hover` (`#C02A80`): white on it is 5.4:1 (AA at any size). The lead text under a page title is white (`--on-field`); `--on-field-2` is only for text on glass. All text colors on a sheet pass AA in both themes.

In glass and in the page head, the ink tokens get the white values (`--ink: var(--on-field)` and so on). Thus a shared part (for example the timeline) is correct on a sheet and on glass.

The light theme is the first theme. The dark theme comes from `prefers-color-scheme: dark`: the field is deeper, the sheets are dark blue, and the sheets get a 1 px `--rule` border.

## 4. Spacing and layout

Spacing scale (base 4 px): `--space-1` 4 px, `--space-2` 8 px, `--space-3` 12 px, `--space-4` 16 px, `--space-5` 24 px, `--space-6` 32 px, `--space-7` 48 px, `--space-8` 64 px, `--space-9` 96 px.

Layout:
- The page is left aligned. Do not center the text of a section.
- The top bar is not sticky, because white text must not scroll over a white sheet. The name is at the left, the page links are in a frosted pill at the center, and a round glass GitHub button is at the right (only when a repo URL is set). At 360 px it stays one line: the name shows as the logo only.
- Ask page: one column at all widths: the title, the lead, the form sheet (with the live steps after Ask), and the answer. The page keeps the base `.page` layout (centred, `--page-max`, the page gutter), so its left edge is the same as the left edge of the top bar at every width. Each child of the page has a 64rem maximum width (`.page.ask > *`). The Method page does the same (`.page.method > *`). A page does not set its own `margin-inline`.
- Run page, wide screen: the glass facts panel (`--rail`, 15rem) at the left, the data sheet at the right. While the run loads, or when it does not load, there is no panel: the head and the data sheet use the full width.
- Run page, narrow screen (less than 960 px): one column. The glass panel comes before the data sheet.
- Phone (360 px): the page gutter is 16 px. No horizontal scroll. Tables scroll in their own box.
- New page content (for example the Method page) goes on a `.sheet`. Only the page head (`.page-head`) stands on the field.

Corners and shadows:
- `--radius-pill` for buttons, the navigation, the depth choice, and chips. `--radius-l` (22 px) for sheets and glass panels. `--radius-m` (14 px) for the question box and popovers. `--radius-s` (6 px) for badges and small boxes.
- Sheets have `--shadow-sheet`. Popovers have `--shadow-pop`. Nothing else has a shadow.
- In a sheet, use a 1 px `--rule` line to separate parts. Do not put each item in its own card.

## 5. Focus

- Every control shows a visible focus ring with `:focus-visible`: 2 px solid `--focus`, offset 2 px. `--focus` is `--accent` on a sheet and white on the field and on glass.
- Do not remove the focus ring.

## 6. Motion

- One orchestrated moment: on page load, the field slides in from the left and its horizontal blur relaxes (1.1 s, ease-out).
- When a new step arrives in the timeline, the pink band sweeps under the step name (240 ms).
- While the agent works, the thinking word changes and shimmers (section 11). This is the only motion that runs without an action, and it stops when the answer comes.
- Motion that answers an action is permitted: a popover opens (120 ms fade), a row expands (160 ms).
- Do not animate a section when it comes into view. Do not animate cards on hover.
- With `prefers-reduced-motion: reduce`, all motion stops.

## 7. Status badges

A badge always has a glyph and a word. The color is extra. It is never the only signal.

| Status or label | Glyph | Word | Color |
|---|---|---|---|
| answered | ✓ | Answered | `--supported` |
| partial | ◐ | Partial | `--not-supported` |
| abstained | – | Abstained | `--neutral` |
| error | ✕ | Error | `--contradicted` |
| supported | ✓ | Supported | `--supported` |
| not_supported | ? | Not supported | `--not-supported` |
| contradicted | ✕ | Contradicted | `--contradicted` |
| null label | – | Not checked | `--neutral` |
| dev split | (none) | Dev — for tuning, not final results | `--not-supported` |
| test split | (none) | Test | `--supported` |

Style: sans, `--step--1`, weight 600, sentence case. 1 px border in the status color, fill in the status `-bg` color, text in the status color, `--radius-s`, padding 2 px 8 px. The glyph has `aria-hidden="true"`; the word is the accessible name.

## 8. Citations

- A citation is a footnote number in superscript after the claim text: sans, `--step--1`, weight 600, `--accent` color, no underline.
- Numbers start at 1 and follow the order of the first use in the answer.
- The number is a button. Hover or click opens a popover under it with the source title and the URL. Escape closes it.
- The selected number gets the pink mark.
- The source list under the answer is a numbered note list, like the notes at the end of a paper: number, title, the URL host in `--ink-2`.
- Links open only `http` and `https` URLs, with `target="_blank"` and `rel="noopener noreferrer"`.

## 9. Timeline

- The timeline is a horizontal row. This is its own layout in `base.css` (`.timeline`), not a rule of one page: each step has its node at the top, and a 1 px `--rule` line joins each node to the next. The row wraps (two steps for each line under 560 px). The Ask page puts it in `.ask-steps`, which gives only the margin, the rule, and the short pink segment.
- Each step has: a small node (8 px circle) at its top, the step name in plain words (sans, weight 500), then the claim and passage counts and the time (sans, `--ink-2`, tabular figures).
- Step names: "Planning", "Searching sources", "Checking for gaps", "Writing claims", "Verifying claims", "Done".
- The current step: the node is a pink dot with a soft ring, the name has the pink mark.
- A done step: the node is filled with `--ink-3`.
- The list has `aria-live="polite"` so that a screen reader reads each new step.
- The Method page diagram uses the same step names. Its labels come from `stepLabel` over `STEP_ORDER` (both in `Timeline.tsx`). The diagram has the six steps in one column and two loops back to "Searching sources": a loop at the left from "Checking for gaps" (label "Facts missing") and a loop at the right from "Verifying claims" (label "Claim not supported"). The "Verifying claims" node has a 3 px pink line. At 375 px the diagram scales to about 0.87, so all text is 13 px or more. The aria-label names both loops.
- The Method page text about the queries and gap rounds must match `DEPTHS` in `backend/live.py`: Quick 2 queries and no gap rounds; Standard 3 queries and up to 2 gap rounds; Deep 4 queries, up to 2 gap rounds, and 8 passages (top_k) instead of 5. A benchmark run uses the standard settings.

## 10. Text and words

- All page text is in ASD-STE100 Simplified Technical English: short sentences, active voice, simple words.
- Buttons say what they do: "Ask", "Show passage", "Open run".
- Errors say what occurred and what to do. They do not apologize.
- An empty state tells the user the next action.

## 11. Ask page parts

These rules were added with the Ask page. They extend sections 4, 7 and 8.

- **Question box.** A serif text box (`--step-2`) on `--sheet`, with a 2 px `--ink-3` line at the bottom. The line becomes `--accent` on focus. The box reads like the title of a paper that is not written yet. A counter under it shows "N of 500 characters" in tabular figures.
- **Form sheet.** The form is a white sheet on the field.
- **Depth choice.** Three radio buttons in one pill on `--paper`. The chosen option is a white pill with a 1 px `--accent` ring and a heavier word (600). Pink is for the Ask button only.
- **Order.** One column at all widths: the title, the form sheet, then the answer. The live step list is in the form sheet, under the depth choice, after a thin rule with a short pink segment. It shows only after Ask. Before the first question there is no step list.
- **Thinking word.** While the agent works, the pending sheet shows one playful word ("Spelunking…", "Marinating…"), like the status words of a chat assistant. The word set fits the current step (`THINKING_WORDS` in `ThinkingWord.tsx`). The word changes every 2.5 s, comes in with a short rise, and has a pink light that moves across it. With reduced motion, the word still changes but does not move. A screen reader does not read the word (`aria-hidden`): the step list reads each step.
- **Answer sheet.** One `.sheet` (white, `--radius-l`, `--shadow-sheet`). The question is the title (`--step-3`, `--step-4` on a wide screen). Sections in the sheet ("Answer", "Claims and checks", "Contradictions", "Sources") are separated by a 1 px `--rule` line. While the agent works, the pending sheet has a dashed `--rule` border, and the waiting step node is dashed.
- **Banners.** A banner is a reviewer's note: a 3 px line at the left in the status color, the status `-bg` fill, a title with a glyph and a word in the status color, and text in `--ink`. Corners: `--radius-s` at the right only. Use it for "Not enough evidence", the time-limit note, errors, and the read-only notice.
- **Claim table.** Columns: number, claim (serif), check (badge), sources (numbers and a "Show passage" toggle). The toggle is a link-style button. The open row shows, on `--paper`, each source title, the host link, and the passage text. Under 600 px each claim is a block: the claim text, then the badge and the sources on one line.
- **Contradictions.** The description in serif, then the two sources side by side (one column under 560 px). Each side has a 3 px `--contradicted` line at the top, the words "Source A" or "Source B", the source, and its passage text.
- **Passage text.** A quote block: serif `--step-0`, the line breaks of the passage (`white-space: pre-line`), and a 2 px `--rule` line at the left. The page shows at most 1,200 characters and adds "…" and a note when it cuts the text. The Sources end-note list does not show passage text.
- **Citation popover.** Under 560 px the popover takes the width of the paragraph. At 560 px and more, a script moves it left when it would go past the window edge. A click pins one popover; a hover over a different number opens a second one and does not close the pinned one.
- **Ask button and read-only.** The Ask button stays off until the config loads (or fails). After Stop, the focus goes to the Ask button.
- **Error notes.** Under the error message, one note tells what to do for that kind of error (connection, bad question, busy, read-only, internal error, quota). When the message already tells it, there is no note.
- **Colophon.** At the foot of the answer: search providers, LLM calls, and the time, as label-over-value pairs in a row that wraps.

## 12. Benchmarks parts

These rules were added with the Benchmarks pages.

- **Run list.** One white sheet with `--rule` lines between rows (not cards). Each row: the run id as a sans link (`--step-2`, weight 400, `--pink-ink` on hover), the split badge, one line of facts (dataset, questions, systems), one quiet line of models, and the date in `--ink-3` tabular figures.
- **Split badge text.** The dev badge says "Dev — for tuning, not final results" (the Task 6 text, also in section 7).
- **Empty state.** A serif line "No scored runs yet", one sentence, and the commands in a code box on `--sheet`.
- **Run page.** The run title and the back link stand on the field. All run data is on one sheet. The glass rail holds the run facts (label over value) and links to the parts of the page. The reading column is wider than the measure on this page, because the tables are wide. Serif notes under each section heading tell the reader how to read the part.
- **CI chart data.** The charts use `scores.common.systems` (the questions that every system finished), as report.md does. If the run has no common scores, they use `scores.systems`. The note under "Scores" tells which, with the number of questions. The Cost table uses `scores.systems`.
- **CI chart.** Hand-made SVG at the real pixel width of its box (no scaling of text). One row for each system: the dot (r 5) is the mean, the line with end caps is the 95% interval. Grid lines at 0, 0.25, 0.5, 0.75, 1 in `--rule`, tick text in `--ink-3`. The agent row is `--agent` (pink) with a heavier label; the baselines are `--ink-2`. The value "0.600 [0.30, 0.90]" is at the right of the row on a wide chart, or on a line above the row (with the system name) under 440 px. An end that is out of the domain has an arrow (an open chevron) at the plot edge, not a cap. The n shows under the chart. A screen reader gets the same numbers in a hidden table. Charts are one column, two columns at 1200 px and more. A metric with no data for any system is not shown.
- **Hypotheses.** The rows and the verdicts come from the server (`run.hypotheses`, made by report.py). The page does not compute a verdict. If the field is missing, the page tells the user that the report.md file has the table.
- **Table scroll boxes.** A box that scrolls a wide table can get the keyboard focus (`tabindex="0"`, `role="region"`, a label), so that a keyboard user can scroll it.
- **Verdict badges.** Supported: ✓ in `--supported`. Not supported: ✕ in `--contradicted`. Inconclusive: ~ in `--not-supported`. No data: – in `--neutral`. The word is always there.
- **Question drill-down.** A numbered list of `<details>` rows. The summary has a caret (▸ closed, ▾ open), the number, the question in serif, and one status badge for each system with the system name. The open row shows the gold answers, then one `--sheet` box for each system. An error result has a 3 px `--contradicted` line at the left and an error banner with the error text. A check box filters the list to the questions with an error.
