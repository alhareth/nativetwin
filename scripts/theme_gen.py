import json

import colors as C

KT_ROLES = [
    "primary", "onPrimary", "primaryContainer", "onPrimaryContainer", "inversePrimary",
    "secondary", "onSecondary", "secondaryContainer", "onSecondaryContainer",
    "tertiary", "onTertiary", "tertiaryContainer", "onTertiaryContainer",
    "background", "onBackground", "surface", "onSurface", "surfaceVariant", "onSurfaceVariant",
    "surfaceTint", "inverseSurface", "inverseOnSurface", "error", "onError", "errorContainer",
    "onErrorContainer", "outline", "outlineVariant", "scrim", "surfaceBright", "surfaceContainer",
    "surfaceContainerHigh", "surfaceContainerHighest", "surfaceContainerLow", "surfaceContainerLowest", "surfaceDim",
]

SWIFT_ROLES = [
    "primary", "onPrimary", "primaryContainer", "onPrimaryContainer",
    "secondary", "onSecondary", "secondaryContainer", "onSecondaryContainer",
    "tertiary", "onTertiary", "tertiaryContainer", "onTertiaryContainer",
]


def schemes(theme):
    t = C.theme(theme)
    if not t:
        return None
    seed = C.parse_hex(theme["primary"])
    pal = C.TonalPalette(C.Hct(seed).hue, 36.0)
    best, score = 50, -1.0
    for tone in range(40, 61):
        r = min(C.ratio_of_tones(tone, 100), C.ratio_of_tones(tone, 0))
        if r > score:
            best, score = tone, r
    t["iosAccent"] = {"light": t["light"]["primary"], "dark": C.to_hex(pal.tone(best))}
    return t


def android_color_kt(pkg, theme):
    t = schemes(theme)
    force = {"system": "null", "light": "false", "dark": "true"}[theme.get("dark", "system")]
    out = [f"package {pkg}.core.theme", "", "import androidx.compose.material3.ColorScheme",
           "import androidx.compose.material3.darkColorScheme", "import androidx.compose.material3.lightColorScheme"]
    tail = ["", f"internal val ForceDark: Boolean? = {force}"]
    if not t:
        out += ["", "internal val LightColors: ColorScheme = lightColorScheme()", "", "internal val DarkColors: ColorScheme = darkColorScheme()"] + tail
        return "\n".join(out) + "\n"
    out += ["import androidx.compose.ui.graphics.Color"]
    for name, fn in (("LightColors", "lightColorScheme"), ("DarkColors", "darkColorScheme")):
        mode = "light" if name == "LightColors" else "dark"
        out += ["", f"internal val {name}: ColorScheme = {fn}("]
        out += [f"    {r} = Color(0xFF{t[mode][r][1:]})," for r in KT_ROLES]
        out.append(")")
    return "\n".join(out + tail) + "\n"


def ios_theme_swift(theme):
    t = schemes(theme)
    dark = {"system": "nil", "light": ".light", "dark": ".dark"}[theme.get("dark", "system")]
    out = ["import SwiftUI", "import UIKit", "", "public enum Brand {"]
    for r in SWIFT_ROLES:
        if t:
            out.append(f"    public static let {r}: Color? = Color(light: 0x{t['light'][r][1:]}, dark: 0x{t['dark'][r][1:]})")
        else:
            out.append(f"    public static let {r}: Color? = nil")
    out += ["}", "", "public enum Appearance {", f"    public static let colorScheme: ColorScheme? = {dark}", "}", "",
            "extension UIColor {", "    convenience init(hex: UInt32) {", "        self.init(",
            "            red: CGFloat((hex >> 16) & 0xFF) / 255,", "            green: CGFloat((hex >> 8) & 0xFF) / 255,",
            "            blue: CGFloat(hex & 0xFF) / 255,", "            alpha: 1", "        )", "    }", "}", "",
            "extension Color {", "    init(light: UInt32, dark: UInt32) {",
            "        self.init(uiColor: UIColor { traits in", "            traits.userInterfaceStyle == .dark ? UIColor(hex: dark) : UIColor(hex: light)",
            "        })", "    }", "}"]
    return "\n".join(out) + "\n"


def _comps(hexv):
    c = {k: f"0x{hexv[i:i + 2].upper()}" for k, i in (("red", 1), ("green", 3), ("blue", 5))}
    c["alpha"] = "1.000"
    return {"color-space": "srgb", "components": c}


def ios_accent_json(theme):
    t = schemes(theme)
    data = {"colors": [{"idiom": "universal"}], "info": {"author": "xcode", "version": 1}}
    if t:
        a = t["iosAccent"]
        data["colors"] = [
            {"idiom": "universal", "color": _comps(a["light"])},
            {"idiom": "universal", "appearances": [{"appearance": "luminosity", "value": "dark"}], "color": _comps(a["dark"])},
        ]
    return json.dumps(data, indent=2) + "\n"


def android_files(spec):
    pkg = spec["app"]["id"]
    return {f"app/src/main/java/{pkg.replace('.', '/')}/core/theme/Color.kt": android_color_kt(pkg, spec["theme"])}


def ios_files(spec, target):
    return {
        f"{target}/Core/Theme.swift": ios_theme_swift(spec["theme"]).replace("public ", ""),
        f"{target}/Assets.xcassets/AccentColor.colorset/Contents.json": ios_accent_json(spec["theme"]),
    }


def warnings(theme):
    t = C.theme(theme)
    return t["warnings"] if t else []
