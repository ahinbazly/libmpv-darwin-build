#!/bin/bash -e
meson setup "$BUILD" "$SRC" --native-file "$NATIVE_FILE" \
    --cross-file "$CROSS_FILE" --prefix="$PREFIX" --wrap-mode=nodownload \
    -Ddefault_library=static
meson compile -vC "$BUILD" -j "$JOBS"
meson install -C "$BUILD"
