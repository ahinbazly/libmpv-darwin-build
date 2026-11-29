#!/bin/bash -e
# libxml2 — port of nix/packages/mk-pkg-libxml2/default.nix (0.6.6-subx1).
# Env (from build.sh, sanitized): SRC BUILD PREFIX CROSS_FILE JOBS

setup() {
	meson setup "$BUILD" "$SRC" \
		--native-file "$NATIVE_FILE" \
		--cross-file "$CROSS_FILE" \
		--prefix="$PREFIX" \
		--wrap-mode=nodownload \
		"$@"
}

# Autotools via the Meson external_project wrapper (wrappers/<pkg>/meson.build).
setup
meson compile -vC "$BUILD" "$(basename "$SRC")" -j "$JOBS"
# manual install to preserve symlinks (as Nix did)
mkdir -p "$PREFIX"
cp -R "$BUILD/dist$PREFIX/" "$PREFIX/"
