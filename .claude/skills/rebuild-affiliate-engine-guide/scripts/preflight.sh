#!/usr/bin/env bash
# Check the screenshot site is ready for capture_setup_screens.py. Never prints the key.
C="${CONTAINER:-affiliate-engine-guide-wordpress-1}"
H="${HOST:-affiliate-engine-guide.affiliatemarketconnect.com}"
fail=0
say() { printf '%-14s %s\n' "$1" "$2"; }
if getent hosts "$H" >/dev/null; then say dns "ok ($H)"; else say dns "FAIL: $H does not resolve on this host"; fail=1; fi
if ! docker ps --format '{{.Names}}' | grep -qx "$C"; then say container "FAIL: $C not running"; exit 1; fi
wp() { docker exec "$C" wp --allow-root "$@" 2>/dev/null; }
t=$(wp option get stylesheet); [ "$t" = affiliate-engine ] && say theme ok || { say theme "FAIL: active theme is '$t'"; fail=1; }
out=$(wp eval '
$k = Affiliate_Engine_Theme_check_key();
printf("%-14s %s\n", "key", $k["status"] === "ok" ? "ok" : "FAIL: ".$k["status"]);
printf("%-14s %s\n", "key source", Affiliate_Engine_Theme_key_from_config() !== "" ? "WARN: wp-config.php (settings shot will say Set in wp-config.php.)" : "settings");
$s = Affiliate_Engine_Theme_get_settings();
printf("%-14s %s\n", "affiliate link", $s["redirect_url"] !== "" ? "set" : "WARN: empty (email setup will fail)");
$d = Affiliate_Engine_Theme_domain_get();
printf("%-14s %s\n", "domain", is_wp_error($d) || ! $d ? "FAIL: none" : Affiliate_Engine_Theme_domain_send_status($d)." (05b is kept unless pending)");
' | sed -E 's/re_[A-Za-z0-9_]+/re_[key]/g')
echo "$out"; echo "$out" | grep -q FAIL && fail=1
seq=$(wp eval 'Affiliate_Engine_Theme_sequences_render_section();' | sed 's/<[^>]*>/ /g' | tr -s ' \n' | grep -oE '(Centered|Split|Long Form) [0-9] emails over [0-9]+ days [A-Za-z ]{0,12}' | sed -E 's/ emails over [0-9]+ days//')
echo "$seq" | grep -c ' Live' | grep -qx 3 && say sequences "ok (3 Live)" || { say sequences "FAIL:"; echo "$seq" | sed 's/^/               /'; fail=1; }
[ $fail = 0 ] && echo "READY" || echo "NOT READY"
exit $fail
