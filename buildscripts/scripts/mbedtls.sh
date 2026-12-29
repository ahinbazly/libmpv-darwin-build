#!/bin/bash -e
# mbedtls — port of nix/packages/mk-pkg-mbedtls/default.nix (0.6.6-subx1).
# Env (from build.sh, sanitized): SRC BUILD PREFIX CROSS_FILE JOBS

. "$BS_DIR/include/depinfo.sh"

meson setup "$BUILD" "$SRC" \
	--native-file "$NATIVE_FILE" \
	--cross-file "$CROSS_FILE" \
	--prefix="$PREFIX" \
	--wrap-mode=nodownload
meson compile -vC "$BUILD" -j "$JOBS"

# create output layout
mkdir -p "$PREFIX"/include/{mbedtls,psa} "$PREFIX/lib/pkgconfig"

# install headers
cp "$SRC"/subprojects/mbedtls/include/mbedtls/*.h "$PREFIX/include/mbedtls/"
cp "$SRC"/subprojects/mbedtls/include/psa/*.h "$PREFIX/include/psa/"

# install libs
find "$BUILD" -type f -name '*.dylib' -exec cp {} "$PREFIX/lib/" \;

# install pkgconfig file
sed -e "s|\${PREFIX}|$PREFIX|g" -e "s|\${VERSION}|${v_mbedtls#v}|g" \
	"$BS_DIR/wrappers/mbedtls/mbedtls.pc.in" >"$PREFIX/lib/pkgconfig/mbedtls.pc"
