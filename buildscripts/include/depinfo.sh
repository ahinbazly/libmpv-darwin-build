#!/bin/bash
# Dependency pins for the video-default graph.
# Supporting libraries retain the 0.6.6-subx2 release archives.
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

v_ffmpeg=n7.1.3
url_ffmpeg=https://codeload.github.com/FFmpeg/FFmpeg/tar.gz/f46e514491172d15bd74b4abb1814cd2f05a763e
sha256_ffmpeg=1fa39b5a6ae9ac02c2cf280ec5cc8321a0dd0b9ab34b6c73133cafccaf5dfa79

v_libplacebo=7.365.0
url_libplacebo=https://codeload.github.com/haasn/libplacebo/tar.gz/d4624cbfb37fdef337a7da5794b66202671a89cd
sha256_libplacebo=8370e47a802f653040b116b3849b3c257f5defaa4b247172c7ca40df637293de

v_glad=73db193f853e2ee079bf3ca8a64aa2eaf6459043
url_glad=https://codeload.github.com/Dav1dde/glad/tar.gz/$v_glad
sha256_glad=33dbeae44d8315ece57e14eba4b1b4a02ac5406d1c4f49cd20048c91522a6b9a

v_fast_float=97b54ca9e75f5303507699d27c6b4f4efe4641a1
url_fast_float=https://codeload.github.com/fastfloat/fast_float/tar.gz/$v_fast_float
sha256_fast_float=2b132274539286e41f37857cac22aa8441d21bd86d55de825a3342b149f66801

v_mpv=v0.41.0-110
url_mpv=https://codeload.github.com/mpv-player/mpv/tar.gz/32a164cc017acab50389f2194f720ccfd0b01a28
sha256_mpv=32be3dc8bbf938c71c674375670b88fa9d0ae098f618672615cb8af9275e3568

## Build order (topological)
packages=(dav1d mbedtls libxml2 fribidi harfbuzz libpng freetype libass uchardet ffmpeg libplacebo mpv)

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
dep_libplacebo=()
dep_mpv=(libplacebo ffmpeg uchardet libass)

## Order in which mk-out-libs collected dylibs
libs_order=(mpv ffmpeg mbedtls dav1d libxml2 uchardet libass harfbuzz fribidi freetype libpng)

## Host tool pins (nixpkgs bc27f0f)
v_host_meson=1.6.0
v_host_cmake=3.30.5
v_host_xcode_major_minor=26.1
