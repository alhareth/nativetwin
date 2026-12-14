# nativetwin design

Name: `nativetwin`. Tagline: One spec → native iOS + Android apps. Repo may be `native-twin`; the command stays `nativetwin`.

An open-source agent skill that builds native mobile apps: iOS (Swift, SwiftUI) and Android (Kotlin, Jetpack Compose). A Python script does every deterministic part for zero tokens; the AI only asks questions, edits the spec through script commands, and writes custom code.

## 1. Hard rules

1. Lowest token cost is the top constraint. Anything deterministic belongs in the script.
2. No references to any private or prior project, anywhere: names, ids, docs, examples. Examples use a neutral domain (`Shop`: Products, Cart, Orders) and `com.example.shop`.
3. Terminology comes from the official Google Android architecture guide and Apple documentation. No code or names copied from official sample apps.
4. All code is written from scratch.
5. Python 3 standard library only. No pip.
6. The script never asks interactive questions. The AI asks in chat, then calls the script with arguments. Script output is short JSON.
7. The AI never edits `spec.json` by hand, never edits generated files, never edits `.xcodeproj`.
8. No hard-coded colors or font sizes in pages. Theme names only.
9. Page numbers are stable forever. Deleted numbers are never reused.
10. Never run tests or simulators unless the user asked.

## 2. v1 scope

In: new projects, both platforms, everything in sections 3 to 12.
Out (v2): existing-project path (shown as "coming soon"), HTML page previews, full offline writes with sync queue, OpenAPI import beyond basics, alternative libraries, deep links, Cursor/Codex packaging.

Agent target v1: Claude Code. Instructions written agent-neutral so `AGENTS.md` / Cursor rules are a small pointer later.

License: Apache 2.0.

## 3. User flow

```
 0. Conversation language   open list, multi-select, one primary
 1. Experience level        beginner / intermediate / pro
 2. Environment check       Xcode, JDK, Android SDK, Python 3   (script: check)
 3. New or existing         existing -> "coming in v2"
 4. Platforms               iOS + Android / iOS / Android
 5. Identity                app name + id (same id on both)
 6. App languages           open list + default; RTL auto if any RTL language
 7. Minimum OS              iOS 17, Android 26 (same value for app and core)
 8. Colors                  has up to 3 brand colors? use them; else open preview.html picker
 9. App description         free text
10. Page list               tool proposes numbered pages + navigation; user adds/removes/renames/reorders
11. Per page                description -> proposed content -> ASCII wireframe (iOS | Android side by side)
                            cards drawn once as components; 4 states (loading/empty/error/data)
12. Data proposal           models, endpoints, which tap = which request, mock JSON
13. Data source             real API (base URL, auth) / mock
14. Storage                 everything downloaded and stored locally; ask: edit while offline? (v1: no)
15. Login                   none / email+password / phone+OTP / Google / Apple; register; forgot password; guest
16. Permissions             inferred from page descriptions, user confirms
17. Capabilities            yes/no: images, Firebase (analytics, crash, push)
18. Icon                    1024 PNG or temporary letter icon; official splash
19. Tests                   always generated (unit + UI)
    -> spec.json complete and validated
20. Scaffold + generate + first build    (script, zero tokens)
21. User picks next page -> AI writes custom parts -> verify -> one-line summary
22. Later edits: command -> validate -> impact report -> regenerate -> AI edits affected files only
23. Release: version, signing, pre-release checks, final build, store checklist
```

Level effects:
- beginner: plain-language questions, defaults auto-applied (steps 5 id, 7, 13, 17, 19 mostly automatic), one-line "why" per decision.
- intermediate: confirms or edits proposals, short explanations.
- pro: direct questions, can override anything, can stop after each page to review.

## 4. Architecture

Data layer is identical in concept on both platforms. UI layer follows each platform's official style.

```
iOS (Apple style)                         Android (Google guide)
View                                      Screen (Composable)
 └ @Observable <Name>Model                 └ <Name>ViewModel (Hilt, StateFlow<UiState>)
    └ <Name>Repository (Combined)             └ <Name>Repository (Combined)
       ├ Remote: ApiClient (async throws)        ├ Remote: Retrofit + OkHttp
       └ Local: SwiftData                        └ Local: Room
```

- Combined Repository: fetches remote, stores local; local is the single source of truth; screens read local.
- UseCase only when real business logic exists (both platforms).
- iOS: `async throws`, `@Observable`, injection through init or `@Environment`, no singletons inside models. Screen state type is named `Model` (not ViewModel).
- Android: Hilt only, `UiState` sealed type, Coroutines + Flow, Material 3, KSP, built-in Kotlin (AGP 9+).
- Token on every request added automatically (interceptor on Android, ApiClient on iOS). 401 -> refresh if refresh token exists, else logout to login with message.
- Token stored encrypted: Keychain (iOS), DataStore + Keystore (Android). Settings: UserDefaults / DataStore.
- Same error categories on both: noInternet, unauthorized, notFound, server(code), decoding, unknown.

Fixed libraries (users choose capabilities, not libraries):

| Concern | iOS | Android |
|---|---|---|
| UI | SwiftUI | Compose + Material 3 |
| State | @Observable | ViewModel + StateFlow |
| DI | init / @Environment | Hilt |
| Network | URLSession | Retrofit + OkHttp |
| JSON | Codable | kotlinx.serialization |
| Local DB | SwiftData | Room |
| Images | AsyncImage | Coil |
| Navigation | NavigationStack(path) | Navigation 3 |

All versions live in `versions.json`.

## 5. Navigation

Link types: `push`, `sheet`, `replace` (no back, e.g. after login), `tabs`, `back` with result.
Script generates one `Route` per page with typed args, one Router, and helper calls (`router.openProductDetails(id)`). AI never writes navigation code.
Validation: link to missing page, orphan page, missing args.

## 6. spec.json

Single source of truth for both platforms. JSON (stdlib). Validated against `spec.schema.json`.

```json
{
  "schema": 1,
  "app": { "name": "Shop", "id": "com.example.shop", "platforms": ["ios","android"],
           "languages": ["en","ar"], "defaultLanguage": "en",
           "minOS": { "ios": "17.0", "android": 26 } },
  "settings": { "level": "beginner", "chatLanguages": ["ar","en"], "tests": false },
  "theme": { "primary": "#1565C0", "secondary": null, "tertiary": null, "dark": "system" },
  "data": { "source": "mock", "baseUrl": null, "auth": "token", "offlineWrites": false },
  "auth": { "type": "email", "register": true, "forgot": true, "guest": false },
  "capabilities": ["images"],
  "permissions": [{ "type": "camera", "page": 4, "reason": "Scan barcodes" }],
  "models": { "Order": { "id": {"type":"String","required":true}, "total": {"type":"Decimal"} } },
  "enums": { "OrderStatus": ["pending","shipped","delivered"] },
  "endpoints": [{ "id": "getOrders", "method": "GET", "path": "/orders", "returns": "[Order]" }],
  "components": {
    "OrderCard": { "model": "Order",
      "fields": [{ "n": 1, "bind": "id" }, { "n": 6, "bind": "total" }], "tap": 8 } },
  "pages": [
    { "n": 7, "name": "Orders", "kind": "list", "tab": true, "status": "todo",
      "args": {}, "empty": { "text": "No orders yet", "action": 3 },
      "elements": [
        { "id": "A", "type": "title", "text": "My Orders" },
        { "id": "B", "type": "list", "of": "OrderCard", "load": "getOrders", "offline": true },
        { "id": "C", "type": "primary-action", "text": "+", "link": { "to": 6, "kind": "push" } }
      ] }
  ],
  "removedPages": [2]
}
```

- Page `kind`: `list`, `detail`, `form`, `settings`, `custom`. The first four are fully generated by the script.
- Page `status`: `todo`, `built`, `failed`. Lets work resume in a new session.
- Fields have `required`. DTOs are all-optional; mappers enforce required fields (controlled error, never crash) and apply defaults for optional ones.
- ASCII wireframes are not stored; they are rendered from the spec on demand.

## 7. Script: `scripts/nativetwin.py`

Subcommands, all non-interactive, JSON output:

```
check                         environment check
init <answers.json>           create spec.json
validate                      schema + cross-reference checks
add-page | remove-page | rename-page | move-page
add-field | remove-field | set-link | set-theme | ...   spec edit commands (validate after each)
import-json <endpoint> <file> update a model from a real API response sample
impact <change>               list affected models, components, pages, files
draw [page|all|map]           ASCII wireframes / navigation tree
scaffold                      project from templates
generate                      Generated/ code from spec
preview colors                write and open preview.html (palette picker, light + dark)
build ios|android             build, return trimmed errors
verify <page>                 build + lint + structure rules + a11y/RTL/hard-coded color checks
release-check                 pre-release checks
selftest                      generate + build the 3 sample apps on both platforms
```

## 8. Generated vs hand-written code

| Type | Owner | Location | Rule |
|---|---|---|---|
| Models, DTOs, mappers, endpoints, mock JSON, routes, router, theme, standard pages, state views | script | `Generated/` | regenerated freely |
| Custom pages and custom logic | AI / user | feature folders | edited only where affected |
| Extensions of generated types | AI / user | `<Type>+Extras.swift`, `<Type>Extras.kt` | never touched by script |

Protection: script stores a normalized hash (whitespace stripped) per generated file. Before regenerating, a changed hash stops the run and asks the user; nothing is overwritten silently. Generated code is pre-formatted to match the linters. No "do not edit" comments.

## 9. Wireframes (chat, ASCII)

- Page header `[n] Name`; elements labeled with letters A, B, C; links shown as `F -> sheet [5]`.
- iOS and Android drawn side by side (60 chars); stacked when narrow or on request; one platform if only one chosen.
- Element types map to native components:

| Type | iOS | Android |
|---|---|---|
| back | `<` + edge swipe | `←` + system back |
| title | large centered title | top app bar, start-aligned |
| primary-action | toolbar button | FAB |
| tabs | TabView | NavigationBar |
| confirm | Alert | Dialog |
| options | Action sheet / Menu | Bottom sheet / Menu |
| date | Picker | Date picker dialog |

- `same-on-both` override allowed with a guideline warning. Platform-only features are marked.
- Cards: drawn once as a component, numbered fields bound to model paths, display rules next to fields (e.g. "first 2, then +N more").
- Text inside boxes in English short labels; other-language text goes in notes under the drawing (RTL breaks box alignment).
- States: loading (shimmer), empty (text + action), error (text + retry), data. Shared generated components.

## 10. Data, mock, errors

- Mock works at HTTP level (`URLProtocol` on iOS, OkHttp interceptor on Android) so DTOs and mappers run for real.
- Debug build = mock, Release build = real. Never a boolean in code.
- Mock includes bad cases: missing fields, server error.
- Real API changes: user pastes a real JSON response -> `import-json` updates the spec -> regenerate; mapper absorbs naming differences; UI unchanged.
- Tool asks whether a field can be null when unclear.

## 11. Theme, icon, permissions, login, release

- Colors: Material Color Utilities (Apache 2.0) ported to stdlib Python in `scripts/colors.py`, verified against Material Theme Builder on 10-20 colors. Up to 3 seed colors (primary/secondary/tertiary). Contrast check. iOS keeps Apple system backgrounds and applies brand color to accents.
- Font: system font by default (supports all scripts, dynamic type). Custom font needs Latin + script-specific files.
- Icon: 1024 PNG; macOS `sips` for resizing; Android adaptive icon with 66% safe zone warning; temporary letter icon flagged at release.
- Splash: official Launch Screen (iOS) and SplashScreen API (Android), not a custom page.
- Permissions: inferred from descriptions; Info.plist strings and manifest entries generated in all app languages; request at time of use; least privilege; "open settings" fallback.
- Login: generated pages added as numbered pages; Apple requires Sign in with Apple if any third-party sign-in exists, so the tool warns about it. Google/Apple sign-in and push need external setup: tool gives a checklist.
- Release: semantic version + auto build number; Android keystore generated and added to `.gitignore` automatically, strong warning to back it up, recommend Play App Signing; checks: temporary icon, mock in release, permission strings, test URLs, sensitive logs; output `.aab` / Archive; draft privacy answers (Data Safety, privacy label) from spec for user review. Tool does not upload to stores.

## 12. Built-in from day 1

Accessibility labels and dynamic type in all templates; RTL via start/end and mirrored directional icons; dark mode; optional crash reporting (Firebase) or store-provided reports. `verify` flags missing labels, left/right, hard-coded colors.

## 13. Cost control

- AI reads one page slice of the spec at a time (script extracts it).
- AI reads only the reference file for the current phase/platform.
- Build errors trimmed to the important lines.
- Max 3 failed builds per page, then stop and show the error.
- Standard pages generated by script; AI writes only custom parts.

Estimated user cost (unverified until measured): simple app both platforms ~30-50k tokens; medium ~100-180k.

## 14. Skill layout

```
nativetwin/
├─ SKILL.md                 thin: flow, hard rules, when to read which reference
├─ scripts/
│   ├─ nativetwin.py
│   └─ colors.py
├─ templates/
│   ├─ ios/                 .xcodeproj with synchronized folders (Xcode 16+), one app target (data layer in <App>/Core/)
│   └─ android/             Gradle + full wrapper (incl. gradle-wrapper.jar), app (data layer in core/ package) + uitests
├─ references/
│   ├─ questions.md
│   ├─ wireframes.md
│   ├─ ios-patterns.md      one complete example page; repeats the hard rules at the end
│   └─ android-patterns.md  same
├─ samples/                 notes.json, shop.json, rtl.json (selftest)
├─ versions.json            tested versions; `versions` checks for newer ones
├─ .github/                 selftest on every PR; weekly versions --apply + selftest, then a PR (or an issue if it fails); Dependabot for the actions
├─ spec.schema.json
├─ LICENSE                  Apache 2.0 (+ notice for ported color code)
└─ README.md                first line: cheaper than plain AI, builds on first try, same app on both platforms
```

## 15. Competition (checked 2026-12)

Many knowledge-only mobile skills (rules, no generator); vendor-tied scaffolders (Salesforce); closed paid products (Sketchflow is the closest: native Swift + Kotlin). No open-source skill found combining: one spec for both platforms, chat wireframes with letter-based edits, script generation for low tokens, experience levels, open conversation languages. Main competitor in practice: asking the agent directly without a skill.

## 16. Implementation phases

Each phase ends with a passing build and a stop for user approval.

| # | Phase |
|---|---|
| 1 | Foundation: SKILL.md, spec schema, `init`/`validate`/edit commands, `draw` |
| 2 | Android template + `scaffold` + `build` |
| 3 | iOS template (synchronized folders) + `scaffold` + `build` |
| 4 | `generate`: models, DTOs, mappers, endpoints, mock, routes, theme, state views |
| 5 | Standard page generation (list, detail, form, settings) both platforms |
| 6 | References + `verify` |
| 7 | Colors port + `preview colors` |
| 8 | Login, permissions, icon/splash, `release-check`, `selftest` |

Known risks: hand-writing `project.pbxproj` with synchronized folders may need several build attempts; `gradle-wrapper.jar` is binary and must be generated with a local Gradle or downloaded from the official Gradle site with user approval.
