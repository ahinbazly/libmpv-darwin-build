#!/bin/bash -e
# dav1d — port of nix/packages/mk-pkg-dav1d/default.nix (0.6.6-subx1).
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
	-Dbitdepths="['8', '16']" \
	-Denable_asm=false \
	-Denable_tools=false \
	-Denable_examples=false \
	-Denable_tests=false \
	-Denable_docs=false \
	-Dlogging=true \
	-Dtestdata_tests=false \
	-Dfuzzing_engine=none \
	-Dfuzzer_ldflags= \
	-Dstack_alignment=0 \
	-Dxxhash_muxer=auto \
	-Dtrim_dsp=if-release
meson compile -vC "$BUILD" -j "$JOBS"
meson install -C "$BUILD"
