# patch-kit

باتش تحديث للـAPK: المستخدم بينزّل **جزء من الملف** بدل الـAPK كامل.

**النسبة مش ثابتة** — بتعتمد على حجم الـAPK وتوزيع التغيير. تطبيق ١٦٠ ميجا أغلب اللي بيتغير فيه موارد = الباتش ~٥٪. تطبيق ١١ ميجا أغلب اللي بيتغير فيه ديكس = الباتش ~٢٢٪. الأرقام الحقيقية اللي عندنا:

| التطبيق | من → لـ | APK كامل | الباتش | النسبة | اللي بيتوفر |
|---|---|---|---|---|---|
| نيو زي | vc174 → vc175 | 133.62 MB | 2.58 MB | **1.9%** | 131.04 MB |
| وِرد | vc512 → vc513 | 162.94 MB | 8.86 MB | **5.4%** | 154.08 MB |
| مِصراف | vc150 → vc151 | 14.81 MB | 2.36 MB | **15.9%** | 12.45 MB |
| التفعيل | نسخة أخيرة | 10.97 MB | 2.44 MB | **22%** | 8.53 MB |
| الأرشيف | نسخة أخيرة | 10.59 MB | — | **22%** | — |

نيو زي ووِرد: مولّدين بالكِت ده ومتحقَّقين بالبايت (الباتش بيتطبّق ويطلع نفس الملف المنشور). مِصراف والتفعيل والأرشيف: من باتشات منشورة/مقاسة فعلًا عند أصحابها — للتخطيط مش للتوقّع.

> التطبيقات اللي عندها صيغة باتش شغالة ومتحقَّقة (زي مِصراف و فكرة) **تفضل على صيغتها** — الكِت للباقي.

## خطوتين بس

### ١) ولّد الباتش (بعد ما الـAPK الجديد يطلع)

```bash
curl -fsSL https://raw.githubusercontent.com/AbdoAlaa2025/patch-kit/main/make_patch.py \
  | python3 - القديم.apk الجديد.apk --out patches/from-<vc-القديم>.patch \
      --from-code <vc-القديم> --to-code <vc-الجديد> \
      --base https://<أصل-الفيد> --snippet
```

مثال حقيقي:

```bash
curl -fsSL https://raw.githubusercontent.com/AbdoAlaa2025/patch-kit/main/make_patch.py \
  | python3 - newzy-174.apk newzy-175.apk --out patches/from-174.patch \
      --from-code 174 --to-code 175 \
      --base https://newzy-releases.pages.dev --snippet
```

المخرج فيه: حجم الباتش · sha256 · ومدخل `patches[]` جاهز بلينك **https مطلق**.

**خرج `--snippet` JSON صافي على stdout بس** — مناسب للـpipe في `json.load`؛ التفاصيل والتحذيرات كلها على `stderr`. وفيه كمان `--snippet-out FILE` لو تحب تكتب المدخل في ملف:

```bash
ENTRY=$(curl -fsSL https://raw.githubusercontent.com/AbdoAlaa2025/patch-kit/main/make_patch.py \
  | python3 - newzy-174.apk newzy-175.apk --out patches/from-174.patch \
      --from-code 174 --to-code 175 --base https://newzy-releases.pages.dev --snippet)
echo "$ENTRY" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['from'], d['sizeBytes'])"
```

ودورة النشر الكاملة (توليد → pipe للـJSON → تطبيق → مقارنة sha) موجودة كسكربت: `ci-cycle-test.sh`.

### ٢) حط المدخل في الفيد وحمّل الملف

- ارفع `patches/from-174.patch` على **نفس أصل الفيد**.
- ضيف المدخل جوه `patches[]` في `release.json` / `version.json`:

```json
{"from": 174, "to": 175, "sizeBytes": 2581392, "sha256": "f34d8673…", "url": "https://newzy-releases.pages.dev/patches/from-174.patch"}
```

## ⚠️ شرط إلزامي: لينك الباتش https مطلق

**ممنوع** مسار نسبي زي `"/patches/from-174.patch"`. التطبيق بيرفضه، والنتيجة إن كل التحديثات ترجع تنزّل الـAPK كامل من غير ما حد ياخد باله. ده اللي حصل فعلًا في مِصراف: الباتش كان موجود وشغال، بس الـparser بيقبل `url.startsWith("https://")` بس، فالمسار النسبي اتشال من اللستة.

- المولّد بيرفض `--base` مش بدايته `https://`، ولو مفيش `--base` بيطبع تحذير إن الرابط مش جاهز.
- القارئ (Kotlin و Java) فيه `patchUrlOrNull()` بيرجّع `null` لأي حاجة مش https مطلق — استخدمها قبل ما تنزّل الباتش.
- خلّي `patches[]` **مطابق دايماً لآخر نسخة منشورة**. لو الباتش الجديد اتحط في الحقل المفرد `patch` بس، التطبيق هينزّل الـAPK كامل.

## في التطبيق

| نوع التطبيق | الملف |
|---|---|
| Kotlin (gradle) | `kotlin/PatchApplier.kt` |
| أي تطبيق مش Kotlin/gradle — الألعاب اللي بتتجمّع بـjavac + d8 | `java/PatchApplier.java` |

الاتنين بنفس المنطق: تحقق من بصمة القديم قبل ما يبدأ، ومن حجم/بصمة المخرج بعد ما يخلص. أي فشل ← ارمي الملف ونزّل الـAPK كامل.

الاتنين **اتجمّعوا واتجرّبوا فعليًا** على باتش نيو زي vc174 → vc175: طلعوا نفس الـAPK المنشور بايت ببايت (`cmp` نضيف) في ~٤٠٠ مللي.

**ملاحظة للبناء:** الملفين فيهم تعليقات عربي، فمحتاجين ترميز UTF-8:

```bash
javac -encoding UTF-8 --release 8 -d out src/com/aladdinadv/patchkit/PatchApplier.java
kotlinc -encoding UTF-8 PatchApplier.kt -d out
```

## التحقق قبل النشر

```bash
curl -fsSL https://raw.githubusercontent.com/AbdoAlaa2025/patch-kit/main/make_patch.py \
  | python3 - --apply القديم.apk patches/from-174.patch /tmp/rebuilt.apk
```

لازم يطلع `"match": true`، وبعدها `cmp /tmp/rebuilt.apk الجديد.apk`.

## قواعد

1. الباتش مربوط بنسخة قديمة **بالظبط** (بالبصمة). عايز تخدم نسخ أقدم؟ ولّد باتش لكل واحدة (زي riwaq: ٣٤ باتش · فكرة: باتش لكل ABI من 91 و92 و93).
2. الـAPK القديم لازم يكون **المنشور** نفسه، مش بناء محلي — أي فرق بايت في التوقيع يخلّي البصمة تختلف.
3. التطبيقات اللي بتنشر أكتر من APK (arm64/arm32) محتاجة باتش لكل معمارية، ولينك مطلق لكل واحد.
4. الملفات: `make_patch.py` (التوليد والتطبيق) · `PATCH-FORMAT.md` (المواصفة الكاملة) · `kotlin/PatchApplier.kt` · `java/PatchApplier.java` · `examples/patches-entry.json`.
