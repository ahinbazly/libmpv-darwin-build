#!/bin/bash -e
# SubX libmpv Darwin build (Bash + Meson + Ninja + CMake + Xcode). No Nix.
#
#   ./build.sh [--target ios|macos|all] [--slice <slice>]... [--from <pkg>] [--only <pkg>]
#              [--clean] [--version <v>] [--jobs <n>] [--skip-bundle]
#
# Slices: ios-arm64 iossimulator-arm64 macos-arm64 macos-amd64

set -o pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
. ./include/depinfo.sh
. ./include/slices.sh
. ./include/path.sh

target=ios
sel_slices=()
from_pkg=
only_pkg=
clean=0
version=develop
skip_bundle=0

usage() { sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

while [ $# -gt 0 ]; do
	case "$1" in
	--target) target="$2"; shift ;;
	--slice) skip_bundle=1; sel_slices+=("$2"); shift ;;
	--from) from_pkg="$2"; shift ;;
	--only) only_pkg="$2"; shift ;;
	--clean) clean=1 ;;
	--version) version="$2"; shift ;;
	--jobs) JOBS="$2"; shift ;;
	--skip-bundle) skip_bundle=1 ;;
	-h | --help) usage ;;
	*) echo "unknown argument: $1" >&2; usage 1 ;;
	esac
	shift
done

case "$target" in
ios) targets=(ios) ;;
macos) targets=(macos) ;;
all) targets=(ios macos) ;;
*) die "--target must be ios, macos or all" ;;
esac

if [ ${#sel_slices[@]} -eq 0 ]; then
	for t in "${targets[@]}"; do
		v="slices_${t}[@]"
		sel_slices+=("${!v}")
	done
fi

for p in "$from_pkg" "$only_pkg"; do
	[ -z "$p" ] || [[ " ${packages[*]} " == *" $p "* ]] || die "unknown package: $p"
done


./include/host-tools.sh
setup_host_bin
./download.sh

# Nix's native-file was always the macos-<host arch> cross-file (nix/utils/native-file).
case "$(uname -m)" in arm64) host_slice=macos-arm64 ;; x86_64) host_slice=macos-amd64 ;; *) die "unsupported host" ;; esac
render_cross_file "$host_slice" "$BUILD_ROOT/native-file.ini"

# Hash of every input that defines <pkg> for <slice>.
pkg_hash() {
	local slice="$1" pkg="$2" d
	{
		echo "$pkg $(eval echo "\$v_$pkg \$url_$pkg \$sha256_$pkg")"
		cat "$SRC_DIR/$pkg/.subx-prepared"
		shasum -a 256 "scripts/$pkg.sh" include/path.sh verify/leak_check.py
		shopt -s nullglob
		for f in "wrappers/$pkg"/* "patches/$pkg"/*; do shasum -a 256 "$f"; done
		cat "$BUILD_ROOT/$slice/cross-file.ini" "$BUILD_ROOT/native-file.ini"
		for d in $(dep_closure "$pkg"); do
			cat "$STAMP_ROOT/$slice/$d" 2>/dev/null || echo "missing:$d"
		done
	} | shasum -a 256 | awk '{print $1}'
}

write_sdk_zlib_pc() {
	local slice="$1" dir="$2" sdk ver
	case "$(slice_os "$slice")" in
	ios) sdk=iphoneos ;;
	iossimulator) sdk=iphonesimulator ;;
	macos) sdk=macosx ;;
	esac
	ver="$(sed -n 's/^#define ZLIB_VERSION "\(.*\)"/\1/p' "$(xcrun --sdk "$sdk" --show-sdk-path)/usr/include/zlib.h")"
	[ -n "$ver" ] || die "cannot read ZLIB_VERSION from $sdk SDK"
	mkdir -p "$dir"
	printf 'Name: zlib\nDescription: zlib from the Apple SDK\nVersion: %s\nLibs: -lz\nCflags:\n' "$ver" >"$dir/zlib.pc"
}

build_pkg() {
	local slice="$1" pkg="$2"
	local stamp="$STAMP_ROOT/$slice/$pkg" h pc_libdir d log
	h="$(pkg_hash "$slice" "$pkg")"
	if [ -f "$stamp" ] && [ "$(cat "$stamp")" == "$h" ] && [ -d "$PREFIX_ROOT/$slice/$pkg" ]; then
		log "[$slice] $pkg: up to date"
		return 0
	fi
	log "[$slice] $pkg: building"
	rm -f "$stamp"
	rm -rf "$BUILD_ROOT/$slice/$pkg" "$BUILD_ROOT/$slice/$pkg.configure.log" "$PREFIX_ROOT/$slice/$pkg"

	pc_libdir=
	for d in $(dep_closure "$pkg"); do
		pc_libdir="${pc_libdir:+$pc_libdir:}$PREFIX_ROOT/$slice/$d/lib/pkgconfig"
	done
	if [[ " $(dep_closure "$pkg" | tr '\n' ' ') " == *" libpng "* ]]; then
		# libpng.pc has Requires.private: zlib; resolve it to the SDK's libz.
		write_sdk_zlib_pc "$slice" "$BUILD_ROOT/$slice/sdk-pkgconfig"
		pc_libdir="$pc_libdir:$BUILD_ROOT/$slice/sdk-pkgconfig"
	fi
	if [ -z "$pc_libdir" ]; then
		# Never "" (pkgconf would fall back to its compiled-in /opt/homebrew path).
		pc_libdir="$EMPTY_PC_DIR"
		[ -z "$(ls -A "$EMPTY_PC_DIR")" ] || die "$EMPTY_PC_DIR is not empty"
		[ -z "$(run_sanitized "$pc_libdir" pkg-config --list-all)" ] ||
			die "pkg-config sees packages with an empty PKG_CONFIG_LIBDIR"
	fi

	log="$BUILD_ROOT/$slice/$pkg.log"
	mkdir -p "$BUILD_ROOT/$slice"
	if ! SLICE="$slice" PKG="$pkg" SRC="$SRC_DIR/$pkg" BUILD="$BUILD_ROOT/$slice/$pkg" \
		PREFIX="$PREFIX_ROOT/$slice/$pkg" CROSS_FILE="$BUILD_ROOT/$slice/cross-file.ini" \
		NATIVE_FILE="$BUILD_ROOT/native-file.ini" \
		run_sanitized "$pc_libdir" bash -eo pipefail "$BS_DIR/scripts/$pkg.sh" >"$log" 2>&1; then
		tail -n 60 "$log" >&2
		die "[$slice] $pkg failed (full log: $log)"
	fi

	"$VENV_DIR/bin/python3" verify/leak_check.py --mode stage --allow-root "$PREFIX_ROOT/$slice" \
		"$PREFIX_ROOT/$slice/$pkg" || die "[$slice] $pkg: host path leak"

	mkdir -p "$STAMP_ROOT/$slice"
	echo "$h" >"$stamp"
}

for slice in "${sel_slices[@]}"; do
	[ -f "cross-files/$slice.ini" ] || die "unknown slice: $slice"
	if [ $clean -eq 1 ]; then
		log "[$slice] clean"
		rm -rf "$BUILD_ROOT/$slice" "$PREFIX_ROOT/$slice" "$STAMP_ROOT/$slice"
	fi
	render_cross_file "$slice" "$BUILD_ROOT/$slice/cross-file.ini"

	if [ -n "$from_pkg" ]; then
		hit=0
		for p in "${packages[@]}"; do
			[ "$p" == "$from_pkg" ] && hit=1
			[ $hit -eq 1 ] && rm -f "$STAMP_ROOT/$slice/$p"
		done
	fi

	if [ -n "$only_pkg" ]; then
		rm -f "$STAMP_ROOT/$slice/$only_pkg"
		build_pkg "$slice" "$only_pkg"
	else
		for p in "${packages[@]}"; do
			build_pkg "$slice" "$p"
		done
	fi
done

if [ $skip_bundle -eq 0 ] && [ -z "$only_pkg" ]; then
	for t in "${targets[@]}"; do
		./bundle.sh --target "$t" --version "$version"
	done
fi
if [[ $target == all && $version == 0.42.subx.3.0 && $skip_bundle == 0 && -z $only_pkg ]]; then
    for t in ios macos; do
        "$VENV_DIR/bin/python3" verify/parity_audit.py --upgrade \
            --baseline "deps/baseline/libmpv-xcframeworks_0.7.0-subx2_${t}-universal-video-default.tar.gz" \
            --new "$OUT_ROOT/libmpv-xcframeworks_${version}_${t}-universal-video-default.tar.gz" \
            --json "$OUT_ROOT/work/parity-$t.json"
    done
    "$VENV_DIR/bin/python3" packaging/release.py
    verify/smoke/run_smoke.sh --upgrade deps/baseline/*0.7.0-subx2_macos*.tar.gz "$OUT_ROOT/libmpv-xcframeworks_${version}_macos-universal-video-default.tar.gz"
    "$VENV_DIR/bin/python3" verify/subx2_components.py \
        --smoke-baseline out/smoke/baseline/output.txt --smoke-output out/smoke/new/output.txt
fi
log "done"
