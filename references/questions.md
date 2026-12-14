# Questions

Read during the flow (steps 0-19). Ask one step at a time in the primary chat language. After each answer, apply it with a script command; never edit `spec.json` by hand.

## Level styles

| Level | How to ask |
|---|---|
| beginner | Plain words, one question, default pre-selected, one-line "why". Apply defaults for 5 (id), 7, 13, 17, 19 without asking. |
| intermediate | Show the proposal, ask to confirm or change. Short reasons. |
| pro | Direct question, no reasons. Accept overrides. Offer a stop after each page. |

## Steps

| # | Ask | Default | Apply |
|---|---|---|---|
| 0 | Chat languages (any number), which one is primary | the language the user wrote in | `settings.chatLanguages`, primary first |
| 1 | Experience level | beginner | `settings.level` |
| 2 | (no question) | | `check`; explain each missing tool in one line |
| 3 | New project or existing | new | existing: "coming in v2", stop |
| 4 | Platforms | iOS + Android | `app.platforms` |
| 5 | App name; app id | id from name: `com.example.<name>` | `app.name`, `app.id` |
| 6 | App languages, default language | the chat language | `app.languages`, `app.defaultLanguage`; RTL is automatic |
| 7 | Minimum OS | iOS 17.0, Android 26 | `app.minOS` |
| 8 | Up to 3 brand colors? If none, run `preview colors --open` and let the user pick | none | `set-theme --primary ...`; show any `contrast` warning and offer the suggested tone |
| 9 | Describe the app | | keep in chat; write answers.json, run `init answers.json` |
| 10 | Proposed numbered pages + navigation | | `add-page`, `remove-page`, `rename-page`, `move-page`, `set-page --tab true --icon ...`; show `draw map` |
| 11 | Per page: description, proposed content | | `set-page n --description`, `add-element`, `set-link`; show `draw n` |
| 12 | Models, endpoints, which tap calls which request | | `add-model`, `add-field`, `set-enum`, `add-endpoint`, `add-component`, `set-element --load` |
| 13 | Real API (base URL, auth) or mock | mock | `init` answers or re-run `init --force` with the full answers |
| 14 | Edit while offline? | no (v1) | `data.offlineWrites` stays false |
| 15 | Login: none / email / phone / Google / Apple; register; forgot; guest | none | `set-auth --type ... --register ... --forgot ... --guest ...`; read the returned `checklist` to the user |
| 16 | Permissions inferred from page descriptions; confirm, then ask the reason text in every app language | | `add-permission TYPE --page n --reason ... --lang xx` |
| 17 | Images, Firebase analytics/crash/push | images only if a page shows images | `capabilities` |
| 18 | 1024 PNG icon or temporary letter icon | letter icon | `set-icon path.png`; `release-check` flags the letter icon |
| 19 | (no question) | | `generate` always writes unit + UI tests; tell the user how to run them: Xcode ⌘U, Android Studio Run on `ApiContractTest` and `LanguageTest` (app) and `SmokeTest` (`uitests` module) |

After 19: `validate` must return ok, then `scaffold`, `generate`, `build`.

## answers.json shape

Any subset of the spec. Missing parts get defaults.

```json
{
  "app": { "name": "Shop", "id": "com.example.shop", "languages": ["en", "ar"] },
  "settings": { "level": "beginner", "chatLanguages": ["ar", "en"] },
  "theme": { "primary": "#1565C0" },
  "pages": [
    { "name": "Products", "kind": "list", "tab": true, "icon": "home" },
    { "name": "Cart", "kind": "custom", "tab": true, "icon": "cart" }
  ]
}
```

## Page kinds

`list`, `detail`, `form`, `settings` are fully generated. `custom` gets a stub once; the AI writes it using the platform patterns file.

## Tab icons

`home list search settings person cart favorite star notifications info email phone place calendar edit share lock build`
