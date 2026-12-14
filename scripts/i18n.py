import json
import re

AR = {
    "No internet connection": "لا يوجد اتصال بالإنترنت",
    "Please sign in again": "سجّل الدخول مرة أخرى",
    "Not found": "غير موجود",
    "Server error. Try again later": "خطأ في الخادم. حاول لاحقاً",
    "Unexpected data from server": "بيانات غير متوقعة من الخادم",
    "Check the fields and try again": "تحقق من الحقول وحاول مرة أخرى",
    "Something went wrong": "حدث خطأ ما",
    "Retry": "إعادة المحاولة",
    "Cancel": "إلغاء",
    "Confirm": "تأكيد",
    "OK": "حسناً",
    "Back": "رجوع",
    "Close": "إغلاق",
    "Add": "إضافة",
    "None": "لا شيء",
    "Loading": "جارٍ التحميل",
    "Nothing here yet": "لا يوجد شيء بعد",
    "Yes": "نعم",
    "No": "لا",
    "Image": "صورة",
    "Delete": "حذف",
    "Save": "حفظ",
    "Edit": "تعديل",
    "Search": "بحث",
    "Open Settings": "فتح الإعدادات",
    "Sign in": "تسجيل الدخول",
    "Email": "البريد الإلكتروني",
    "Password": "كلمة المرور",
    "Forgot password?": "نسيت كلمة المرور؟",
    "Phone number": "رقم الهاتف",
    "Code": "الرمز",
    "Send code": "أرسل الرمز",
    "Verify": "تحقق",
    "Continue with Google": "المتابعة باستخدام Google",
    "Continue with Apple": "المتابعة باستخدام Apple",
    "Sign in with Apple": "تسجيل الدخول باستخدام Apple",
    "Create account": "إنشاء حساب",
    "Continue as guest": "المتابعة كضيف",
    "Your session ended. Please sign in again.": "انتهت جلستك. سجّل الدخول مرة أخرى.",
    "Name": "الاسم",
    "At least 8 characters": "8 أحرف على الأقل",
    "Reset password": "إعادة تعيين كلمة المرور",
    "Send link": "أرسل الرابط",
    "Check your email for a link to reset your password.": "تفقد بريدك الإلكتروني لتجد رابط إعادة تعيين كلمة المرور.",
    "Back to sign in": "العودة لتسجيل الدخول",
    "Sign out": "تسجيل الخروج",
}

BUILT_IN = {"ar": AR}


def langs(spec):
    return spec["app"]["languages"]


def default(spec):
    return spec["app"]["defaultLanguage"]


def translate(spec, text, lang, source):
    own = spec.get("translations", {}).get(lang, {}).get(text)
    if own:
        return own
    if lang == source or lang.split("-")[0] == source.split("-")[0]:
        return text
    if source == "en":
        return BUILT_IN.get(lang.split("-")[0], {}).get(text)
    return None


def source_of(spec, text):
    return "en" if text in AR or (text.isascii() and default(spec) != "en" and not _user_text(spec, text)) else default(spec)


def _user_texts(spec):
    out = set()

    def walk(v):
        if isinstance(v, dict):
            for k, x in v.items():
                if k in ("text", "label", "placeholder", "title") and isinstance(x, str) and x:
                    out.add(x)
                elif k not in ("reasons",):
                    walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(spec.get("pages", []))
    walk(spec.get("components", {}))
    return out


def _user_text(spec, text):
    return text in _user_texts(spec)


def resolve(spec, text, lang):
    src = source_of(spec, text)
    return translate(spec, text, lang, src), src


def ios_xcstrings(spec, keys, named=None):
    named = named or {}
    strings = {}
    missing = {}
    for key in sorted(keys):
        locs = {}
        text = named.get(key, key)
        for lang in langs(spec):
            value, _ = resolve(spec, text, lang)
            if value is None:
                missing.setdefault(lang, []).append(text)
                continue
            locs[lang] = {"stringUnit": {"state": "translated", "value": value}}
        strings[key] = {"extractionState": "manual", "localizations": locs}
    doc = {"sourceLanguage": default(spec), "strings": strings, "version": "1.0"}
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n", missing


LOCALIZED_CALL = re.compile(r'(?:String\(localized:|\bText|\bLabel|\bButton|\bNavigationLink|\bLink|\bMenu|\bPicker|\bTextField|\bSecureField|\bToggle|\bLabeledContent|\bDatePicker|\bSection|\bLocalizedStringKey|'
                            r'EmptyStateView\(text:|actionTitle:|\bcase \.\w+(?:\(\w*\))?:)\(?\s*"((?:[^"\\]|\\.)+)"')


def swift_keys(texts):
    keys = set()
    for t in texts:
        for m in LOCALIZED_CALL.finditer(t):
            k = m.group(1)
            if "\\(" not in k:
                keys.add(k.replace('\\"', '"'))
    return keys


def android_values(spec, strings):
    out = {}
    missing = {}
    for lang in langs(spec):
        vals = {}
        for key, text in strings.items():
            src = "en" if key.startswith("nt_") else default(spec)
            value = translate(spec, text, lang, src)
            if value is None:
                missing.setdefault(lang, []).append(text)
                value = text
            vals[key] = value
        out[lang] = vals
    return out, missing


def merge_missing(*parts):
    out = {}
    for p in parts:
        for lang, items in p.items():
            bucket = out.setdefault(lang, [])
            for i in items:
                if i not in bucket:
                    bucket.append(i)
    return out


LAST_MISSING = {}


def record(platform, missing):
    LAST_MISSING[platform] = missing
