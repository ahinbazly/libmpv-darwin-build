#!/bin/bash -e
set -o pipefail
# mpv — port of nix/packages/mk-pkg-mpv/default.nix (0.36.0, variant=video, 0.6.6-subx1).
# Env (from build.sh, sanitized): SRC BUILD PREFIX CROSS_FILE JOBS SLICE

os="${SLICE%-*}"

DISABLE_ALL_OPTIONS=(
	# booleans
	-Dgpl=false -Dcplayer=false -Dlibmpv=false -Dbuild-date=false -Dtests=false -Dta-leak-report=false
	# misc features
	-Dcdda=disabled -Dcplugins=disabled -Ddvbin=disabled -Ddvdnav=disabled -Diconv=disabled
	-Djavascript=disabled -Dlcms2=disabled -Dlibarchive=disabled -Dlibavdevice=disabled
	-Dlibbluray=disabled -Dlua=disabled -Dpthread-debug=disabled -Drubberband=disabled
	-Dsdl2=disabled -Dsdl2-gamepad=disabled -Dstdatomic=disabled -Duchardet=disabled
	-Duwp=disabled -Dvapoursynth=disabled -Dvector=disabled -Dwin32-internal-pthreads=disabled
	-Dzimg=disabled -Dzlib=disabled
	# audio output features
	-Dalsa=disabled -Daudiounit=disabled -Dcoreaudio=disabled -Djack=disabled -Dopenal=disabled
	-Dopensles=disabled -Doss-audio=disabled -Dpipewire=disabled -Dpulse=disabled
	-Dsdl2-audio=disabled -Dsndio=disabled -Dwasapi=disabled
	# video output features
	-Dcaca=disabled -Dcocoa=disabled -Dd3d11=disabled -Ddirect3d=disabled -Ddrm=disabled
	-Degl=disabled -Degl-android=disabled -Degl-angle=disabled -Degl-angle-lib=disabled
	-Degl-angle-win32=disabled -Degl-drm=disabled -Degl-wayland=disabled -Degl-x11=disabled
	-Dgbm=disabled -Dgl=disabled -Dgl-cocoa=disabled -Dgl-dxinterop=disabled -Dgl-win32=disabled
	-Dgl-x11=disabled -Djpeg=disabled -Dlibplacebo=disabled -Drpi=disabled -Dsdl2-video=disabled
	-Dshaderc=disabled -Dsixel=disabled -Dspirv-cross=disabled -Dplain-gl=disabled
	-Dvdpau=disabled -Dvdpau-gl-x11=disabled -Dvaapi=disabled -Dvaapi-drm=disabled
	-Dvaapi-wayland=disabled -Dvaapi-x11=disabled -Dvaapi-x-egl=disabled -Dvulkan=disabled
	-Dwayland=disabled -Dx11=disabled -Dxv=disabled
	# hwaccel features
	-Dandroid-media-ndk=disabled -Dcuda-hwaccel=disabled -Dcuda-interop=disabled
	-Dd3d-hwaccel=disabled -Dd3d9-hwaccel=disabled -Dgl-dxinterop-d3d9=disabled
	-Dios-gl=disabled -Drpi-mmal=disabled -Dvideotoolbox-gl=disabled
	# macOS features
	-Dmacos-10-11-features=disabled -Dmacos-10-12-2-features=disabled
	-Dmacos-10-14-features=disabled -Dmacos-cocoa-cb=disabled -Dmacos-media-player=disabled
	-Dmacos-touchbar=disabled -Dswift-build=disabled -Dswift-flags=
	# manpages
	-Dhtml-build=disabled -Dmanpage-build=disabled -Dpdf-build=disabled
)

COMMON_OPTIONS=(-Dlibmpv=true -Dbuild-date=true -Diconv=enabled)
COMMON_VIDEO_OPTIONS=(-Duchardet=enabled -Dzlib=enabled -Dgl=enabled -Dplain-gl=enabled)
MACOS_OPTIONS=(-Dcoreaudio=enabled -Dcocoa=enabled)
MACOS_VIDEO_OPTIONS=(-Dgl-cocoa=enabled -Dvideotoolbox-gl=enabled)
IOS_OPTIONS=(-Daudiounit=enabled)
IOS_VIDEO_OPTIONS=(-Dios-gl=enabled)

OPTIONS=("${DISABLE_ALL_OPTIONS[@]}" "${COMMON_OPTIONS[@]}" "${COMMON_VIDEO_OPTIONS[@]}")
# Phase 1 parity: the Nix recipe compares os == ios / os == macos, so
# iossimulator slices get neither audiounit nor ios-gl. Fix in Phase 2.
if [ "$os" == "macos" ]; then
	OPTIONS+=("${MACOS_OPTIONS[@]}" "${MACOS_VIDEO_OPTIONS[@]}")
elif [ "$os" == "ios" ]; then
	OPTIONS+=("${IOS_OPTIONS[@]}" "${IOS_VIDEO_OPTIONS[@]}")
fi

meson setup "$BUILD" "$SRC" \
	--native-file "$NATIVE_FILE" \
	--cross-file "$CROSS_FILE" \
	--prefix="$PREFIX" \
	--wrap-mode=nodownload \
	"${OPTIONS[@]}" |
	tee "$BUILD.configure.log"
meson compile -vC "$BUILD" -j "$JOBS"
meson install -C "$BUILD"

mkdir -p "$PREFIX/share/mpv"
cp "$BUILD.configure.log" "$PREFIX/share/mpv/configure.log"
