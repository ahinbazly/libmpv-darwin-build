#!/bin/bash -e
# Download, verify (sha256 of the archive) and prepare sources into deps/src/<pkg>.
# Patches and pinned submodules are applied before locking the source trees.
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
	local pkg="$1" version="v_$1"
	{
		echo "${!version}"
		if [ "$pkg" == libplacebo ]; then
			echo "$v_glad $url_glad $sha256_glad"
			echo "$v_fast_float $url_fast_float $sha256_fast_float"
		fi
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
		patch -d "$dir" -F 0 -p1 --forward --batch <"$BS_DIR/patches/$pkg/$p"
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
	# Unlock stale trees only after the preparation stamp check.
	if [ -d "$dest" ]; then
		chmod -R u+w "$dest"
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
	libplacebo)
		local glad fast_float
		glad="$(fetch "glad-$v_glad.archive" "$url_glad" "$sha256_glad")"
		fast_float="$(fetch "fast_float-$v_fast_float.archive" "$url_fast_float" "$sha256_fast_float")"
		extract_to "$archive" "$dest"
		extract_to "$glad" "$dest/3rdparty/glad"
		extract_to "$fast_float" "$dest/3rdparty/fast_float"
		[ -f "$dest/3rdparty/glad/glad/__main__.py" ] &&
			[ -f "$dest/3rdparty/fast_float/include/fast_float/fast_float.h" ] ||
			die "incomplete libplacebo submodules"
		apply_patches libplacebo "$dest" opengl-only.patch
		;;
	ffmpeg)
		extract_to "$archive" "$dest"
		# ffbuild/version.sh gives VERSION priority over git describe.
		echo "$v_ffmpeg" >"$dest/VERSION"
		apply_patches ffmpeg "$dest" \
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
		# common/meson.build prefixes the archive fallback with "v".
		local revision="${url_mpv##*/}"
		echo "${v_mpv#v}-g${revision:0:9}" >"$dest/MPV_VERSION"
		apply_patches mpv "$dest" \
			mpv-darwin-objc.patch \
			mpv-cocoa-without-swift.patch \
			mpv_fence_leak-fix.patch \
			mpv-coreaudio-af067b5.patch \
			mpv-coreaudio-c5d391a.patch \
			mpv-coreaudio-3dae21b.patch
		;;
	*)
		extract_to "$archive" "$dest"
		;;
	esac
	# Sources are shared by all slices and built out of tree; keep them read-only.
	echo "$h" >"$stamp"
	chmod -R a-w "$dest"
}

mkdir -p "$WORK_TMP"
targets=("$@")
[ ${#targets[@]} -eq 0 ] && targets=("${packages[@]}")
for pkg in "${targets[@]}"; do
	prepare "$pkg"
done
