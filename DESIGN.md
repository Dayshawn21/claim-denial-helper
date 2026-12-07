---
name: Claim Denial Helper
description: A staff review tool where every value code copied from the record prints as a carbon impression.
colors:
  form-green: "#17463f"
  form-green-raised: "#1f5a51"
  rail-text: "#d5e4df"
  ground: "#f2f4f3"
  paper: "#ffffff"
  ink: "#1c1d21"
  muted: "#565b63"
  line: "#d5dad7"
  line-strong: "#b9c1bd"
  carbon: "#34379a"
  carbon-soft: "#e9e9f7"
  canary: "#f2d766"
  canary-edge: "#d9bd45"
  canary-ink: "#4a3b00"
  pink: "#efb0c1"
  pink-edge: "#d891a4"
  pink-ink: "#5b1a2c"
  no-copy: "#e3e6e4"
  good: "#1d6a44"
  good-bg: "#e4f1ea"
  bad: "#a3261b"
  bad-bg: "#fbeae8"
typography:
  display:
    fontFamily: "Public Sans, system-ui, Segoe UI, sans-serif"
    fontSize: "clamp(2rem, 3.4vw, 2.75rem)"
    fontWeight: 700
    lineHeight: 1.05
    letterSpacing: "-0.02em"
  carbon-figure:
    fontFamily: "Courier Prime, ui-monospace, Consolas, monospace"
    fontSize: "2.1rem"
    fontWeight: 700
    lineHeight: 1.1
  headline:
    fontFamily: "Public Sans, system-ui, Segoe UI, sans-serif"
    fontSize: "1.6rem"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Public Sans, system-ui, Segoe UI, sans-serif"
    fontSize: "1.05rem"
    fontWeight: 700
  body:
    fontFamily: "Public Sans, system-ui, Segoe UI, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.55
  carbon:
    fontFamily: "Courier Prime, ui-monospace, Consolas, monospace"
    fontSize: "0.9rem"
    fontWeight: 400
    lineHeight: 1.5
    fontFeature: "tnum"
  label:
    fontFamily: "Archivo Narrow, Arial Narrow, sans-serif"
    fontSize: "0.78rem"
    fontWeight: 600
    letterSpacing: "0.08em"
rounded:
  hairline: "2px"
  sheet: "4px"
  pill: "999px"
spacing:
  xs: "0.25rem"
  sm: "0.5rem"
  md: "1rem"
  lg: "1.5rem"
  xl: "2.5rem"
  copy-offset: "12px"
components:
  nav-item:
    backgroundColor: "{colors.form-green-raised}"
    textColor: "{colors.paper}"
    rounded: "{rounded.sheet}"
    padding: "0.5rem 0.625rem"
  chip-correct:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    padding: "0.1rem 0.55rem"
  chip-gather:
    backgroundColor: "{colors.canary}"
    textColor: "{colors.canary-ink}"
    rounded: "{rounded.pill}"
    padding: "0.1rem 0.55rem"
  chip-appeal:
    backgroundColor: "{colors.pink}"
    textColor: "{colors.pink-ink}"
    rounded: "{rounded.pill}"
    padding: "0.1rem 0.55rem"
  chip-none:
    backgroundColor: "transparent"
    textColor: "{colors.muted}"
    rounded: "{rounded.pill}"
    padding: "0.1rem 0.55rem"
  sheet:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sheet}"
    padding: "1.5rem 1.75rem"
  side-card:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sheet}"
    padding: "1.25rem 1.4rem"
  verbatim:
    backgroundColor: "{colors.carbon-soft}"
    textColor: "{colors.carbon}"
    typography: "{typography.carbon}"
    rounded: "{rounded.sheet}"
    padding: "0.75rem 0.9rem"
  status-pass:
    backgroundColor: "{colors.good-bg}"
    textColor: "{colors.good}"
    rounded: "{rounded.sheet}"
    padding: "0.45rem 0.75rem"
  status-fail:
    backgroundColor: "{colors.bad-bg}"
    textColor: "{colors.bad}"
    rounded: "{rounded.sheet}"
    padding: "0.45rem 0.75rem"
---

# Design System: Claim Denial Helper

## Overview

**Creative North Star: "The Carbon Copy"**

A category-standard review app (green sidebar shell, tables, white cards on a cool ground) printed like a multi-part business form. The shell and its captions are the printed form: form green, condensed caps. Anything code copied from the stored record (ids, codes, dates, amounts, computed deadline steps, verbatim policy text) arrives as a carbon impression in blue-violet monospace. The model's own prose stays in plain ink sans, so stored fact and generated text never look alike.

The copy-stock colours do real work. White, canary and pink are the three copies of the form and map one-to-one onto the three actions: white = correct, canary = gather, pink = appeal. On the review screen the verdict is the top sheet of a three-copy set, with the chosen action's copy showing behind it. When there is no decision the set is an empty, dashed form.

Density is that of a working staff tool: 15px body, hairline rules, 4px corners at most, one soft ambient shadow. Missing evidence is shown as plainly as present evidence, in the error red, never hidden.

**Key Characteristics:**
- Form-green shell and rules; cool off-white ground; white paper cards.
- Carbon blue-violet Courier Prime for every value code copied from the record.
- Copy-stock colours (white, canary, pink) reserved for the three actions.
- Archivo Narrow uppercase captions, like printed form labels.
- Hairline borders, 4px radius, one soft green-tinted shadow.
- Signature: the three-copy verdict stack.

## Colors

A muted institutional green and grey world with one ink colour (carbon) for record values and three stationery colours that mean exactly one action each.

### Primary
- **Form Green** (form-green): the sidebar fill, the 2px rules under page heads and section titles, and the colour of every caps caption. It is the printed form.
- **Raised Form Green** (form-green-raised): the active nav item on the green rail.

### Secondary
- **Carbon Blue-Violet** (carbon): record values in monospace, links, the cited-evidence dot, focus rings on light surfaces. Its meaning is "copied from the stored record by code".
- **Carbon Wash** (carbon-soft): background for inline `code` and verbatim policy text blocks.

### Tertiary (copy stock, action-bound)
- **White Copy** (paper, with ink edges): Correct the claim.
- **Canary Copy** (canary, edge canary-edge, text canary-ink): Gather documentation. Canary is also the text-selection colour and the focus ring on the green rail.
- **Pink Copy** (pink, edge pink-edge, text pink-ink): Appeal.
- **No Copy** (no-copy): the unfilled form behind a run with no decision.

### Neutral
- **Ground** (ground): page background behind cards.
- **Paper** (paper): cards, sheets, table surfaces, expanded evidence.
- **Ink** (ink): body text and headings.
- **Muted Slate** (muted): secondary text, captions in tables, "None / Not Recorded" placeholders (plain-language values are set in title case; identifiers stay as stored).
- **Hairline** (line) and **Strong Hairline** (line-strong): card borders, row rules, the white-copy chip edge and dashed empty states.
- **Rail Text** (rail-text): body text on the green rail.

### Status
- **Pass Green** (good on good-bg) and **Error Red** (bad on bad-bg): prose-check result, error notices, missing evidence (red text, hollow red dot).

### Named Rules
**The Carbon Rule.** Carbon blue-violet monospace means one thing: a value code copied from the stored record. Never set model prose, UI copy or headings in it, and never print a record value in plain sans.

**The Copy Stock Rule.** White, canary and pink are action colours, not decoration. Each appears only to mark its own action (chip, copy-set, copies list); no other component borrows them, except canary for selection and rail focus.

## Typography

**Display Font:** Public Sans (with system-ui, Segoe UI, sans-serif)
**Body Font:** Public Sans
**Label Font:** Archivo Narrow (with Arial Narrow, sans-serif)
**Carbon Font:** Courier Prime (with ui-monospace, Consolas, monospace)

**Character:** A plain civic sans for reading and verdicts, a narrow grotesque for printed form captions, and a typewriter mono that reads as a carbon impression. All three load through next/font.

### Hierarchy
- **Display**: the verdict on the top sheet only.
- **Carbon figure**: the computed redetermination deadline date.
- **Headline**: the page title (Saved runs; case id in carbon with the case title on its own line beneath it).
- **Title**: section titles (Evidence, Redetermination deadline, Responsibility), each underlined by a 2px form-green rule; 0.95rem inside side cards.
- **Body**: 15px reading text; model prose and verbatim text held to 72ch.
- **Carbon**: inline record values at 0.97em of their context; fact lines, deadline steps and verbatim blocks at about 0.84-0.9rem. Tabular figures.
- **Label**: uppercase caps captions for sub-section headings, table headers (0.76rem), meta-strip terms (0.74rem) and the rail badge (0.75rem). Chips use the same face at 0.82rem, mixed case, 0.03em tracking.

### Named Rules
**The Printed Caption Rule.** Uppercase is reserved for Archivo Narrow captions that label real content (a table column, a meta term, a section of evidence). Captions are form-green, never ink.

## Layout

A two-column shell: a 232px sticky form-green rail (brand, data source line, nav, synthetic-data badge pinned to the bottom) and a fluid main column padded `2rem clamp(1.5rem, 3vw, 3.5rem) 4rem`. Every page opens with a page head: headline plus a meta strip of caps terms and values, closed by a 2px form-green rule.

The run review uses a named-area grid: a fluid main column (verdict, then evidence) and a side column of `clamp(21rem, 26vw, 30rem)` (deadline, then responsibility), with a `clamp(2.5rem, 3vw, 4rem)` gutter. Vertical rhythm steps through 0.5, 1, 1.5 and 2.5rem; 2.5rem separates major blocks.

Responsive: at 1100px the review grid collapses to one column (verdict, deadline, evidence, responsibility). At 760px the rail becomes a wrapping top bar (the data source line is hidden, the badge moves right), main padding drops to 1rem, and citation rows move their caption under the id. Tables scroll horizontally inside their card.

## Elevation & Depth

Mostly flat paper on a tinted ground. One soft, green-tinted ambient shadow lifts paper surfaces (table card, generic card, the verdict sheet and an expanded evidence detail); side cards rely on hairlines alone. The only stacked depth is physical: the copy-set's offset sheets, which are layered paper, not a shadow.

### Shadow Vocabulary
- **Paper lift** (`box-shadow: 0 1px 2px rgb(23 70 63 / 0.06), 0 4px 12px rgb(23 70 63 / 0.05)`): the single shadow token; use it for paper that sits on the ground.

### Named Rules
**The Layered Paper Rule.** Depth comes from sheets stacked on sheets (the copy-set at 6px and 12px offsets) and from one ambient shadow. Do not add new shadow values.

## Shapes

Hairline 1px borders and a 4px corner everywhere (2px on inline code and focus rings). The one round form is the pill chip for actions in tables; the copies list on the verdict sheet uses the 4px tag shape. Dots are 0.6rem circles: filled carbon for cited and present, hollow red for missing. Empty and no-decision states use dashed hairlines.

## Components

### Navigation
- **Rail:** form-green fill, rail-text body, white brand in Archivo Narrow 700 at 1.2rem, a muted-green sub line.
- **Nav item:** raised-green fill, white 600 text at 0.92rem, 4px radius; hover deepens to a slightly lighter green. Focus rings on the rail are canary.
- **Badge:** outlined caps label pinned to the rail bottom, stating synthetic data.

### Chips (action)
- **Style:** pill, Archivo Narrow 600 at 0.82rem, 1px edge. Correct = white with strong-hairline edge; gather = canary; appeal = pink; no decision = dashed hairline, muted text.

### Cards / Containers
- **Corner Style:** 4px.
- **Background:** paper on ground.
- **Shadow Strategy:** paper lift for table and generic cards; hairline only for side cards.
- **Border:** 1px hairline.
- **Internal Padding:** 1.25rem 1.4rem for side cards, 1.5rem 1.75rem for the verdict sheet.

### Runs Table
Caps headers on a near-white band with sticky positioning, 0.7rem by 1rem cells, light row rules, a soft hover tint (120ms). The case id is a carbon link whose hit area spans the whole row. Costs right-aligned in carbon.

### Copy Set (signature)
The verdict is a paper sheet on top of two offset copies (6px and 12px). The chosen action's copy colour fills them, the deeper one mixed 55% toward the ground; correct uses white copies with ink edges; no decision shows dashed, unfilled copies. Inside: the display verdict, a numbered list of the three copies (counter in carbon mono, chosen one coloured), then outcome and status as carbon values.

### Cited Evidence Rows
Full-width disclosure rows between hairline rules: dot, carbon id, muted caption, chevron that rotates 180deg (200ms, ease-out-expo). The expanded detail slides out as the next sheet (260ms clip and 6px drop) with paper lift. Missing citations show a hollow red dot and a red caption.

### Facts and Verbatim
Facts are carbon mono lines on full-column ruled lines, text kept to 80ch; missing facts turn bold red. Verbatim policy text sits in a carbon-wash block at 72ch.

### Status and Notices
Notices are hairline paper boxes; errors switch to the red wash. The prose check result is a filled status pill-rectangle in pass green or error red.

## Do's and Don'ts

### Do:
- **Do** print every id, code, date, amount and computed step in carbon Courier Prime with tabular figures.
- **Do** keep model prose in Public Sans ink at 72ch, visibly unlike carbon facts.
- **Do** mark actions only with their copy stock: white = correct, canary = gather, pink = appeal.
- **Do** show missing evidence in error red with a hollow dot, as visibly as present evidence.
- **Do** close page heads and section titles with a 2px form-green rule.
- **Do** honour reduced motion: all animation and transition are removed under `prefers-reduced-motion`.

### Don't:
- **Don't** use canary, pink or the white-copy edge for anything but its action (canary selection and rail focus excepted).
- **Don't** set UI copy, headings or model output in the carbon mono or carbon colour.
- **Don't** exceed the 4px corner on containers or add shadows beyond the single paper lift.
- **Don't** introduce uppercase outside Archivo Narrow captions that label real content.
