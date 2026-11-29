#!/bin/bash -e
# freetype — port of nix/packages/mk-pkg-freetype/default.nix (0.6.6-subx1).
# Env (from build.sh, sanitized): SRC BUILD PREFIX CROSS_FILE JOBS

setup() {
	meson setup "$BUILD" "$SRC" \
		--native-file "$NATIVE_FILE" \
		--cross-file "$CROSS_FILE" \
		--prefix="$PREFIX" \
		--wrap-mode=nodownload \
		"$@"
}

setup \
	-Dbrotli=disabled \
	-Dbzip2=disabled \
	-Dharfbuzz=enabled \
	-Dmmap=disabled \
	-Dpng=enabled \
	-Dtests=disabled \
	-Dzlib=enabled
meson compile -vC "$BUILD" -j "$JOBS"
meson install -C "$BUILD"
