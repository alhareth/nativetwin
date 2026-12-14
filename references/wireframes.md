# Wireframes

Read during steps 10-11 and whenever the user edits a page. Wireframes are never stored; run `draw` and paste its output in a code block, unchanged.

## Commands

| Need | Command |
|---|---|
| One page | `draw 3` |
| All pages | `draw all` |
| Navigation tree | `draw map` |
| A card | `draw ProductCard` |
| Narrow screen or on request | `draw 3 --stacked` |
| One platform | `draw 3 --platform ios` |

## Reading a drawing

- Header `[n] Name  kind, status`. Page numbers never change.
- Letters A, B, C name elements. They stay with the element after moves.
- Notes under the drawing: links (`D -> sheet [3] New Item`), data (`C list of ProductCard <- getProducts, offline`), non-English text, platform-only elements, states.
- Cards are drawn once under the first page that lists them: numbered fields, bound model paths, display rules.

## Element types

| Type | iOS | Android |
|---|---|---|
| back | `<` + edge swipe | `←` + system back |
| title | large centered title | top app bar, start-aligned |
| primary-action | toolbar button | FAB |
| tabs (page `tab`) | TabView | NavigationBar |
| confirm | Alert | Dialog |
| options | Menu | Bottom sheet / menu |
| date | Picker | Date picker dialog |
| search | searchable field | search field |
| input, toggle, button, text, section, divider, image, list, custom | native equivalents | native equivalents |

`--same-on-both true` forces the iOS look on Android and shows a guideline warning. `--platform ios|android` makes an element platform-only.

## Letter edits

| User says | Command |
|---|---|
| "add a button under C that saves" | `add-element 3 --type button --text Save --load createItem` then `set-link 3 <new> --kind back --result saved` |
| "move D above B" | `remove-element 3 D`, then `add-element 3 --type <same> ... --before B` |
| "B opens page 4 as a sheet" | `set-link 3 B --to 4 --kind sheet` |
| "C shows price" | `set-element 3 C --bind price` |
| "remove E" | `remove-element 3 E` |
| "tapping a card opens details" | `set-link --component ProductCard --to 4` |
| "card shows only 2 tags" | `remove-field --component ProductCard --n 3`, `add-field --component ProductCard --bind tags --rule "first 2, then +N more"` |

Card rules understood by the generator: `N lines`, `first N, then +N more`, `relative date`.

## States

List, detail and form pages always get loading (shimmer), empty (text + action), error (text + retry) and data. Set the empty text and action with `set-page n --empty-text "..." --empty-action 3`.

## Text

Labels inside boxes are short English. Other-language text goes to the notes. Store real UI text in the element `text`; the generator turns it into string resources.
