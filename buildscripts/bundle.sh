#!/bin/bash -e
# Package built slices into xcframeworks + release tarball (port of nix mk-out-*).
#
#   ./bundle.sh --target ios|macos [--version <v>]
#
# Output: out/libmpv-xcframeworks_<v>_<target>-universal-video-default.tar.gz

set -o pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
. ./include/depinfo.sh
. ./include/slices.sh
. ./include/path.sh

target=
version=develop
while [ $# -gt 0 ]; do
	case "$1" in
	--target) target="$2"; shift ;;
	--version) version="$2"; shift ;;
	*) die "unknown argument: $1" ;;
	esac
	shift
done

case "$target" in
ios) groups=(ios iossimulator) ;;
macos) groups=(macos) ;;
*) die "--target must be ios or macos" ;;
esac

work="$OUT_ROOT/work/$target"
name="libmpv-xcframeworks_${version}_${target}-universal-video-default"
rm -rf "$work"
mkdir -p "$work"

for group in "${groups[@]}"; do
	v="universal_${group}[@]"
	group_slices=("${!v}")

	for slice in "${group_slices[@]}"; do
		packaging/libs.sh "$slice" "$work/libs/$slice"
	done

	# mk-out-libs universal branch (lipo -create even for one input: 1-arch fat).
	mkdir -p "$work/libs/$group-universal"
	for lib in "$work/libs/${group_slices[0]}"/*.dylib; do
		lib_name="$(basename "$lib")"
		inputs=()
		for slice in "${group_slices[@]}"; do
			[ -f "$work/libs/$slice/$lib_name" ] || die "$lib_name not found in $slice"
			inputs+=("$work/libs/$slice/$lib_name")
		done
		lipo -create "${inputs[@]}" -output "$work/libs/$group-universal/$lib_name"
	done

	mkdir -p "$work/frameworks/$group"
	if [ "$group" == macos ]; then
		script=packaging/frameworks-macos.sh plist=packaging/Info.plist.macos
	else
		script=packaging/frameworks-ios.sh plist=packaging/Info.plist.ios
	fi
	DEPS="$work/libs/$group-universal" OUTPUT_DIR="$work/frameworks/$group" \
		INFO_PLIST_PATH="$BS_DIR/$plist" bash "$script" >"$work/frameworks-$group.log"
	log "[$target] $group: $(ls -d "$work/frameworks/$group"/*.framework | wc -l | tr -d ' ') frameworks"
done

# mk-out-xcframeworks
mkdir -p "$work/xcframeworks"
for fw in "$work/frameworks/${groups[0]}"/*.framework; do
	fw_name="$(basename "$fw")"
	args=()
	for group in "${groups[@]}"; do
		[ -d "$work/frameworks/$group/$fw_name" ] || die "$fw_name not found in $group"
		args+=(-framework "$work/frameworks/$group/$fw_name")
	done
	"$VENV_DIR/bin/python3" packaging/xcframework.py "${args[@]}" \
		-output "$work/xcframeworks/$(basename "$fw_name" .framework).xcframework" ||
		die "xcframework.py failed for $fw_name"
done
log "[$target] $(ls -d "$work/xcframeworks"/*.xcframework | wc -l | tr -d ' ') xcframeworks"

"$VENV_DIR/bin/python3" verify/leak_check.py --mode final "$work/xcframeworks" ||
	die "[$target] final leak check failed"

# Signature state must match the linker: arm64 simulator/macOS slices ad-hoc
# signed and valid; x86_64 and iOS device slices unsigned.
find "$work/xcframeworks" -type f -path '*.framework/*' ! -name Info.plist | while read -r bin; do
	for arch in $(lipo -archs "$bin"); do
		if [ "$arch" == arm64 ] && [[ "$bin" != */ios-arm64/* ]]; then
			# Thin copy: inside a .framework codesign also demands sealed resources.
			lipo -thin arm64 "$bin" -output "$work/sigcheck"
			codesign -v "$work/sigcheck" || die "invalid arm64 signature: $bin"
			rm -f "$work/sigcheck"
		else
			sig="$(codesign -dv --arch "$arch" "$bin" 2>&1 || true)"
			[[ "$sig" == *"not signed at all"* ]] || die "expected unsigned $arch slice: $bin"
		fi
	done
done

# mk-out-archive: cp --no-preserve=mode (dirs 0755, files 0644), symlinks kept.
stage="$work/archive/$name"
mkdir -p "$stage"
cp -R "$work/xcframeworks/" "$stage/"
find "$stage" -type d -exec chmod 755 {} +
find "$stage" -type f -exec chmod 644 {} +
xattr -rc "$stage"
mkdir -p "$OUT_ROOT"
rm -f "$OUT_ROOT/$name.tar.gz"
(cd "$work/archive" && COPYFILE_DISABLE=1 tar --no-mac-metadata --no-xattrs -czf "$OUT_ROOT/$name.tar.gz" "$name")
log "[$target] $OUT_ROOT/$name.tar.gz ($(stat -f %z "$OUT_ROOT/$name.tar.gz") bytes, sha256 $(shasum -a 256 "$OUT_ROOT/$name.tar.gz" | cut -d' ' -f1))"
