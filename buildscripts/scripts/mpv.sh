#!/bin/bash -e
set -o pipefail

OPTIONS=(
	-Dauto_features=disabled -Ddefault_library=shared -Db_lundef=true
	-Dgpl=false -Dcplayer=false -Dlibmpv=true -Dbuild-date=true
	-Dtests=false -Dfuzzers=false -Dlua=disabled -Dlibcurl=disabled
	-Diconv=enabled -Duchardet=enabled -Dzlib=enabled
	-Dgl=enabled -Dplain-gl=enabled -Dvulkan=disabled -Dlcms2=disabled
	-Davfoundation=disabled -Dvideotoolbox-pl=disabled -Dswift-build=disabled
)

# The iOS and macOS VideoToolbox GL sources both implement vt_gl_init.
case "${SLICE%-*}" in
	ios|iossimulator)
		OPTIONS+=(-Daudiounit=enabled -Dios-gl=enabled -Dcoreaudio=disabled
			-Dcocoa=disabled -Dgl-cocoa=disabled -Dvideotoolbox-gl=disabled)
		;;
	macos)
		OPTIONS+=(-Daudiounit=disabled -Dios-gl=disabled -Dcoreaudio=enabled
			-Dcocoa=enabled -Dgl-cocoa=enabled -Dvideotoolbox-gl=enabled)
		;;
	*) echo "Unsupported slice: $SLICE" >&2; exit 1 ;;
esac

meson setup "$BUILD" "$SRC" \
	--native-file "$NATIVE_FILE" \
	--cross-file "$CROSS_FILE" \
	--prefix="$PREFIX" \
	--wrap-mode=nodownload \
	"${OPTIONS[@]}" |
	tee "$BUILD.configure.log"
# Rewrite generated diagnostic/install strings only, after setup and before compilation.
python3 "$BS_DIR/verify/leak_check.py" --normalize-config "$BUILD/config.h"
meson compile -vC "$BUILD" -j "$JOBS"
meson install -C "$BUILD"

mkdir -p "$PREFIX/share/mpv"
cp "$BUILD.configure.log" "$PREFIX/share/mpv/configure.log"
