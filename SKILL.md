---
name: nativetwin
description: Build native mobile apps from one spec, iOS (Swift, SwiftUI) and Android (Kotlin, Jetpack Compose), at low token cost. Use when the user wants a new iOS and/or Android app, wants to plan app pages with wireframes, or wants to change an app made with nativetwin.
---

# nativetwin

One spec → native iOS + Android apps. A script does every deterministic step. You ask questions, change the spec through script commands, and write only custom code.

Script: `python3 <skill>/scripts/nativetwin.py <command> [--spec spec.json]`. Output is short JSON, except `draw`, which prints plain text to show the user as is.

## Hard rules

1. Lowest token cost first. If the script can do it, the script does it.
2. Never edit `spec.json` by hand. Never edit generated files or `.xcodeproj`.
3. The script never asks questions. You ask in chat, then call the script with arguments.
4. No hard-coded colors or font sizes in pages. Theme names only.
5. Page numbers are stable forever. Removed numbers are never reused.
6. Never run tests or simulators unless the user asked.
7. Examples use a neutral domain (Shop: Products, Cart, Orders; `com.example.shop`).

## Flow

Ask one step at a time, in the user's primary chat language.

0. Chat languages (any, one primary) · 1. Level: beginner / intermediate / pro
2. `check` · 3. New project (existing projects: "coming in v2")
4. Platforms · 5. App name + id · 6. App languages + default (RTL is automatic)
7. Minimum OS (iOS 17, Android 26) · 8. Up to 3 brand colors · 9. App description
10. Page list with numbers and navigation · 11. Per page: description → content → `draw <n>`
12. Models, endpoints, which tap calls which request · 13. Data source: real API or mock
14. Offline edits (v1: no) · 15. Login · 16. Permissions · 17. Images, Firebase
18. Icon · 19. Tests (always generated, no question)

After step 9, write the answers to a file and run `init answers.json`. Then build pages and data with edit commands. `validate` must pass before any build step.

## References (read only when you reach that phase)

| Phase | File |
|---|---|
| Steps 0-19 | `references/questions.md` |
| Steps 10-11, any page edit | `references/wireframes.md` |
| Writing a custom page or Extras (iOS) | `references/ios-patterns.md` |
| Writing a custom page or Extras (Android) | `references/android-patterns.md` |

Level: beginner gets plain words, automatic defaults, one-line "why"; intermediate confirms proposals; pro is asked directly and can override anything.

## Commands

| Command | Use |
|---|---|
| `check` | Xcode, JDK, Android SDK, Python |
| `init <answers.json> [--force]` | create spec.json; answers are any subset of the spec, the rest gets defaults |
| `validate` | schema + links, args, orphans, binds, types |
| `draw [n\|all\|map\|Component] [--stacked] [--platform ios\|android]` | wireframes, navigation map, one card |
| `scaffold [--platform android\|ios] [--out dir] [--force]` | project from templates, next to spec.json by default (both platforms: `<out>/ios`, `<out>/android`) |
| `generate [--platform ios\|android] [--out dir] [--force]` | Generated/ code, mock JSON, standard pages; stops if a generated file was hand-edited; creates Extras and custom page stubs once |
| `build android\|ios [--out dir] [--task assembleDebug\|release\|tests] [--timeout s]` | Gradle / xcodebuild (generic iOS Simulator, no signing); trimmed errors as JSON; iOS `tests` = build-for-testing, Android takes several tasks in one string |
| `preview colors [--open] [--out file]` | offline preview.html: 10 ready palettes (and the current theme) on a sample screen, light + dark, Android and iOS |
| `colors HEX [--secondary HEX --tertiary HEX] [--all]` | Material 3 light/dark scheme, iOS accent tones, contrast warnings with a readable suggestion |
| `verify [n] [--platform ios\|android] [--lint] [--build]` | layer rules, hard-coded colors/fonts, left/right, missing a11y labels, hand-edited generated files; run after writing code |
| `set-auth [--type email,phone,google,apple\|none] [--register --forgot --guest true\|false]` | adds/removes generated Login, Register, Forgot Password pages; returns the outside-code checklist |
| `add-permission TYPE --page n --reason TEXT [--lang xx]` · `remove-permission TYPE` | camera photos location microphone contacts notifications bluetooth calendar; one reason per app language |
| `set-icon file.png\|none` | 1024x1024 PNG; none = temporary letter icon |
| `release-check [--out dir]` | letter icon, mock data, permission text in every language, a translation for every text in every app language, test URLs, logs that print secrets, keystore in .gitignore |
| `translations [--lang L]` | every text with no translation in an app language. Built-in screens (sign in, errors, loading) ship in English and Arabic; other languages need them too |
| `set-translations --lang L --file F` | F is a JSON object: text as written in the spec → text in L. Run after every text you add, until `translations` says complete |
| `versions [--apply]` | latest stable of every Android library, plugin and Gradle from Google Maven, Maven Central and gradle.org; installed Xcode, iOS SDK and Swift against the template. `--apply` writes the newer versions to `versions.json`; run `selftest` after it |
| `selftest [notes shop rtl] [--platform] [--out dir]` | scaffold, generate, verify and build the sample apps; one result per sample |
| `add-page --name --kind [--tab [true\|false]] [--icon] [--args JSON] [--model] [--load] [--after n\|--before n]` | new page, next free number; `--name` uses English letters (it names code), the title users see is a `title` element in any language |
| `remove-page n [--unlink]` | refused while links point to it, unless `--unlink` |
| `rename-page n --name` · `move-page n --after/--before/--first/--last` | |
| `set-page n [--kind --status --tab --icon --description --model --load --args --empty-text --empty-action]` | `""` clears a value, `--empty-action 0` clears the action |
| `add-element n --type [--text --bind --of --load --offline --platform --same-on-both --note --before X]` | next letter |
| `set-element n X [...]` · `remove-element n X` | |
| `add-field --model M --name --type [--required --default JSON]` | model field |
| `add-field --component C --bind path [--n --rule]` | card field |
| `remove-field --model M --name` · `remove-field --component C --n` | |
| `set-link n X --kind push\|sheet\|replace\|tab\|back [--to n --args JSON --result]` · `set-link n X --clear` | |
| `set-link --component C --to n` | card tap |
| `set-theme [--primary --secondary --tertiary HEX\|none] [--dark system\|light\|dark]` | returns `contrast` warnings with a suggested tone; run `generate` after it |
| `add-model M [--fields JSON]` · `remove-model M` · `set-enum E --values a,b` · `remove-enum E` | |
| `add-endpoint --id --method --path [--body --returns]` · `remove-endpoint id` | |
| `add-component C --model M --binds a,b [--tap n]` · `remove-component C` | |

Every edit validates. An edit that adds a new error is not saved; the JSON lists the errors. `--force` saves anyway.

## Spec

Colors: Android gets a full Material 3 scheme from the seeds (missing secondary/tertiary are derived from primary). iOS keeps system backgrounds; the brand goes to AccentColor (light/dark) and `Brand.*` in `<App>/Core/Theme.swift`. Colors live in generated theme files, so change them only with `set-theme` + `generate`.

Login: pages talk to `/auth/login`, `/auth/register`, `/auth/forgot`, `/auth/otp/request`, `/auth/otp/verify`, `/auth/google`, `/auth/apple`, `/auth/refresh` (JSON, tokens as `{accessToken, refreshToken}`). A 401 refreshes once when a refresh token exists, else signs out to the login page. Sign out clears tokens and local data. Google or Apple sign-in needs setup outside code: show the `checklist` from `set-auth`. With Google on iOS, Apple requires Sign in with Apple too.

Permissions: ask at the moment of use with `requestPermission` (iOS) / `rememberPermissionRequest` (Android); both offer Open Settings after a denial. Android photos use the system photo picker and need no permission.

Icon and splash: one 1024 PNG makes the iOS icon and the Android adaptive icon (keep the logo in the center 66%). The splash is the system one (Launch Screen, SplashScreen API).

Tests: `generate` always writes unit tests (every endpoint on the mock data, empty list, server error) UI smoke tests in Page Object style (launch, mock sign-in, every tab; iOS `<App>UITests/{Pages,Flows,Support}`, Android: separate `uitests` test module with UiAutomator, `uitests/src/main/java/<pkg>/uitests/{pages,flows,support}`; the language test stays in `app/src/androidTest`) and a language test (`LanguageUITests` / `LanguageTest`: opens every page in every app language and fails on text in another script, internal names such as field or enum values, or raw links; mock data is ignored). Debug builds only: the launch argument `-ntRoute <page>` (iOS) or intent extra `ntRoute` (Android) opens that page as guest. The user runs them: Xcode ⌘U; Android Studio Run on `ApiContractTest` (no device), `SmokeTest` and `LanguageTest` (device or emulator, API 33+ for the language test). You only build them (`build ios --task tests`, `build android --task "assembleDebug assembleDebugUnitTest assembleDebugAndroidTest"`).

Tab icons (`--icon`): home list search settings person cart favorite star notifications info email phone place calendar edit share lock build; without one, tabs show the page's first letter.

Schema: `spec.schema.json`. Sample: `samples/notes.json`.
