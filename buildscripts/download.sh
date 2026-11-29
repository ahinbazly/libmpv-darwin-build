#!/bin/bash -e
# Download, verify (sha256 of the archive) and prepare sources into deps/src/<pkg>.
# Source preparation mirrors the Nix `patchedSource` derivations of 0.6.6-subx1.
#   ./download.sh [pkg...]

cd "$(dirname "${BASH_SOURCE[0]}")"
. ./include/depinfo.sh
. ./include/path.sh

fetch() {
	local name="$1" url="$2" sha="$3"
	local file="$CACHE_DIR/$name"
	mkdir -p "$CACHE_DIR"
	if [ ! -f "$file" ] || ! echo "$sha  $file" | shasum -a 256 -c --status; then
		log "Downloading $name"
		rm -f "$file.tmp"
		curl -fL --retry 3 -o "$file.tmp" "$url"
		echo "$sha  $file.tmp" | shasum -a 256 -c --status ||
			die "sha256 mismatch for $url (expected $sha, got $(shasum -a 256 "$file.tmp" | awk '{print $1}'))"
		mv "$file.tmp" "$file"
	fi
	echo "$file"
}

# Hash of everything that defines a prepared source tree.
prep_hash() {
	local pkg="$1"
	{
		echo "$(eval echo "\$url_$pkg") $(eval echo "\$sha256_$pkg")"
		[ "$pkg" == libpng ] && echo "$url_libpng_wrap $sha256_libpng_wrap fp.h->math.h"
		cat "$BS_DIR/download.sh"
		shopt -s nullglob
		for f in "$BS_DIR/patches/$pkg"/* "$BS_DIR/wrappers/$pkg"/*; do shasum -a 256 "$f"; done
	} | shasum -a 256 | awk '{print $1}'
}

extract_to() {
	local archive="$1" dest="$2"
	rm -rf "$dest"
	mkdir -p "$dest"
	tar -xf "$archive" --strip-components=1 -C "$dest"
}

apply_patches() {
	local pkg="$1" dir="$2" p
	shift 2
	for p in "$@"; do
		log "  patch $pkg: $p"
		patch -d "$dir" -p1 --forward --batch <"$BS_DIR/patches/$pkg/$p"
	done
}

prepare() {
	local pkg="$1"
	local url sha archive dest stamp h
	url="$(eval echo "\$url_$pkg")"
	sha="$(eval echo "\$sha256_$pkg")"
	dest="$SRC_DIR/$pkg"
	stamp="$dest/.subx-prepared"
	h="$(prep_hash "$pkg")"
	if [ -f "$stamp" ] && [ "$(cat "$stamp")" == "$h" ]; then
		return 0
	fi
	archive="$(fetch "$pkg-$(eval echo "\$v_$pkg").archive" "$url" "$sha")"
	log "Preparing $pkg"
	case "$pkg" in
	mbedtls | uchardet)
		# Meson wrapper at the root, upstream CMake project as subproject.
		rm -rf "$dest"
		mkdir -p "$dest/subprojects"
		extract_to "$archive" "$dest/subprojects/$pkg"
		cp "$BS_DIR/wrappers/$pkg/meson.build" "$dest/meson.build"
		;;
	libpng)
		extract_to "$archive" "$dest"
		local wrap tmpd
		wrap="$(fetch "libpng-wrap-$v_libpng_wrap.zip" "$url_libpng_wrap" "$sha256_libpng_wrap")"
		tmpd="$(mktemp -d "$WORK_TMP/libpng-wrap.XXXXXX")"
		unzip -q "$wrap" -d "$tmpd"
		rsync -a "$tmpd"/libpng-*/ "$dest"/
		rm -rf "$tmpd"
		# Newer iPhoneOS.sdk (Xcode 26+) drops <fp.h> when TARGET_OS_MAC is set.
		sed -i '' 's|#      include <fp.h>|#      include <math.h>|g' "$dest/pngpriv.h"
		grep -q '#      include <fp.h>' "$dest/pngpriv.h" && die "libpng fp.h rewrite failed"
		;;
	ffmpeg)
		extract_to "$archive" "$dest"
		apply_patches ffmpeg "$dest" \
			ffmpeg-fix-vp9-hwaccel.patch \
			ffmpeg-fix-hls-mp4-seek.patch \
			ffmpeg-fix-ios-hdr-texture.patch \
			ffmpeg-fix-dash-base-url-escape.patch \
			ffmpeg-hls-kazumi-combined.patch
		cp "$BS_DIR/wrappers/ffmpeg/meson.build" "$BS_DIR/wrappers/ffmpeg/meson.options" "$dest/"
		;;
	libass | libxml2)
		extract_to "$archive" "$dest"
		apply_patches "$pkg" "$dest" ltmain-target-passthrough.patch
		cp "$BS_DIR/wrappers/$pkg/meson.build" "$dest/meson.build"
		;;
	mpv)
		extract_to "$archive" "$dest"
		apply_patches mpv "$dest" mpv-fix-missing-objc.patch
		;;
	*)
		extract_to "$archive" "$dest"
		;;
	esac
	# Sources are shared by all slices and built out of tree; keep them read-only.
	chmod -R a-w "$dest"
	chmod u+w "$dest"
	echo "$h" >"$stamp"
	chmod a-w "$stamp"
}

mkdir -p "$WORK_TMP"
targets=("$@")
[ ${#targets[@]} -eq 0 ] && targets=("${packages[@]}")
for pkg in "${targets[@]}"; do
	if [ -d "$SRC_DIR/$pkg" ] && [ ! -w "$SRC_DIR/$pkg/.subx-prepared" ] && [ -f "$SRC_DIR/$pkg/.subx-prepared" ]; then
		[ "$(cat "$SRC_DIR/$pkg/.subx-prepared")" == "$(prep_hash "$pkg")" ] && continue
		chmod -R u+w "$SRC_DIR/$pkg"
	fi
	prepare "$pkg"
done
