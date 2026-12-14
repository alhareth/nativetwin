import json
import plistlib

IOS_KEYS = {
    "camera": "NSCameraUsageDescription",
    "photos": "NSPhotoLibraryUsageDescription",
    "location": "NSLocationWhenInUseUsageDescription",
    "microphone": "NSMicrophoneUsageDescription",
    "contacts": "NSContactsUsageDescription",
    "bluetooth": "NSBluetoothAlwaysUsageDescription",
    "calendar": "NSCalendarsFullAccessUsageDescription",
}

ANDROID = {
    "camera": [("android.permission.CAMERA", 0)],
    "photos": [],
    "location": [("android.permission.ACCESS_COARSE_LOCATION", 0), ("android.permission.ACCESS_FINE_LOCATION", 0)],
    "microphone": [("android.permission.RECORD_AUDIO", 0)],
    "contacts": [("android.permission.READ_CONTACTS", 0)],
    "notifications": [("android.permission.POST_NOTIFICATIONS", 33)],
    "bluetooth": [("android.permission.BLUETOOTH_SCAN", 31), ("android.permission.BLUETOOTH_CONNECT", 31)],
    "calendar": [("android.permission.READ_CALENDAR", 0), ("android.permission.WRITE_CALENDAR", 0)],
}


def reasons(spec, pm):
    langs = spec["app"]["languages"]
    default = spec["app"]["defaultLanguage"]
    r = pm["reason"]
    if isinstance(r, str):
        return {default: r}
    return {l: r[l] for l in langs if l in r}


def reason_in(spec, pm, lang):
    r = reasons(spec, pm)
    return r.get(lang) or r.get(spec["app"]["defaultLanguage"]) or next(iter(r.values()), pm["type"])


def ios_info_plist(spec):
    d = {}
    for pm in spec["permissions"]:
        k = IOS_KEYS.get(pm["type"])
        if k:
            d[k] = reason_in(spec, pm, spec["app"]["defaultLanguage"])
    return plistlib.dumps(d, sort_keys=True).decode("utf-8")


def ios_xcstrings(spec):
    strings = {}
    for pm in spec["permissions"]:
        k = IOS_KEYS.get(pm["type"])
        if not k:
            continue
        loc = {l: {"stringUnit": {"state": "translated", "value": reason_in(spec, pm, l)}} for l in spec["app"]["languages"]}
        strings[k] = {"extractionState": "manual", "localizations": loc}
    data = {"sourceLanguage": spec["app"]["defaultLanguage"], "strings": strings, "version": "1.0"}
    return json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def swift_lit(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


IOS_REQUEST = {
    "camera": (["AVFoundation"], ["            return await AVCaptureDevice.requestAccess(for: .video)"]),
    "microphone": (["AVFoundation"], ["            return await AVAudioApplication.requestRecordPermission()"]),
    "photos": (["Photos"], ["            let status = await PHPhotoLibrary.requestAuthorization(for: .readWrite)",
                            "            return status == .authorized || status == .limited"]),
    "contacts": (["Contacts"], ["            return await withCheckedContinuation { continuation in",
                                "                CNContactStore().requestAccess(for: .contacts) { granted, _ in continuation.resume(returning: granted) }",
                                "            }"]),
    "calendar": (["EventKit"], ["            return await withCheckedContinuation { continuation in",
                                "                EKEventStore().requestFullAccessToEvents { granted, _ in continuation.resume(returning: granted) }",
                                "            }"]),
    "notifications": (["UserNotifications"], ["            return await withCheckedContinuation { continuation in",
                                              "                UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .badge, .sound]) { granted, _ in",
                                              "                    continuation.resume(returning: granted)",
                                              "                }",
                                              "            }"]),
    "location": (["CoreLocation"], ["            return await LocationPermission.shared.request()"]),
    "bluetooth": (["CoreBluetooth"], ["            return await BluetoothPermission.shared.request()"]),
}

LOCATION = """
@MainActor
final class LocationPermission: NSObject, CLLocationManagerDelegate {
    static let shared = LocationPermission()
    private let manager = CLLocationManager()
    private var continuation: CheckedContinuation<Bool, Never>?

    func request() async -> Bool {
        let status = manager.authorizationStatus
        if status != .notDetermined {
            return status == .authorizedWhenInUse || status == .authorizedAlways
        }
        return await withCheckedContinuation { continuation in
            self.continuation = continuation
            manager.delegate = self
            manager.requestWhenInUseAuthorization()
        }
    }

    nonisolated func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        let status = manager.authorizationStatus
        guard status != .notDetermined else { return }
        let granted = status == .authorizedWhenInUse || status == .authorizedAlways
        Task { @MainActor in
            self.finish(granted)
        }
    }

    private func finish(_ granted: Bool) {
        continuation?.resume(returning: granted)
        continuation = nil
    }
}
"""

BLUETOOTH = """
@MainActor
final class BluetoothPermission: NSObject, CBCentralManagerDelegate {
    static let shared = BluetoothPermission()
    private var manager: CBCentralManager?
    private var continuation: CheckedContinuation<Bool, Never>?

    func request() async -> Bool {
        switch CBManager.authorization {
        case .allowedAlways:
            return true
        case .notDetermined:
            return await withCheckedContinuation { continuation in
                self.continuation = continuation
                manager = CBCentralManager(delegate: self, queue: nil)
            }
        default:
            return false
        }
    }

    nonisolated func centralManagerDidUpdateState(_ central: CBCentralManager) {
        let granted = CBManager.authorization == .allowedAlways
        Task { @MainActor in
            self.finish(granted)
        }
    }

    private func finish(_ granted: Bool) {
        continuation?.resume(returning: granted)
        continuation = nil
    }
}
"""


def ios_swift(spec):
    types = [pm["type"] for pm in spec["permissions"]]
    if not types:
        return None
    imports = sorted({m for t in types for m in IOS_REQUEST[t][0]})
    out = ["import SwiftUI", "import UIKit"] + [f"import {m}" for m in imports] + ["", "enum AppPermission: Sendable {"]
    out += [f"    case {t}" for t in types]
    out += ["", "    var reason: LocalizedStringKey {", "        switch self {"]
    for pm in spec["permissions"]:
        out += [f"        case .{pm['type']}:", f"            {swift_lit(reason_in(spec, pm, spec['app']['defaultLanguage']))}"]
    out += ["        }", "    }", "}", "", "@MainActor", "enum Permissions {",
            "    static func request(_ permission: AppPermission) async -> Bool {", "        switch permission {"]
    for t in types:
        out += [f"        case .{t}:"] + IOS_REQUEST[t][1]
    out += ["        }", "    }", "",
            "    static func openSettings() {",
            "        if let url = URL(string: UIApplication.openSettingsURLString) {",
            "            UIApplication.shared.open(url)",
            "        }", "    }", "}", "",
            "struct PermissionRequest: ViewModifier {",
            "    let permission: AppPermission",
            "    @Binding var trigger: Bool",
            "    let onGranted: () -> Void",
            "    @State private var showSettings = false", "",
            "    func body(content: Content) -> some View {",
            "        content",
            "            .onChange(of: trigger) { _, requested in",
            "                guard requested else { return }",
            "                trigger = false",
            "                Task {",
            "                    if await Permissions.request(permission) {",
            "                        onGranted()",
            "                    } else {",
            "                        showSettings = true",
            "                    }",
            "                }",
            "            }",
            '            .alert("Permission needed", isPresented: $showSettings) {',
            '                Button("Open Settings") { Permissions.openSettings() }',
            '                Button("Cancel", role: .cancel) {}',
            "            } message: {",
            "                Text(permission.reason)",
            "            }",
            "    }", "}", "",
            "extension View {",
            "    func requestPermission(_ permission: AppPermission, trigger: Binding<Bool>, onGranted: @escaping () -> Void) -> some View {",
            "        modifier(PermissionRequest(permission: permission, trigger: trigger, onGranted: onGranted))",
            "    }", "}"]
    text = "\n".join(out) + "\n"
    if "location" in types:
        text += LOCATION
    if "bluetooth" in types:
        text += BLUETOOTH
    return text


def res_qualifier(lang):
    parts = lang.split("-")
    return parts[0] if len(parts) == 1 else "b+" + "+".join(parts)


def xml_text(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "\\'").replace('"', '\\"')


def android_manifest(spec):
    perms = ["android.permission.INTERNET"]
    for pm in spec["permissions"]:
        perms += [p for p, _ in ANDROID[pm["type"]]]
    lines = ['<?xml version="1.0" encoding="utf-8"?>', '<manifest xmlns:android="http://schemas.android.com/apk/res/android"', '    xmlns:tools="http://schemas.android.com/tools">', ""]
    for p in perms:
        if p == "android.permission.BLUETOOTH_SCAN":
            lines.append(f'    <uses-permission android:name="{p}" android:usesPermissionFlags="neverForLocation" tools:targetApi="s" />')
        else:
            lines.append(f'    <uses-permission android:name="{p}" />')
    if any(pm["type"] == "camera" for pm in spec["permissions"]):
        lines.append('    <uses-feature android:name="android.hardware.camera" android:required="false" />')
    lines += ["", "    <application", '        android:name=".App"', '        android:allowBackup="true"', '        android:icon="@mipmap/ic_launcher"',
              '        android:roundIcon="@mipmap/ic_launcher"', '        android:label="@string/app_name"', '        android:supportsRtl="true"',
              '        android:theme="@style/Theme.App.Starting">', "        <activity", '            android:name=".MainActivity"',
              '            android:exported="true">', "            <intent-filter>", '                <action android:name="android.intent.action.MAIN" />',
              '                <category android:name="android.intent.category.LAUNCHER" />', "            </intent-filter>", "        </activity>",
              "    </application>", "", "</manifest>"]
    return "\n".join(lines) + "\n"


def android_strings(spec, lang):
    out = ['<?xml version="1.0" encoding="utf-8"?>', "<resources>"]
    if lang == spec["app"]["defaultLanguage"]:
        out += ['    <string name="nt_perm_title">Permission needed</string>', '    <string name="nt_perm_settings">Open settings</string>',
                '    <string name="nt_perm_cancel">Cancel</string>']
    for pm in spec["permissions"]:
        out.append(f'    <string name="nt_perm_{pm["type"]}" formatted="false">{xml_text(reason_in(spec, pm, lang))}</string>')
    out.append("</resources>")
    return "\n".join(out) + "\n"


def android_kotlin(spec):
    types = [pm["type"] for pm in spec["permissions"]]
    if not types:
        return None
    gp = spec["app"]["id"] + ".generated"
    out = [f"package {gp}.ui", "",
           "import android.content.Intent", "import android.content.pm.PackageManager", "import android.net.Uri", "import android.os.Build",
           "import android.provider.Settings", "import androidx.activity.compose.rememberLauncherForActivityResult",
           "import androidx.activity.result.contract.ActivityResultContracts", "import androidx.annotation.StringRes",
           "import androidx.compose.material3.AlertDialog", "import androidx.compose.material3.Text", "import androidx.compose.material3.TextButton",
           "import androidx.compose.runtime.Composable", "import androidx.compose.runtime.getValue", "import androidx.compose.runtime.mutableStateOf",
           "import androidx.compose.runtime.remember", "import androidx.compose.runtime.setValue", "import androidx.compose.ui.platform.LocalContext",
           "import androidx.compose.ui.res.stringResource", "import androidx.core.content.ContextCompat", f"import {spec['app']['id']}.R", "",
           "enum class AppPermission(val permissions: List<Pair<String, Int>>, @param:StringRes val reason: Int) {"]
    rows = []
    for t in types:
        items = ", ".join(f'"{p}" to {api}' for p, api in ANDROID[t])
        rows.append(f"    {t.upper()}(listOf({items}), R.string.nt_perm_{t})")
    out.append(",\n".join(rows) + ";")
    out += ["", "    val needed: List<String>",
            "        get() = permissions.filter { Build.VERSION.SDK_INT >= it.second }.map { it.first }", "}", "",
            "@Composable",
            "fun rememberPermissionRequest(permission: AppPermission, onGranted: () -> Unit): () -> Unit {",
            "    val context = LocalContext.current",
            "    var showSettings by remember { mutableStateOf(false) }",
            "    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { result ->",
            "        if (result.values.any { it }) onGranted() else showSettings = true",
            "    }",
            "    if (showSettings) {",
            "        AlertDialog(",
            "            onDismissRequest = { showSettings = false },",
            "            title = { Text(stringResource(R.string.nt_perm_title)) },",
            "            text = { Text(stringResource(permission.reason)) },",
            "            confirmButton = {",
            "                TextButton(onClick = {",
            "                    showSettings = false",
            '                    context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", context.packageName, null)))',
            "                }) { Text(stringResource(R.string.nt_perm_settings)) }",
            "            },",
            "            dismissButton = { TextButton(onClick = { showSettings = false }) { Text(stringResource(R.string.nt_perm_cancel)) } },",
            "        )",
            "    }",
            "    return {",
            "        val needed = permission.needed",
            "        if (needed.all { ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED }) {",
            "            onGranted()",
            "        } else {",
            "            launcher.launch(needed.toTypedArray())",
            "        }",
            "    }",
            "}"]
    return "\n".join(out) + "\n"


def ios_files(spec, target):
    files = {f"{target}/Info.plist": ios_info_plist(spec), f"{target}/InfoPlist.xcstrings": ios_xcstrings(spec)}
    sw = ios_swift(spec)
    if sw:
        files[f"{target}/Generated/Permissions.swift"] = sw
    return files


def android_files(spec):
    pkg = spec["app"]["id"]
    files = {"app/src/main/AndroidManifest.xml": android_manifest(spec)}
    if spec["permissions"]:
        files["app/src/main/res/values/nt_permissions.xml"] = android_strings(spec, spec["app"]["defaultLanguage"])
        for l in spec["app"]["languages"]:
            if l != spec["app"]["defaultLanguage"]:
                files[f"app/src/main/res/values-{res_qualifier(l)}/nt_permissions.xml"] = android_strings(spec, l)
        kt = android_kotlin(spec)
        if kt:
            files[f"app/src/main/java/{pkg.replace('.', '/')}/generated/ui/Permissions.kt"] = kt
    return files
