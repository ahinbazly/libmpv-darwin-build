#!/bin/bash -e
meson setup "$BUILD" "$SRC/build/meson" --native-file "$NATIVE_FILE" \
    --cross-file "$CROSS_FILE" --prefix="$PREFIX" --wrap-mode=nodownload \
    -Ddefault_library=static -Dlegacy_level=0 -Ddebug_level=0 \
    -Dbin_programs=false -Dbin_tests=false -Dbin_contrib=false \
    -Dmulti_thread=disabled -Dzlib=disabled -Dlzma=disabled -Dlz4=disabled
meson compile -vC "$BUILD" -j "$JOBS"
meson install -C "$BUILD"
