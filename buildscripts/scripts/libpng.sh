#!/bin/bash -e
# libpng — port of nix/packages/mk-pkg-libpng/default.nix (0.6.6-subx1).
# Env (from build.sh, sanitized): SRC BUILD PREFIX CROSS_FILE JOBS

setup() {
	meson setup "$BUILD" "$SRC" \
		--native-file "$NATIVE_FILE" \
		--cross-file "$CROSS_FILE" \
		--prefix="$PREFIX" \
		--wrap-mode=nodownload \
		"$@"
}

setup
meson compile -vC "$BUILD" -j "$JOBS"
meson install -C "$BUILD"
