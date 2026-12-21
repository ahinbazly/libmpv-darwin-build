#!/bin/bash -e
set -o pipefail

# Keep version.py from describing the enclosing Darwin repository.
export GIT_CEILING_DIRECTORIES="$SRC"

meson setup "$BUILD" "$SRC" \
	--native-file "$NATIVE_FILE" --cross-file "$CROSS_FILE" \
	--prefix="$PREFIX" --wrap-mode=nodownload \
	-Ddefault_library=static -Dopengl=enabled \
	-Dvulkan=disabled -Dd3d11=disabled -Dshaderc=disabled -Dglslang=disabled \
	-Dlcms=disabled -Ddovi=disabled -Dlibdovi=disabled -Dunwind=disabled \
	-Dxxhash=disabled -Ddemos=false -Dtests=false -Dbench=false -Dfuzz=false
meson compile -vC "$BUILD" -j "$JOBS"
meson install -C "$BUILD"

# convert.cc uses the C++ runtime. mpv consumes this static-only .pc
# through ordinary pkg-config, so Libs.private would be skipped.
pc="$PREFIX/lib/pkgconfig/libplacebo.pc"
sed -i '' '/^Libs:/s/$/ -lc++/' "$pc"

# Check the installed dependency before mpv can consume it.
arch="${SLICE##*-}"
[ "$arch" != amd64 ] || arch=x86_64
archive="$PREFIX/lib/libplacebo.a"
[ "$(lipo -archs "$archive")" = "$arch" ]
nm -gU "$archive" | grep ' T _pl_opengl_create$'
for header in config.h opengl.h; do
	test -s "$PREFIX/include/libplacebo/$header"
done
test -z "$(find "$PREFIX" \( -name '*.dylib' -o -name '*.framework' -o -name '*.xcframework' \) -print)"
export PKG_CONFIG_LIBDIR="$PREFIX/lib/pkgconfig"
pkg-config --exact-version=7.365.0 libplacebo
[ "$(pkg-config --variable=pl_has_opengl libplacebo)" = 1 ]
[ "$(pkg-config --variable=pl_has_vulkan libplacebo)" = 0 ]
flags="$(pkg-config --static --libs --cflags libplacebo)"
echo "$flags"
[[ " $flags " == *" -lc++ "* ]]
for flag in $flags; do
	case "$flag" in
		-I"$PREFIX/include"|-L"$PREFIX/lib"|-DPL_HAVE_PTHREAD|-DPL_STATIC|-lplacebo|-lm|-lc++|-lpthread|-ldl) ;;
		*) echo "Unexpected libplacebo dependency: $flag" >&2; exit 1 ;;
	esac
done
