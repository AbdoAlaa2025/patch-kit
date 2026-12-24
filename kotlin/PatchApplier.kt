// PatchApplier.kt — قارئ باتش DSPATCH1 (انسخه زي ما هو في التطبيق)
// المواصفة: PATCH-FORMAT.md · التوليد: make_patch.py
package com.aladdinadv.patchkit

import java.io.*
import java.net.URI
import java.security.MessageDigest
import java.util.zip.InflaterInputStream

/**
 * شرط إلزامي عند اختيار الباتش من `patches[]`: لينك الباتش لازم يكون **https مطلق**.
 * أي مسار نسبي (زي `/patches/from-174.patch`) بيترفض هنا — التطبيق مش بيحل مسارات
 * نسبية على أصل الفيد، ولو قبلناها التحديث بيرجع ينزّل الـAPK كامل من غير ما حد ياخد باله.
 */
fun patchUrlOrNull(raw: String?): String? {
    val u = raw?.trim().orEmpty()
    if (!u.startsWith("https://")) return null
    val uri = try { URI(u) } catch (e: Exception) { return null }
    if (uri.host.isNullOrBlank()) return null
    return u
}

/**
 * يطبّق الباتش على القديم ويكتب الجديد.
 * `patch` لازم يكون اتنزّل من لينك عدّى [patchUrlOrNull]، وأي فشل في التحقق
 * (بصمة القديم · حجم/بصمة المخرج) معناه: ارمي الملف ونزّل الـAPK كامل.
 */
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
                            0 -> { // COPY من الملف القديم
                                val off = zin.readLong(); val len = zin.readLong()
                                src.seek(off)
                                var left = len
                                while (left > 0) {
                                    val n = minOf(left, buf.size.toLong()).toInt()
                                    src.readFully(buf, 0, n)
                                    md.update(buf, 0, n); dst.write(buf, 0, n); left -= n
                                }
                            }
                            1 -> { // ADD بايتات حرفية
                                var left = zin.readLong()
                                while (left > 0) {
                                    val n = minOf(left, buf.size.toLong()).toInt()
                                    zin.readFully(buf, 0, n)
                                    md.update(buf, 0, n); dst.write(buf, 0, n); left -= n
                                }
                            }
                            else -> throw IOException("نوع عملية غريب في الباتش")
                        }
                    }
                    require(dst.length() == newSize) { "حجم المخرج مش مطابق" }
                    require(md.digest().contentEquals(shaNew)) { "بصمة المخرج مش مطابقة" }
                }
            }
        }
    }
}

fun sha256(raf: RandomAccessFile): ByteArray {
    val md = MessageDigest.getInstance("SHA-256")
    val pos = raf.filePointer
    raf.seek(0)
    val b = ByteArray(1 shl 20)
    var left = raf.length()
    while (left > 0) {
        val n = raf.read(b, 0, minOf(left, b.size.toLong()).toInt())
        if (n < 0) break
        md.update(b, 0, n)
        left -= n
    }
    raf.seek(pos)
    return md.digest()
}

fun sha256(f: File): ByteArray {
    val md = MessageDigest.getInstance("SHA-256")
    f.inputStream().use { i ->
        val b = ByteArray(1 shl 20)
        while (true) {
            val n = i.read(b)
            if (n < 0) break
            md.update(b, 0, n)
        }
    }
    return md.digest()
}
