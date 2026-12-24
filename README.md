# patch-kit

باتش تحديث للـAPK: الباتش بيطلع **٢ إلى ٩ ميجا** بدل ما المستخدم ينزّل الـAPK كامل (١٣٠–١٦٠ ميجا).

أرقام حقيقية من نسختين منشورتين، والباتش بيتطبّق ويطلع نفس الملف **بايت ببايت**:

| التطبيق | من → لـ | APK كامل | الباتش | اللي بيتوفر |
|---|---|---|---|---|
| نيو زي | vc174 → vc175 | 133.62 MB | 2.58 MB | 131.04 MB |
| وِرد | vc512 → vc513 | 162.94 MB | 8.86 MB | 154.08 MB |

## خطوتين بس

### ١) ولّد الباتش (بعد ما الـAPK الجديد يطلع)

```bash
curl -fsSL https://raw.githubusercontent.com/AbdoAlaa2025/patch-kit/main/make_patch.py \
  | python3 - القديم.apk الجديد.apk --out patches/from-<vc-القديم>.patch \
      --from-code <vc-القديم> --to-code <vc-الجديد> --snippet
```

مثال حقيقي:

```bash
curl -fsSL https://raw.githubusercontent.com/AbdoAlaa2025/patch-kit/main/make_patch.py \
  | python3 - newzy-174.apk newzy-175.apk --out patches/from-174.patch \
      --from-code 174 --to-code 175 --snippet
```

المخرج فيه: حجم الباتش · sha256 · ومدخل `patches[]` جاهز.

### ٢) حط المدخل في الفيد وحمّل الملف

- ارفع `patches/from-174.patch` على **نفس أصل الفيد**.
- ضيف المدخل جوه `patches[]` في `release.json` / `version.json`:

```json
{"from": 174, "to": 175, "sizeBytes": 2581392, "sha256": "f34d8673…", "url": "/patches/from-174.patch"}
```

خلّي `patches[]` **مطابق دايماً لآخر نسخة منشورة**. لو الباتش الجديد اتحط في الحقل المفرد `patch` بس وساب `patches[]` فيه مدخل قديم، التطبيق هينزّل الـAPK كامل ومش هتاخد فايدة.

## في التطبيق

انسخ `kotlin/PatchApplier.kt` زي ما هو. بيتحقق من بصمة القديم قبل ما يبدأ، ومن بصمة المخرج بعد ما يخلص. أي فشل ← نزّل الـAPK كامل.

## التحقق قبل النشر

```bash
curl -fsSL https://raw.githubusercontent.com/AbdoAlaa2025/patch-kit/main/make_patch.py \
  | python3 - --apply القديم.apk patches/from-174.patch /tmp/rebuilt.apk
```

لازم يطلع `"match": true`، وبعدها `cmp /tmp/rebuilt.apk الجديد.apk`.

## قواعد

1. الباتش مربوط بنسخة قديمة **بالظبط** (بالبصمة). عايز تخدم نسخ أقدم؟ ولّد باتش لكل واحدة (زي riwaq: ٣٤ باتش).
2. الـAPK القديم لازم يكون **المنشور** نفسه، مش بناء محلي — أي فرق بايت في التوقيع يخلّي البصمة تختلف.
3. الملفات: `make_patch.py` (التوليد والتطبيق) · `PATCH-FORMAT.md` (المواصفة الكاملة) · `kotlin/PatchApplier.kt` (القارئ) · `examples/patches-entry.json`.
