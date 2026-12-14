# nativetwin

Describe your app in chat and get two real apps back: a SwiftUI app for iPhone and a Jetpack Compose app for Android, built from the same description, with sign-in, a data layer, translations and tests already in place.

nativetwin is a Claude Code skill. Claude asks you about the app one question at a time and records the answers in `spec.json`. A Python script then generates both projects, so the repetitive parts cost very few tokens. Claude writes code only for pages the script can't generate.

The output is ordinary Xcode and Android Studio projects. You can open them, run them, and keep working on them without the skill.

## See every screen before any code exists

Before anything is built, Claude draws each page as a text wireframe, iOS and Android side by side. Each side follows its own platform: a large title and a toolbar button on iOS, a top app bar and a floating action button on Android. Every element gets a letter, so you can ask for changes like "remove B" or "move D to the top".

Page 1 of the sample shop app:

```
[1] Products  list, todo, tab
iOS                            Android
+---------------------------+  +---------------------------+
|                  [Scan]  D|  |Products                  A|
|        Products          A|  |------------------------   |
|[Q Search products]       B|  |(Q Search products)       B|
|ProductCard           >   C|  |[ ProductCard ]           C|
|------------------------   |  |[ ProductCard ]            |
|ProductCard           >    |  |...                        |
|------------------------   |  |                           |
|...                        |  |                           |
|                           |  |                  (Scan)  D|
|------------------------   |  |------------------------   |
|*Prod~  Cart  Sett~        |  |(Prod~)  Cart   Sett~      |
+---------------------------+  +---------------------------+
C list of ProductCard <- getProducts, offline
D -> push [4] Scan
empty: "No products yet"
states: loading (shimmer) | empty | error + retry | data
```

The lines under the drawing explain it: C loads its items from `getProducts` and keeps working offline, D opens page 4, the list shows "No products yet" when it's empty, and the page handles loading, empty, error and data states.

The list on that page shows a card, drawn on its own with the fields it displays:

```
ProductCard (Product)  tap -> push [2] Product
+---------------------------+
| 1 name                    |
| 2 price                   |
| 3 tags  first 2, then +N ~|
+---------------------------+
```

The navigation map shows the whole app at once: tabs, what each tap opens, and which pages come before sign-in.

```
Navigation map
tabs: [1] Products | [3] Cart | [5] Settings
[1] Products
  C ProductCard push -> [2] Product
  D push -> [4] Scan
[3] Cart
[5] Settings
before sign-in: [6] Login, [7] Register, [8] Forgot Password
```

Once you're happy with the pages, `validate` checks the plan before any build. It catches broken links, pages nothing leads to, missing or wrong arguments, and fields bound to data the model doesn't have.

## What you get

On both platforms:

- Sign-in, account creation and password reset, if the app needs them.
- List, detail, form and settings pages, with navigation and tabs.
- A data layer for each model: a remote source, a local source and a repository, each behind a protocol (iOS) or interface (Android). iOS uses SwiftData and URLSession. Android uses Room, Retrofit and Hilt.
- A mock server, so the app runs before your backend exists.
- Translations, and right-to-left layout for Arabic and other RTL languages.
- A Material 3 color scheme on Android and matching colors on iOS, from up to three brand colors.
- Tests. API contract tests check every endpoint against the mock data. UI tests walk through the pages your app has: they create an account, sign in, open every tab, open an item, submit a form, search, and check that each language shows its own text.

The iOS app has no third-party dependencies. The Android app uses the standard Jetpack libraries plus Retrofit, OkHttp and Coil.

## Requirements

- macOS with Xcode 16 or later, for iOS.
- Android Studio, or the Android SDK with JDK 17 or later, for Android.
- Python 3.9 or later. The script uses only the standard library.
- [Claude Code](https://claude.com/claude-code).

You can build for one platform only. Ask Claude to run `check` and it will tell you what's missing.

## Install

```bash
git clone https://github.com/alhareth/nativetwin ~/.claude/skills/nativetwin
```

Restart Claude Code. The skill loads when you ask for a new iOS or Android app.

## Use

Ask in your own words, in any language:

> I want an app for booking events, for iPhone and Android, in Arabic and English.

Claude asks about platforms, the app name, languages, colors, the list of pages, what each page shows, and where the data comes from. It draws each page and waits for your answer before it moves on. When the spec is ready, it creates both projects, generates the code and builds them.

To change the app later, ask for the change. Claude edits the spec through script commands and generates again. If you edited a generated file by hand, generation stops and tells you which file.

## How it works

`spec.json` holds pages, models, endpoints, auth, theme and translations. The script turns it into code and keeps a record of every file it wrote. Your own code goes into `Extras/` on iOS, `extras/` on Android, and custom pages. The script creates those once and never regenerates them.

The instructions Claude follows are in [SKILL.md](SKILL.md). The full design is in [DESIGN.md](DESIGN.md), with an Arabic version in [DESIGN.ar.md](DESIGN.ar.md).

## Library versions

`versions.json` pins every Android library, the Gradle version and the minimum Xcode. A GitHub Action checks for new stable releases every Monday, builds the sample apps with them on Linux and macOS, and opens a pull request when they build. When the build fails, it opens an issue instead and leaves the pinned versions alone.

To run the same check yourself:

```bash
python3 scripts/nativetwin.py versions
```

## Repository layout

```
SKILL.md          instructions Claude follows
scripts/          the generator
templates/        Xcode and Gradle project templates
references/       question flow, wireframe rules, patterns for custom pages
samples/          three sample specs used by selftest
spec.schema.json  the spec format
versions.json     pinned versions
```

`python3 scripts/nativetwin.py selftest` generates and builds the three samples on both platforms.

## License

Apache 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
