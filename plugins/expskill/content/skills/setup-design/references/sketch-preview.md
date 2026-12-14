# Build brand identity

A distinctive UI comes from the choices the project already made, or the ones the user makes now. Every answer below feeds `design-guidelines.md`.

## Brainstorm the identity

(ONLY for a new project, or when the user picks start over in Keep or change) Load the `$brainstorm` skill. The idea is the brand identity of the project, and the brief has to answer every `user` question below.

## Sketch 3 directions

(ONLY after Brainstorm the identity) Pick 3 different angles on the brief, then run the `$design` skill once per angle, one after the other. Each run builds one sketch of the screen the main user opens most, with real content, not lorem ipsum. Give each run:
- The full brief from `$brainstorm`.
- Every answer gathered so far.
- Its angle.

Each run returns the sketch link and a value for every `code` question in Color, Type, Spacing and shape, and Assets.

Let the user pick one sketch or mix them. If they mix, run `$design` once more to sketch the mix. The values of the final sketch answer the `code` questions. Show the user one summary to confirm.

## Questions

Each question says who answers it first: `code` when the repository holds the current value, `user` when only the user can answer. The user has the last word on both.

### Product
- `user` Who uses the product, and where: desk, phone, on the go?
- `user` Three words the user should feel when using it.
- `user` Products the user likes the look of, and products we must not look like.

### Source of truth
- `code` Where the design tokens live.

### Color
- `code` Primary, accent, neutrals, and status colors (success, warning, error).
- `code` Dark mode: supported or not.

### Type
- `code` Fonts for headings, body, and code, and how they are loaded.
- `code` The type scale and weights in use.

### Spacing and shape
- `code` The spacing scale and its base unit.
- `code` Gap between a label and its field, and between two groups.
- `code` Radius, borders, shadows.
- `user` Density: compact or airy.

### Assets
- `code` Icon set, illustration or photo style.

### Artistic direction
- `user` One sentence that describes the direction.

## Answer from the code

(ONLY for an existing project) Give each research subagent one or two sections above. Each one answers every `code` question with a source path, or "not found". Never guess a value.

## Keep or change

(ONLY for an existing project) Show the user a summary of the research, one line per section, and ask what they want to do with the current design:
- If keep, the research answers are final.
- If adjust, the user names the sections to change. Those sections go to Answer with the user, and the others stay as the research found them.
- If start over, run Brainstorm the identity. Keep only the Source of truth answers, so the new values land in the existing token files.

If the artistic direction changes, treat it as start over. A new direction may reopen every other section.

## Answer with the user

(ONLY for an existing project) Ask every `user` question, every "not found", and every section to adjust through `$grill-me`. For a kept value, infer a recommended answer from the current UI so the user only confirms or corrects.
For a value to adjust, show the current one and propose 2 alternatives.
