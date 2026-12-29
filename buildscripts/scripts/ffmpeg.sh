#!/bin/bash -e
set -o pipefail
# ffmpeg — port of nix/packages/mk-pkg-ffmpeg/default.nix (6.0, 0.6.6-subx1).
# The configure flags live verbatim in wrappers/ffmpeg/meson.build
# (variant=video, flavor=default), driven by Meson's external_project module.
# Env (from build.sh, sanitized): SRC BUILD PREFIX CROSS_FILE JOBS

mkdir -p "$BUILD"
meson setup "$BUILD" "$SRC" \
	--native-file "$NATIVE_FILE" \
	--cross-file "$CROSS_FILE" \
	--prefix="$PREFIX" \
	--wrap-mode=nodownload \
	-Dvariant=video \
	-Dflavor=default |
	tee "$BUILD.configure.log"
# Preserve the actual target config before normalizing diagnostic strings.
mkdir -p "$BUILD/audit"
cp "$BUILD/build/config.h" "$BUILD/build/config_components.h" "$BUILD/audit/"
if grep -F 'did not match anything' "$BUILD.configure.log"; then exit 1; fi
for flag in 'GPL 0' 'NONFREE 0' 'VERSION3 1' 'ICONV 1'; do
    grep -qx "#define CONFIG_$flag" "$BUILD/build/config.h"
done
# Rewrite generated diagnostic/install strings only, after setup and before compilation.
python3 "$BS_DIR/verify/leak_check.py" --normalize-config "$BUILD/build/config.h"
meson compile -vC "$BUILD" "$(basename "$SRC")" -j "$JOBS"

# manual install to preserve symlinks (meson install -C build)
mkdir -p "$PREFIX"
cp -R "$BUILD/dist$PREFIX/" "$PREFIX/"

# copy configure.log (meson summary + FFmpeg's own config.log)
mkdir -p "$PREFIX/share/ffmpeg"
cp "$BUILD.configure.log" "$PREFIX/share/ffmpeg/configure.log"
cfg="$(find "$BUILD" -name config.log -path '*ffmpeg*' | head -1)"
[ -n "$cfg" ] && cp "$cfg" "$PREFIX/share/ffmpeg/ffmpeg-config.log"
exit 0
