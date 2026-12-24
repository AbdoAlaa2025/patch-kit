# صيغة الباتش DSPATCH1 — المواصفة + كود التطبيق

> الخطوة المولّدة: `make_patch.py` (نفس المجلد). أمر الوالد 24/12: باتش واحد قابل لإعادة الاستخدام لكل تطبيق بيشحن الـAPK كامل.

## ١) الأرقام على آخر نسختين حقيقيتين (متحقَّق بالبايت)

| التطبيق | من → لـ | APK كامل | الباتش | النسبة | اللي بيتوفر |
|---|---|---|---|---|---|
| نيو زي | vc174 → vc175 | 133,621,241 (133.62 MB) | **2,581,392 (2.58 MB)** | 1.9% | 131.04 MB |
| وِرد | vc512 → vc513 | 162,940,400 (162.94 MB) | **8,862,971 (8.86 MB)** | 5.4% | 154.08 MB |

الباتشين اتحسبوا من APK المنشور فعلاً، وكل واحد اتطبّق على القديم وطلع الجديد **مطابق بايت ببايت** (`cmp` نضيف + sha256 = المنشور):
- نيو زي: `885ef631e6ab15645441791954e08190726601d6181ca999c0b0a5db7e17dde0`
- وِرد: `9f2c443694f46eb99e3c29fd0c0dc285b0d35c56a09fde9e463a72e39c82adc4`

**النسبة بتعتمد على حجم الـAPK وتوزيع التغيير، مش ثابتة:** تطبيق كبير أغلب اللي بيتغير فيه موارد = ~٢–٥٪ · تطبيق صغير أغلب اللي بيتغير فيه ديكس = ~٢٢٪. أرقام حقيقية: نيو زي 1.9% · وِرد 5.4% · مِصراف 15.9% · التفعيل والأرشيف 22%. خطط على أساس التوزيع، مش على أساس رقم واحد.

## ٢) الصيغة (كل الأرقام big-endian)

```
header 96 بايت:
  "DSPATCH1"        8
  u32 version = 1   4
  u64 oldSize       8
  u64 newSize       8
  sha256(old)      32
  sha256(new)      32
  u32 opsCount      4
payload: zlib(ops)  ← الباقي بعد الهيدر لحد آخر الملف
```

العمليات متسلسلة وبتغطي الملف الجديد من أول بايت لآخره بالترتيب:

| العملية | البايت | الحقول |
|---|---|---|
| COPY | `0x00` | u64 offset (في الملف القديم) · u64 length |
| ADD | `0x01` | u64 length · ثم `length` بايت حرفية |

كود التطبيق **لازم** يتحقق من: حجم القديم + `sha256(old)` قبل ما يبدأ، وبعد ما يخلص: `sha256(out) == sha256(new)` وحجم المخرج = `newSize`. لو أي واحد فشل → الملف تالف، يتنزّل الـAPK كامل.

## ٣) إزاي الفرق بيتحسب

الـAPK ملف ZIP. الملف بيتقسّم على مدخلاته: كل مدخل من `header_offset` لحد بداية المدخل اللي بعده، والذيل = الفهرس المركزي لحد آخر الملف. المدخل اللي بايتاته زي ما هي (نفس sha1 ونفس الطول) في القديم بيتحوّل `COPY`، والباقي `ADD`. فالباتش ≈ حجم المدخلات اللي اتغيّرت + الفهرس المركزي.

## ٤) كود التطبيق (Kotlin/Android)

> أي تطبيق مش Kotlin/gradle (الألعاب اللي بتتجمّع بـjavac + d8) يستخدم `java/PatchApplier.java` — نفس المنطق بالحرف، ومترجم ومتحقَّق بالبايت (نيو زي vc174→vc175 في 397 مللي، `cmp` نضيف). ولو بتجمّع بـjavac زوّد `-encoding UTF-8` عشان التعليقات العربي.

```kotlin
import java.io.*
import java.security.MessageDigest

fun applyPatch(old: File, patch: File, out: File) {
    DataInputStream(BufferedInputStream(FileInputStream(patch))).use { din ->
        val magic = ByteArray(8); din.readFully(magic)
        require(String(magic, Charsets.US_ASCII) == "DSPATCH1") { "مش باتش DSPATCH1" }
        require(din.readInt() == 1) { "نسخة صيغة مش مدعومة" }
        val oldSize = din.readLong()
        val newSize = din.readLong()
        val shaOld = ByteArray(32).also { din.readFully(it) }
        val shaNew = ByteArray(32).also { din.readFully(it) }
        val ops = din.readInt()

        RandomAccessFile(old, "r").use { src ->
            require(src.length() == oldSize) { "حجم القديم مش مطابق" }
            require(sha256(src).contentEquals(shaOld)) { "بصمة القديم مش مطابقة" }

            DataInputStream(InflaterInputStream(din)).use { zin ->
                RandomAccessFile(out, "rw").use { dst ->
                    dst.setLength(0)
                    val md = MessageDigest.getInstance("SHA-256")
                    val buf = ByteArray(1 shl 20)
                    repeat(ops) {
                        when (zin.read()) {
                            0 -> { // COPY
                                val off = zin.readLong(); val len = zin.readLong()
                                src.seek(off)
                                var left = len
                                while (left > 0) {
                                    val n = minOf(left, buf.size.toLong()).toInt()
                                    src.readFully(buf, 0, n)
                                    md.update(buf, 0, n); dst.write(buf, 0, n); left -= n
                                }
                            }
                            1 -> { // ADD
                                var left = zin.readLong()
                                while (left > 0) {
                                    val n = minOf(left, buf.size.toLong()).toInt()
                                    zin.readFully(buf, 0, n)
                                    md.update(buf, 0, n); dst.write(buf, 0, n); left -= n
                                }
                            }
                            else -> throw IOException("نوع عملية غريب")
                        }
                    }
                    require(dst.length() == newSize) { "حجم المخرج مش مطابق" }
                    require(md.digest().contentEquals(shaNew)) { "بصمة المخرج مش مطابقة" }
                }
            }
        }
    }
}

fun sha256(f: File): ByteArray {
    val md = MessageDigest.getInstance("SHA-256")
    f.inputStream().use { i ->
        val b = ByteArray(1 shl 20)
        while (true) { val n = i.read(b); if (n < 0) break; md.update(b, 0, n) }
    }
    return md.digest()
}
```

## ٥) التوليد (في بناء النسخة)

```bash
python3 make_patch.py <الـAPK القديم> <الـAPK الجديد> \
    --out patches/from-<vc القديم>.patch --from-code <vc القديم> --to-code <vc الجديد> \
    --base https://<أصل الفيد> --snippet
```
المخرج فيه الحجم والبصمة ومدخل `patches[]` جاهز للفيد بلينك مطلق.

## ٥.١) شرط إلزامي: لينك الباتش https مطلق

`url` في مدخل `patches[]` **لازم** يكون `https://` مطلق. المسار النسبي (`/patches/from-174.patch`) مرفوض في التطبيق، والنتيجة إن التحديث بيرجع ينزّل الـAPK كامل من غير أي رسالة.

- المولّد بيرفض `--base` مش بدايته `https://`، ولو مضفتش `--base` بيطبع تحذير إن الرابط مش جاهز.
- القارئ بيستخدم `patchUrlOrNull()` (Kotlin و Java): بيرجّع `null` لأي لينك مش https مطلق أو من غير host. لينك `null` = التطبيق يروح للـAPK الكامل.

## ٦) قواعد مهمة

1. الباتش مربوط بنسخة قديمة **بالظبط** (بالبصمة). لازم باتش لكل نسخة حديثة تحبها تخدم، زي riwaq (34 باتش). لو مفيش باتش من نسخة المستخدم → الـAPK الكامل.
2. الـAPK القديم لازم يكون **المنشور** نفسه، مش بناء محلي — أي فرق بايت في التوقيع يخلّي البصمة تختلف.
3. الباتش نفسه بيتحط في نفس أصل الفيد، ومدخل الفيد: `{"from": <vc>, "to": <vc>, "sizeBytes": <n>, "sha256": "<hex>", "url": "https://<أصل الفيد>/patches/from-<vc>.patch"}` — **اللينك مطلق، مش نسبي**.
4. **مفيش تعديل على أي فيد أو ريبو من غير أمر الوالد** — ده ملف مواصفة + أداة بس.
5. التطبيقات اللي عندها صيغة باتش شغالة ومتحقَّقة (مِصراف `EMDIF1`، فكرة `IDP1`) تفضل على صيغتها. الكِت للباقي.
