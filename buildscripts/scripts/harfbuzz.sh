#!/bin/bash -e
# harfbuzz — port of nix/packages/mk-pkg-harfbuzz/default.nix (0.6.6-subx1).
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
	-Dglib=disabled \
	-Dgobject=disabled \
	-Dcairo=disabled \
	-Dchafa=disabled \
	-Dicu=disabled \
	-Dgraphite=disabled \
	-Dgraphite2=disabled \
	-Dfreetype=disabled \
	-Dgdi=disabled \
	-Ddirectwrite=disabled \
	-Dcoretext=enabled \
	-Draster=disabled -Dvector=disabled -Dgpu=disabled -Dgpu_demo=disabled \
	-Dsubset=disabled -Dutilities=disabled -Dpng=disabled -Dzlib=disabled \
	-Dtests=disabled \
	-Dintrospection=disabled \
	-Ddocs=disabled\
	-Dbenchmark=disabled \
	-Dicu_builtin=false \
	-Dexperimental_api=false \
	-Dragel_subproject=false \
	-Dfuzzer_ldflags=
meson compile -vC "$BUILD" -j "$JOBS"
meson install -C "$BUILD"
