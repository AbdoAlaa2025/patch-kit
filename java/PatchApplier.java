// PatchApplier.java — قارئ باتش DSPATCH1 لأي تطبيق مش بيتبني بـKotlin/gradle
// (الألعاب اللي بتتجمّع بـjavac + d8 وينحقن classes2.dex).
// نفس المنطق بالظبط اللي في kotlin/PatchApplier.kt: COPY/ADD + تحقق sha قبل وبعد.
package com.aladdinadv.patchkit;

import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.net.URI;
import java.security.MessageDigest;
import java.util.zip.InflaterInputStream;

public final class PatchApplier {

    private static final int MAGIC_LEN = 8;
    private static final int HASH_LEN = 32;
    private static final int HEADER_LEN = 96;
    private static final int BUF = 1 << 20;

    private PatchApplier() {}

    /**
     * شرط إلزامي عند اختيار الباتش من patches[]: لينك الباتش لازم يكون https مطلق.
     * أي مسار نسبي (زي "/patches/from-174.patch") بيرجع null — التطبيق مش بيحل
     * مسارات نسبية على أصل الفيد، ولو قبلناها التحديث بيرجع ينزّل الـAPK كامل.
     */
    public static String patchUrlOrNull(String raw) {
        if (raw == null) return null;
        String u = raw.trim();
        if (!u.startsWith("https://")) return null;
        try {
            URI uri = new URI(u);
            if (uri.getHost() == null || uri.getHost().isEmpty()) return null;
        } catch (Exception e) {
            return null;
        }
        return u;
    }

    /**
     * يطبّق الباتش على القديم ويكتب الجديد.
     * أي فشل (بصمة القديم · حجم/بصمة المخرج) = ارمي الملف ونزّل الـAPK كامل.
     */
    public static void applyPatch(File old, File patch, File out) throws IOException {
        DataInputStream din = new DataInputStream(new BufferedInputStream(new FileInputStream(patch)));
        try {
            byte[] magic = new byte[MAGIC_LEN];
            din.readFully(magic);
            if (!"DSPATCH1".equals(new String(magic, "US-ASCII"))) {
                throw new IOException("مش باتش DSPATCH1");
            }
            if (din.readInt() != 1) throw new IOException("نسخة صيغة مش مدعومة");
            long oldSize = din.readLong();
            long newSize = din.readLong();
            byte[] shaOld = new byte[HASH_LEN];
            din.readFully(shaOld);
            byte[] shaNew = new byte[HASH_LEN];
            din.readFully(shaNew);
            int ops = din.readInt();

            RandomAccessFile src = new RandomAccessFile(old, "r");
            try {
                if (src.length() != oldSize) throw new IOException("حجم القديم مش مطابق");
                if (!MessageDigest.isEqual(sha256(src), shaOld)) {
                    throw new IOException("بصمة القديم مش مطابقة");
                }
                DataInputStream zin = new DataInputStream(new InflaterInputStream(din));
                RandomAccessFile dst = new RandomAccessFile(out, "rw");
                try {
                    dst.setLength(0);
                    MessageDigest md = MessageDigest.getInstance("SHA-256");
                    byte[] buf = new byte[BUF];
                    for (int i = 0; i < ops; i++) {
                        int kind = zin.read();
                        if (kind == 0) {                 // COPY من الملف القديم
                            long off = zin.readLong();
                            long len = zin.readLong();
                            src.seek(off);
                            long left = len;
                            while (left > 0) {
                                int n = (int) Math.min(left, (long) buf.length);
                                src.readFully(buf, 0, n);
                                md.update(buf, 0, n);
                                dst.write(buf, 0, n);
                                left -= n;
                            }
                        } else if (kind == 1) {          // ADD بايتات حرفية
                            long left = zin.readLong();
                            while (left > 0) {
                                int n = (int) Math.min(left, (long) buf.length);
                                zin.readFully(buf, 0, n);
                                md.update(buf, 0, n);
                                dst.write(buf, 0, n);
                                left -= n;
                            }
                        } else {
                            throw new IOException("نوع عملية غريب في الباتش");
                        }
                    }
                    if (dst.length() != newSize) throw new IOException("حجم المخرج مش مطابق");
                    if (!MessageDigest.isEqual(md.digest(), shaNew)) {
                        throw new IOException("بصمة المخرج مش مطابقة");
                    }
                } finally {
                    dst.close();
                }
            } finally {
                src.close();
            }
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IOException("SHA-256 مش متاح", e);
        } finally {
            din.close();
        }
    }

    /** بصمة الملف من مقبض مفتوح (بيسيب موضع القراءة زي ما هو). */
    public static byte[] sha256(RandomAccessFile raf) throws IOException {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            long pos = raf.getFilePointer();
            raf.seek(0);
            byte[] b = new byte[BUF];
            long left = raf.length();
            while (left > 0) {
                int n = raf.read(b, 0, (int) Math.min(left, (long) b.length));
                if (n < 0) break;
                md.update(b, 0, n);
                left -= n;
            }
            raf.seek(pos);
            return md.digest();
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IOException("SHA-256 مش متاح", e);
        }
    }

    public static byte[] sha256(File f) throws IOException {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            FileInputStream in = new FileInputStream(f);
            try {
                byte[] b = new byte[BUF];
                int n;
                while ((n = in.read(b)) > 0) md.update(b, 0, n);
            } finally {
                in.close();
            }
            return md.digest();
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IOException("SHA-256 مش متاح", e);
        }
    }
}
