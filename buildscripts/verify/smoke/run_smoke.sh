#!/bin/bash -e
# A/B host smoke: build mpv_smoke.c against two macOS xcframework tarballs and diff the output.
#
#   run_smoke.sh <baseline-macos.tar.gz> <new-macos.tar.gz> [out-dir]

set -o pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
. ./include/path.sh

[ $# -ge 2 ] || die "usage: run_smoke.sh <baseline-macos.tar.gz> <new-macos.tar.gz> [out-dir]"
base_tar="$1" new_tar="$2" out="${3:-$OUT_ROOT/smoke}"
headers="$PREFIX_ROOT/macos-arm64/mpv/include"
[ -f "$headers/mpv/client.h" ] || die "missing $headers (build macos-arm64 first)"
arch="$(uname -m)"

rm -rf "$out"
mkdir -p "$out"

run_one() {
	local label="$1" tarball="$2" dir="$out/$1" rpaths=()
	mkdir -p "$dir/fw" "$dir/work"
	tar -xzf "$tarball" --strip-components 1 -C "$dir/fw"
	for slice in "$dir"/fw/*.xcframework/macos-arm64_x86_64; do
		rpaths+=("-Wl,-rpath,$slice")
	done
	xcrun clang -arch "$arch" -Wall -Werror -I "$headers" -I "$PREFIX_ROOT/macos-arm64/ffmpeg/include" \
		-F "$dir/fw/Mpv.xcframework/macos-arm64_x86_64" -framework Mpv \
		-F "$dir/fw/Avcodec.xcframework/macos-arm64_x86_64" -framework Avcodec "${rpaths[@]}" \
		verify/smoke/mpv_smoke.c -o "$dir/mpv_smoke"
	# Prove the binary resolves frameworks from this tarball only.
	DYLD_PRINT_LIBRARIES=1 "$dir/mpv_smoke" "$dir/work" >"$dir/output.txt" 2>"$dir/dyld.txt" || true
	grep -o '[^ ]*\.framework/Versions/A/[A-Za-z0-9]*' "$dir/dyld.txt" | grep -v '^/System/' | sort -u \
		>"$dir/loaded-frameworks.txt" || true
	local foreign ours
	foreign="$(grep -vc "^$dir/fw/" "$dir/loaded-frameworks.txt" || true)"
	ours="$(grep -c "^$dir/fw/" "$dir/loaded-frameworks.txt" || true)"
	[ "$foreign" -eq 0 ] && [ "$ours" -eq 18 ] ||
		die "[$label] expected 18 frameworks from its tarball, got $ours (+$foreign foreign; see $dir/loaded-frameworks.txt)"
	log "[$label] $(tail -n 1 "$dir/output.txt") ($ours frameworks loaded from tarball, 0 foreign)"
}

run_one baseline "$base_tar"
run_one new "$new_tar"

if diff -u "$out/baseline/output.txt" "$out/new/output.txt" >"$out/ab.diff"; then
	log "A/B: outputs identical ($(wc -l <"$out/new/output.txt" | tr -d ' ') lines)"
else
	cat "$out/ab.diff" >&2
	die "A/B: outputs differ (see $out/ab.diff)"
fi
grep -q '^result: PASS' "$out/new/output.txt" || die "new build smoke failed"
grep -q '^result: PASS' "$out/baseline/output.txt" || die "baseline smoke failed"
