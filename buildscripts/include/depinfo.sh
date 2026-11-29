#!/bin/bash
# Dependency pins for the video-default graph.
# Phase 1: identical to packages.lock.nix at tag 0.6.6-subx1 (a62a349).
# sha256 is the hash of the downloaded archive (not of the extracted tree).

v_dav1d=1.2.1
url_dav1d=https://code.videolan.org/videolan/dav1d/-/archive/1.2.1/dav1d-1.2.1.tar.bz2
sha256_dav1d=a4003623cdc0109dec3aac8435520aa3fb12c4d69454fa227f2658cdb6dab5fa

v_mbedtls=3.4.1
url_mbedtls=https://github.com/Mbed-TLS/mbedtls/archive/refs/tags/v3.4.1.tar.gz
sha256_mbedtls=a420fcf7103e54e775c383e3751729b8fb2dcd087f6165befd13f28315f754f5

v_libxml2=2.11.5
url_libxml2=https://download.gnome.org/sources/libxml2/2.11/libxml2-2.11.5.tar.xz
sha256_libxml2=3727b078c360ec69fa869de14bd6f75d7ee8d36987b071e6928d4720a28df3a6

v_fribidi=1.0.13
url_fribidi=https://github.com/fribidi/fribidi/releases/download/v1.0.13/fribidi-1.0.13.tar.xz
sha256_fribidi=7fa16c80c81bd622f7b198d31356da139cc318a63fc7761217af4130903f54a2

v_harfbuzz=8.1.1
url_harfbuzz=https://github.com/harfbuzz/harfbuzz/archive/8.1.1.tar.gz
sha256_harfbuzz=b16e6bc0fc7e6a218583f40c7d201771f2e3072f85ef6e9217b36c1dc6b2aa25

v_libpng=1.6.40
url_libpng=https://github.com/pnggroup/libpng/archive/v1.6.40.tar.gz
sha256_libpng=62d25af25e636454b005c93cae51ddcd5383c40fa14aa3dae8f6576feb5692c2

v_libpng_wrap=1.6.40-1
url_libpng_wrap=https://wrapdb.mesonbuild.com/v2/libpng_1.6.40-1/get_patch
sha256_libpng_wrap=bad558070e0a82faa5c0ae553bcd12d49021fc4b628f232a8e58c3fbd281aae1

v_freetype=2.13.2
url_freetype=https://downloads.sourceforge.net/project/freetype/freetype2/2.13.2/freetype-2.13.2.tar.xz
sha256_freetype=12991c4e55c506dd7f9b765933e62fd2be2e06d421505d7950a132e4f1bb484d

v_libass=0.17.1
url_libass=https://github.com/libass/libass/releases/download/0.17.1/libass-0.17.1.tar.xz
sha256_libass=f0da0bbfba476c16ae3e1cfd862256d30915911f7abaa1b16ce62ee653192784

v_uchardet=0.0.8
url_uchardet=https://www.freedesktop.org/software/uchardet/releases/uchardet-0.0.8.tar.xz
sha256_uchardet=e97a60cfc00a1c147a674b097bb1422abd9fa78a2d9ce3f3fdcc2e78a34ac5f0

v_ffmpeg=6.0
url_ffmpeg=https://ffmpeg.org/releases/ffmpeg-6.0.tar.xz
sha256_ffmpeg=57be87c22d9b49c112b6d24bc67d42508660e6b718b3db89c44e47e289137082

v_mpv=0.36.0
url_mpv=https://github.com/mpv-player/mpv/archive/refs/tags/v0.36.0.tar.gz
sha256_mpv=29abc44f8ebee013bb2f9fe14d80b30db19b534c679056e4851ceadf5a5e8bf6

## Build order (topological)
packages=(dav1d mbedtls libxml2 fribidi harfbuzz libpng freetype libass uchardet ffmpeg mpv)

## Direct dependencies
dep_dav1d=()
dep_mbedtls=()
dep_libxml2=()
dep_fribidi=()
dep_harfbuzz=()
dep_libpng=()
dep_freetype=(harfbuzz libpng)
dep_libass=(fribidi harfbuzz freetype)
dep_uchardet=()
dep_ffmpeg=(mbedtls dav1d libxml2)
dep_mpv=(ffmpeg uchardet libass)

## Order in which mk-out-libs collected dylibs
libs_order=(mpv ffmpeg mbedtls dav1d libxml2 uchardet libass harfbuzz fribidi freetype libpng)

## Host tool pins (nixpkgs bc27f0f)
v_host_meson=1.6.0
v_host_cmake=3.30.5
v_host_xcode_major_minor=26.1
