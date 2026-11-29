#!/bin/bash -e
# uchardet — port of nix/packages/mk-pkg-uchardet/default.nix (0.0.8, 0.6.6-subx1).
# Env (from build.sh, sanitized): SRC BUILD PREFIX CROSS_FILE JOBS

. "$BS_DIR/include/depinfo.sh"

meson setup "$BUILD" "$SRC" \
	--native-file "$NATIVE_FILE" \
	--cross-file "$CROSS_FILE" \
	--prefix="$PREFIX" \
	--wrap-mode=nodownload
meson compile -vC "$BUILD" libuchardet -j "$JOBS"

# create output layout
mkdir -p "$PREFIX/include/uchardet" "$PREFIX/lib/pkgconfig"

# install headers
cp "$SRC/subprojects/uchardet/src/uchardet.h" "$PREFIX/include/uchardet/"

# install libs
cp "$BUILD/subprojects/uchardet/liblibuchardet.dylib" "$PREFIX/lib/libuchardet.dylib"
install_name_tool -id @rpath/libuchardet.dylib "$PREFIX/lib/libuchardet.dylib"

# install pkgconfig file
sed -e "s|\${PREFIX}|$PREFIX|g" -e "s|\${VERSION}|$v_uchardet|g" \
	"$BS_DIR/wrappers/uchardet/uchardet.pc.in" >"$PREFIX/lib/pkgconfig/uchardet.pc"
