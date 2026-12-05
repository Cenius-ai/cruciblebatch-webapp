# CrucibleBatch — design direction

Committed direction for this build. Everything the CLI prints follows it; the
tokens live in code as `THEME` / `Style` in `cruciblebatch.py` so the palette and
type decisions have one source of truth.

| Token | Value | Used for |
| --- | --- | --- |
| Archetype | `cli` | A terminal product. No web UI, no server, no fake dashboard. |
| Style family | calm — precise | Quiet default text; the numbers carry the weight. |
| Accent (one) | `oklch(0.58 0.12 162)` / `#1a9064` (`rgb(26, 144, 100)`) | The single primary status colour: `PASS`, the running-average figure, the `saved.` confirmation. Rendered as 24-bit ANSI `38;2;26;144;100`. |
| Fail | `rgb(206, 92, 80)` | The one opposing status, `FAIL`. |
| Warn | `rgb(214, 158, 62)` | The below-minimum warning line. |
| Muted | `rgb(124, 134, 130)` | Footer hints, `pending`. |
| Type family | system `monospace` | Terminal-native; no font is loaded or downloaded. |
| Density | compact | Column tables, no blank line between rows, one blank line between blocks. |
| Surface | terminal dark | The only honest CLI surface: the operator's own dark terminal. No background colour is emitted, so it inherits the operator's theme; every colour above is a foreground colour chosen to sit on a dark neutral. |
| Shape language | monospace, no chrome | No boxes, no borders around the output; alignment and `-` rules do the grouping. |
| Separators | ASCII rules (`---`, `====`) | Box-drawing-free so the output stays safe in any terminal, pipe or log file. |

## Layout skeleton (committed, do not drift)

```
CrucibleBatch  <what this run is>          <- title line, one per command
data file       ~/.cruciblebatch.json      <- where the state went, always
                                           <- blank line
<label>  <value> ...                       <- aligned key/value block (charge)
  or
 ID  ALLOY  TARGET ...                     <- aligned columns + rule (log, checklist)
<rule>
<one-line outcome>                         <- PASS/FAIL, running average, next command
```

* **Help first.** `--help` opens with the four verbs, the alloy table, the state
  file path, the exit codes and copy-paste examples — the recorder's and a new
  operator's first frame.
* **Aligned columns, never a card grid.** Every table is one `render_table` call
  with explicit per-column alignment (`left` for ids and names, `right` for kg,
  °C and ratios).
* **One accent for primary status.** `PASS` is the accent; `FAIL` is the red; the
  warning is amber. Each is always accompanied by the word (`pass`, `fail`,
  `pending`), so no signal is colour-only, and `--no-color` / `NO_COLOR` /
  `TERM=dumb` / a pipe drop colour entirely without changing the text.
* **Every screen is one command's output**, and every outcome ends with the next
  command to type — the CLI's version of a call to action.

## Content rules

* Real units only: `kg` and `°C`, one decimal for weights, whole degrees for
  targets, two decimals for ratios.
* Real alloy names and real gate names (tap, ladle, mold) — no placeholder text.
* Error text states the cause and the fix (`hint:`), never a stack trace, and
  always goes to stderr with a non-zero exit code.
