#!/bin/bash
# 0.42.subx.3.0 source locks

v_mpv=v0.42.0
repo_mpv=mpv-player/mpv
sha_mpv=b0841e8c4d156b8403dc1876c4cbd9011eb583f3
url_mpv=https://codeload.github.com/mpv-player/mpv/tar.gz/$sha_mpv
sha256_mpv=a4a79fa6ca728762ac407734b0f93dbcbba250c3bb3bf97b77a342042be802e4

v_ffmpeg=n9.1
repo_ffmpeg=FFmpeg/FFmpeg
sha_ffmpeg=74e4393595cf2b5857f0da925c4e0dd74ea306e5
url_ffmpeg=https://codeload.github.com/FFmpeg/FFmpeg/tar.gz/$sha_ffmpeg
sha256_ffmpeg=4ae3618b0d38a14bb8f86a6b90de63c4b6b55d4de8e812a4900d07d2188b54de

v_libplacebo=v7.387.0
repo_libplacebo=haasn/libplacebo
sha_libplacebo=275f7dea27924cdd34ab2e6c20e448b6bc4fab65
url_libplacebo=https://codeload.github.com/haasn/libplacebo/tar.gz/$sha_libplacebo
sha256_libplacebo=adbca47395410ada01414bc527e0103c716b9b758be857464c40e5ff0ec695be

v_mbedtls=v3.6.8
repo_mbedtls=Mbed-TLS/mbedtls
sha_mbedtls=82e69999f91126589a28b70dd75b69fbcabe2711
url_mbedtls=https://codeload.github.com/Mbed-TLS/mbedtls/tar.gz/$sha_mbedtls
sha256_mbedtls=49562d7a841503708ab8a8d2ef4939e655dfa3d2363ab8400c2f426684f60492

v_dav1d=1.6.0
repo_dav1d=videolan/dav1d
sha_dav1d=fea5342874fecce9020b0580073962b1e4999b15
url_dav1d=https://codeload.github.com/videolan/dav1d/tar.gz/$sha_dav1d
sha256_dav1d=534a7875035178307e76eecd462bb5a0c3fb8799316fb33c8714db3dd10a0f55

v_libass=0.17.5
repo_libass=libass/libass
sha_libass=4a05d8127f525943ebf45fdc6497c9e665947f0d
url_libass=https://github.com/libass/libass/releases/download/0.17.5/libass-0.17.5.tar.xz
sha256_libass=2dca25c0e0c837ddf00b52011b3f82cac1e4ddd3ad018227806b0c2288864acc

v_freetype=VER-2-15-0
repo_freetype=freetype/freetype
sha_freetype=37515cf56ba3349656049edbed89ffc6f6466f2d
url_freetype=https://codeload.github.com/freetype/freetype/tar.gz/$sha_freetype
sha256_freetype=9efee8b0508e142f38d1c7e2e192d3e5041aa4bbf6c2ab1a901518211f76a914

v_harfbuzz=15.2.0
repo_harfbuzz=harfbuzz/harfbuzz
sha_harfbuzz=ed51d202cfd0c29372d3ee056eb0dc715688a410
url_harfbuzz=https://codeload.github.com/harfbuzz/harfbuzz/tar.gz/$sha_harfbuzz
sha256_harfbuzz=e427eb8c7ca5f0911dc008273b59257fa1bc718f00c296daf163b5c763f38d62

v_fribidi=v1.0.18
repo_fribidi=fribidi/fribidi
sha_fribidi=15393e4937aa95bcf865d92143735746aeb654fa
url_fribidi=https://github.com/fribidi/fribidi/releases/download/v1.0.18/fribidi-1.0.18.tar.xz
sha256_fribidi=1de5e8073d035388b71d0b2d452b1da1f8caeea8a7702997b401fe1b6250727f

v_libxml2=v2.15.4
repo_libxml2=GNOME/libxml2
sha_libxml2=96498992efa48d52b0e8b83058bd88dbdaf153c1
url_libxml2=https://download.gnome.org/sources/libxml2/2.15/libxml2-2.15.4.tar.xz
sha256_libxml2=98087fd181d9070724f3fbc65c7377db03038eb92bd882374daff44940138821

v_libpng=v1.6.59
repo_libpng=pnggroup/libpng
sha_libpng=cd952f49f95bb27154ae77dbb103032d95f6e580
url_libpng=https://codeload.github.com/pnggroup/libpng/tar.gz/$sha_libpng
sha256_libpng=ef1bccad2b2a58eb3c09e06ffe3b72b8604abda8b5011e4c4bb5391989040f26

v_uchardet=0.0.8
url_uchardet=https://www.freedesktop.org/software/uchardet/releases/uchardet-0.0.8.tar.xz
sha256_uchardet=e97a60cfc00a1c147a674b097bb1422abd9fa78a2d9ce3f3fdcc2e78a34ac5f0

v_brotli=v1.2.1
repo_brotli=google/brotli
sha_brotli=db24a98aed38a16de78cc05ca15cdd8dc2a0d92d
url_brotli=https://codeload.github.com/google/brotli/tar.gz/$sha_brotli
sha256_brotli=113b9685dfc14dd2f3360d077283266eec2fbdfb0fe3e5600f11be151da0d68e

v_zstd=v1.6.0
repo_zstd=facebook/zstd
sha_zstd=916e8e70b33317d469a41ee837e47317807815c8
url_zstd=https://codeload.github.com/facebook/zstd/tar.gz/$sha_zstd
sha256_zstd=c6fef18ad5398c2d09fdacc58955ba5e8a088494b876aad9d8bb4d7258ead641

repo_glad=Dav1dde/glad
sha_glad=73db193f853e2ee079bf3ca8a64aa2eaf6459043
v_glad=$sha_glad
url_glad=https://codeload.github.com/Dav1dde/glad/tar.gz/$sha_glad
sha256_glad=33dbeae44d8315ece57e14eba4b1b4a02ac5406d1c4f49cd20048c91522a6b9a

repo_fast_float=fastfloat/fast_float
sha_fast_float=97b54ca9e75f5303507699d27c6b4f4efe4641a1
v_fast_float=$sha_fast_float
url_fast_float=https://codeload.github.com/fastfloat/fast_float/tar.gz/$sha_fast_float
sha256_fast_float=2b132274539286e41f37857cac22aa8441d21bd86d55de825a3342b149f66801

repo_jinja=pallets/jinja
sha_jinja=15206881c006c79667fe5154fe80c01c65410679
v_jinja=$sha_jinja
url_jinja=https://codeload.github.com/pallets/jinja/tar.gz/$sha_jinja
sha256_jinja=b88a20dcc2e34072fcf4159325bc6c34cd4b29a81a8b83d15d2f28ba561da296

repo_markupsafe=pallets/markupsafe
sha_markupsafe=297fc8e356e6836a62087949245d09a28e9f1b13
v_markupsafe=$sha_markupsafe
url_markupsafe=https://codeload.github.com/pallets/markupsafe/tar.gz/$sha_markupsafe
sha256_markupsafe=da7c010c9c81a66ac73036558c1fcb6212b50482f43211cd1254035b94f82414

repo_vulkan_headers=KhronosGroup/Vulkan-Headers
sha_vulkan_headers=74d8a6cb930c68ef617b202c3ff3c59d919e086b
v_vulkan_headers=$sha_vulkan_headers
url_vulkan_headers=https://codeload.github.com/KhronosGroup/Vulkan-Headers/tar.gz/$sha_vulkan_headers
sha256_vulkan_headers=75967a8288ff16044a86d1af462b96d2e75c435937efb75f2bb4102ab0382f29

repo_framework=Mbed-TLS/mbedtls-framework
sha_framework=ced31491c5ec907a6be533512f19dc1779230ac1
v_framework=$sha_framework
url_framework=https://codeload.github.com/Mbed-TLS/mbedtls-framework/tar.gz/$sha_framework
sha256_framework=66c5bea27c94cb0e6838c741593e1832497f386b639d64f0a3c3dbf1d71f9055

repo_dlg=nyorain/dlg
sha_dlg=395ccad2c1e0daae535c4d20bb0a3f2424648e17
v_dlg=$sha_dlg
url_dlg=https://codeload.github.com/nyorain/dlg/tar.gz/$sha_dlg
sha256_dlg=263a4a3777d9839e34cd41db988310659e0c00eab37beb7aedd30511a460133b

sources=(mpv ffmpeg libplacebo mbedtls dav1d libass freetype harfbuzz fribidi libxml2 libpng uchardet brotli zstd)

## Build order (topological)
packages=(dav1d mbedtls libxml2 fribidi harfbuzz libpng freetype libass uchardet brotli zstd ffmpeg libplacebo mpv)

## Direct dependencies
dep_dav1d=()
dep_mbedtls=()
dep_libxml2=()
dep_fribidi=()
dep_harfbuzz=()
dep_libpng=()
dep_freetype=(harfbuzz libpng)
dep_brotli=()
dep_zstd=()
dep_libass=(fribidi harfbuzz freetype)
dep_uchardet=()
dep_ffmpeg=(mbedtls dav1d libxml2 libass brotli zstd)
dep_libplacebo=()
dep_mpv=(libplacebo ffmpeg uchardet libass)

## Order in which mk-out-libs collected dylibs
libs_order=(mpv ffmpeg mbedtls dav1d libxml2 uchardet libass harfbuzz fribidi freetype libpng)

## Host tool pins (nixpkgs bc27f0f)
v_host_meson=1.6.0
v_host_cmake=3.30.5
v_host_xcode_major_minor=26.1

v_host_jinja=3.1.6
v_host_markupsafe=3.0.3
