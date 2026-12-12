#!/usr/bin/env bash
# Mechanical checks from workflows/build_affiliate_engine_guide.md. Run from /home/tevis/WAT.
cd /home/tevis/WAT || exit 1
Z=deliverables/affiliate-engine.zip; P=deliverables/affiliate-engine-guide.pdf
WT=/home/tevis/affiliate-engine; S=.tmp/affiliate-engine-guide/screens; OUT=.tmp/affiliate-engine-guide/verify
rm -rf "$OUT"; mkdir -p "$OUT"; bad=0
echo "== zip"
unzip -l $Z | grep -q ' affiliate-engine/style.css$' || { echo "FAIL style.css not one level down"; bad=1; }
unzip -Z1 $Z | grep -qE '(^|/)(CLAUDE|AGENTS)\.md$' && { echo "FAIL dev docs in zip"; bad=1; }
zipinfo $Z | awk 'NR>2 && /^[d-]/{print $1}' | sort | uniq -c
zipinfo $Z | awk 'NR>2 && /^[d-]/ && $1!="drwxr-xr-x" && $1!="-rw-r--r--"' | grep -q . && { echo "FAIL bad modes"; bad=1; }
.venv/bin/python tools/build_theme_zip.py --out "$OUT/head.zip" >/dev/null 2>&1
diff -q <(unzip -v $Z | awk '{print $7,$8}' | sort) <(unzip -v "$OUT/head.zip" | awk '{print $7,$8}' | sort) >/dev/null \
  && echo "zip = affiliate-engine HEAD ($(git -C $WT log -1 --format=%h))" || echo "NOTE zip differs from affiliate-engine HEAD (rebuild it if the theme changed)"
mkdir -p "$OUT/x"; unzip -q $Z -d "$OUT/x"; find "$OUT/x" -name '*.php' -exec php -l {} \; | grep -v '^No syntax errors' && bad=1
echo "== labels"
awk '/^   T=\/home\/tevis\/affiliate-engine/{f=1} f&&/^   ```/{exit} f' workflows/build_affiliate_engine_guide.md | sed 's/^   //' > "$OUT/labels.sh"
miss=$(bash "$OUT/labels.sh"); [ -z "$miss" ] && echo "label grep clean" || { echo "$miss"; bad=1; }
echo "== pdf"
pdfinfo $P | grep -E 'Pages|Page size'; stat -c '%s bytes' $P
pdffonts $P | awk 'NR>2{sub(/^[A-Z]+\+/,"",$1);print $1,$(NF-4)}' | sort | uniq -c
pdffonts $P | awk 'NR>2 && $(NF-4)!="yes"' | grep -q . && { echo "FAIL unembedded font"; bad=1; }
pdftotext $P - | grep -q DRAFT && { echo "FAIL DRAFT text in final"; bad=1; }
pdftotext $P - | grep -qiE 'affiliate-engine-guide|affiliate-engine-guide\.affiliatemarket' && { echo "FAIL test domain in text"; bad=1; }
echo "== ocr"
for f in $S/*.png; do tesseract "$f" - --psm 11 2>/dev/null | grep -iE 'affiliate-engine-guide|affiliate-engine-guide\.|affiliatemarketconnect\.com/|tevis|johnston|gmail|WP Guide|wp-config|re_[A-Za-z0-9]{4}' | sed "s|^|FAIL $(basename $f): |"; done | tee "$OUT/ocr.txt"
[ -s "$OUT/ocr.txt" ] && bad=1
pdftoppm -r 90 -png $P "$OUT/page" && echo "page renders: $OUT/page-*.png"
[ $bad = 0 ] && echo "MECHANICAL CHECKS PASS — now view changed shots and the page renders" || echo "CHECKS FAILED"
exit $bad
