#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_patch.py — خطوة باتش واحدة قابلة لإعادة الاستخدام (أمر الوالد 24/12).

بتاخد APK قديم + APK جديد وتطلّع:
  - ملف باتش صغير (DSPATCH1)
  - حجمه + sha256
  - مدخل `patches[]` جاهز للفيد
  - وتتحقق إن الباتش بيرجّع الجديد **بالبايت** (sha256 متساوي).

الصيغة (DSPATCH1) — كل الأرقام big-endian:
  header 96 بايت:
    "DSPATCH1" (8) · u32 version=1 (4) · u64 oldSize (8) · u64 newSize (8)
    · sha256(old) 32 · sha256(new) 32 · u32 opsCount (4)
  payload: zlib(ops) — ops متسلسلة بترتيب تغطية الملف الجديد من أول بايت لآخره:
    COPY: 0x00 · u64 offset · u64 length        (من الملف القديم)
    ADD : 0x01 · u64 length · bytes[length]      (بايتات حرفية)

طريقة حساب الفرق: الـAPK ملف ZIP — بنقسم الملف على مدخلاته (كل مدخل من
`header_offset` لحد بداية المدخل اللي بعده، والذيل = الفهرس المركزي لحد آخر
الملف). المدخل اللي بايتاته زي ما هي في القديم (نفس sha1 ونفس الطول) بيتحوّل
COPY، والباقي ADD. فالباتش بيبقى تقريباً = حجم المدخلات اللي اتغيّرت + الفهرس.

الاستخدام:
  python3 make_patch.py old.apk new.apk --out /tmp/x.patch \
      --from-code 512 --to-code 513 --base https://wird-download.pages.dev --snippet

شرط إلزامي: لينك الباتش في `patches[]` لازم يكون **https مطلق** (مع --base).
المسار النسبي بيترفض في التطبيق، والباتش كده مش بيوصل للمستخدم.
  python3 make_patch.py --apply old.apk /tmp/x.patch out.apk

  خرج --snippet (و--snippet-out FILE): JSON صافي على stdout بس، مناسب للـpipe
  في json.load. التفاصيل والتحذيرات كلها على stderr.
"""
import hashlib
import json
import mmap
import os
import struct
import sys
import zipfile
import zlib

MAGIC = b"DSPATCH1"
VERSION = 1
HDR = 96


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _spans(path):
    """[(start, end)] تغطي الملف كله بالترتيب: مدخلات ZIP ثم الفهرس المركزي."""
    with zipfile.ZipFile(path) as zf:
        infos = sorted(zf.infolist(), key=lambda i: i.header_offset)
        start_dir = zf.start_dir
    out = []
    cur = 0
    for inf in infos:
        s = inf.header_offset
        if s < cur:          # تداخل غريب — نتجاهل المدخل ونسيبه في الكتلة اللي قبله
            continue
        if s > cur:
            out.append((cur, s))
        out.append((s, s))   # يُملأ لاحقاً بحدود المدخل التالي
        cur = s
    # نبني الحدود: نهاية كل مدخل = بداية اللي بعده، والأخير = start_dir
    starts = [inf.header_offset for inf in infos]
    out = []
    cur = 0
    for i, inf in enumerate(infos):
        s = inf.header_offset
        e = starts[i + 1] if i + 1 < len(starts) else start_dir
        if s < cur or e < s:
            continue
        if s > cur:
            out.append((cur, s))
        out.append((s, e))
        cur = e
    if cur < start_dir:
        out.append((cur, start_dir))
    out.append((start_dir, os.path.getsize(path)))
    return out


def _index(mm, spans):
    idx = {}
    for s, e in spans:
        if e <= s:
            continue
        h = hashlib.sha1(mm[s:e]).hexdigest()
        idx.setdefault((h, e - s), (s, e))
    return idx


def build(old, new, out_path, from_code=None, to_code=None, base=None):
    old_size, new_size = os.path.getsize(old), os.path.getsize(new)
    old_sha, new_sha = sha256_file(old), sha256_file(new)
    with open(old, "rb") as fo, open(new, "rb") as fn:
        mo = mmap.mmap(fo.fileno(), 0, access=mmap.ACCESS_READ)
        mn = mmap.mmap(fn.fileno(), 0, access=mmap.ACCESS_READ)
        idx = _index(mo, _spans(old))
        ops = []           # (kind, a, b)  kind 0=COPY 1=ADD
        copied = added = 0
        for s, e in _spans(new):
            if e <= s:
                continue
            h = hashlib.sha1(mn[s:e]).hexdigest()
            hit = idx.get((h, e - s))
            if hit:
                ops.append((0, hit[0], e - s))
                copied += e - s
            else:
                ops.append((1, s, e - s))
                added += e - s
        # كتابة الباتش: هيدر ثم zlib متدفق
        with open(out_path, "wb") as f:
            f.write(MAGIC + struct.pack(">IQQ", VERSION, old_size, new_size)
                    + bytes.fromhex(old_sha) + bytes.fromhex(new_sha)
                    + struct.pack(">I", len(ops)))
            co = zlib.compressobj(9)
            for kind, a, ln in ops:
                if kind == 0:
                    f.write(co.compress(b"\x00" + struct.pack(">QQ", a, ln)))
                else:
                    f.write(co.compress(b"\x01" + struct.pack(">Q", ln)))
                    step = 1 << 20
                    off = a
                    left = ln
                    while left:
                        n = min(step, left)
                        f.write(co.compress(mn[off:off + n]))
                        off += n
                        left -= n
            f.write(co.flush())
        mo.close()
        mn.close()
    size = os.path.getsize(out_path)
    psha = sha256_file(out_path)
    res = {
        "old": {"path": old, "size": old_size, "sha256": old_sha, "fromCode": from_code},
        "new": {"path": new, "size": new_size, "sha256": new_sha, "versionCode": to_code},
        "patch": {"path": out_path, "sizeBytes": size, "sha256": psha,
                  "ops": len(ops), "copiedBytes": copied, "addedBytes": added},
        "ratio": round(size / new_size, 4) if new_size else None,
    }
    if from_code is not None:
        res["feed_entry"] = {"from": from_code, "sizeBytes": size, "sha256": psha}
        if base:
            res["feed_entry"]["url"] = base.rstrip("/") + "/patches/from-%d.patch" % from_code
        if to_code is not None:
            res["feed_entry"]["to"] = to_code
    return res


def apply(old, patch, out):
    with open(patch, "rb") as f:
        head = f.read(HDR)
        if head[:8] != MAGIC:
            raise SystemExit("مش باتش DSPATCH1: %r" % head[:8])
        ver, old_size, new_size = struct.unpack(">IQQ", head[8:28])
        if ver != VERSION:
            raise SystemExit("نسخة صيغة مش مدعومة: %d" % ver)
        want_old, want_new = head[28:60].hex(), head[60:92].hex()
        n_ops = struct.unpack(">I", head[92:96])[0]
        if os.path.getsize(old) != old_size or sha256_file(old) != want_old:
            raise SystemExit("الـAPK القديم مش مطابق (حجم/بصمة)")
        d = zlib.decompressobj()
        buf = b""
        h = hashlib.sha256()
        written = 0
        with open(old, "rb") as fo, open(out, "wb") as fw:
            mo = mmap.mmap(fo.fileno(), 0, access=mmap.ACCESS_READ)
            got = 0

            def need(n):
                nonlocal buf
                while len(buf) < n:
                    chunk = d.decompress(f.read(1 << 20))
                    if not chunk and d.eof:
                        raise SystemExit("الباتش خلص بدري")
                    buf += chunk

            while got < n_ops:
                need(1)
                kind = buf[0]
                if kind == 0:
                    need(17)
                    off, ln = struct.unpack(">QQ", buf[1:17])
                    buf = buf[17:]
                    h.update(mo[off:off + ln])
                    fw.write(mo[off:off + ln])
                    written += ln
                elif kind == 1:
                    need(9)
                    ln = struct.unpack(">Q", buf[1:9])[0]
                    buf = buf[9:]
                    left = ln
                    while left:
                        need(min(left, 1 << 20))
                        take = min(left, len(buf), 1 << 20)
                        h.update(buf[:take])
                        fw.write(buf[:take])
                        buf = buf[take:]
                        written += take
                        left -= take
                else:
                    raise SystemExit("نوع عملية غريب: %d" % kind)
                got += 1
            mo.close()
    ok = (written == new_size and h.hexdigest() == want_new)
    return {"out": out, "bytes": written, "sha256": h.hexdigest(),
            "expected_size": new_size, "expected_sha256": want_new, "match": ok}


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return
    if a[0] == "--apply":
        print(json.dumps(apply(a[1], a[2], a[3]), ensure_ascii=False, indent=1))
        return
    old, new = a[0], a[1]
    out = "/tmp/patch.bin"
    from_code = to_code = None
    if "--out" in a:
        out = a[a.index("--out") + 1]
    if "--from-code" in a:
        from_code = int(a[a.index("--from-code") + 1])
    if "--to-code" in a:
        to_code = int(a[a.index("--to-code") + 1])
    base = a[a.index("--base") + 1] if "--base" in a else None
    if base is not None and not base.startswith("https://"):
        raise SystemExit("--base لازم يبدأ بـ https:// (الرابط المطلق شرط إلزامي)")
    res = build(old, new, out, from_code, to_code, base)
    snippet = ("--snippet" in a) or ("--snippet-out" in a)
    # وضع الـsnippet: stdout = JSON صافي بس (يتعمله pipe في json.load)، وكل الكلام على stderr.
    if snippet:
        print(json.dumps(res, ensure_ascii=False, indent=1), file=sys.stderr)
        if from_code is None:
            raise SystemExit("--snippet محتاج --from-code")
        e = dict(res["feed_entry"])
        if "url" not in e:
            e["url"] = "https://<أصل-الفيد>/patches/from-%d.patch" % from_code
            sys.stderr.write("تحذير: مفيش --base، فالرابط ده مش جاهز. "
                             "الرابط لازم https مطلق — المسار النسبي بيترفض في التطبيق.\n")
        line = json.dumps(e, ensure_ascii=False)
        if "--snippet-out" in a:
            path = a[a.index("--snippet-out") + 1]
            with open(path, "w") as f:
                f.write(line + "\n")
            sys.stderr.write("مدخل patches[] اتكتب في %s\n" % path)
        else:
            print(line)
        return
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
