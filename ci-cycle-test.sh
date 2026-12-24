#!/usr/bin/env bash
# دورة نشر كاملة: توليد → pipe للـJSON → تطبيق → مقارنة sha
set -euo pipefail
KIT="${1:?path to make_patch.py}"
OLD="${2:?old apk}"; NEW="${3:?new apk}"; FROMC="${4:?from vc}"; TOC="${5:?to vc}"; BASE="${6:?base url}"
WORK=$(mktemp -d)
PATCH="$WORK/from-$FROMC.patch"

ENTRY=$(python3 "$KIT" "$OLD" "$NEW" --out "$PATCH" --from-code "$FROMC" --to-code "$TOC" --base "$BASE" --snippet 2>"$WORK/log.txt")
echo "$ENTRY" | python3 -c "import json,sys; d=json.load(sys.stdin); print('JSON OK:', d['from'], '→', d['to'], d['sizeBytes'], 'بايت'); assert d['url'].startswith('https://'), 'لينك مش مطلق'; assert d['sizeBytes'] == $(stat -c%s "$PATCH"), 'حجم مش مطابق للملف'"

python3 "$KIT" --apply "$OLD" "$PATCH" "$WORK/rebuilt.apk" | python3 -c "import json,sys; d=json.load(sys.stdin); print('APPLY:', d['match'], d['bytes']); assert d['match'] is True"

cmp "$WORK/rebuilt.apk" "$NEW"
A=$(sha256sum "$WORK/rebuilt.apk" | cut -d' ' -f1); B=$(sha256sum "$NEW" | cut -d' ' -f1)
echo "SHA: $A"
[ "$A" = "$B" ] && echo "CYCLE OK ($(stat -c%s "$PATCH") بايت باتش · $(stat -c%s "$NEW") بايت APK)"
rm -rf "$WORK"
