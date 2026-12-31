#!/bin/bash
# Prepare locked, patched source snapshots. No build steps run here.
set -eo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
. ./include/depinfo.sh
. ./include/path.sh
mkdir -p "$CACHE_DIR" "$SRC_DIR"

verify_tag() {
    local repo=repo_$1 tag=v_$1 sha=sha_$1 refs target
    [[ $1 != uchardet ]] || return 0  # Distribution archive only.
    refs=$(git ls-remote --exit-code "https://github.com/${!repo}.git" \
        "refs/tags/${!tag}" "refs/tags/${!tag}^{}")
    target=$(awk 'NR==1 {t=$1} /\^\{\}$/ {t=$1} END {print t}' <<<"$refs")
    [[ $target == "${!sha}" ]] || die "$1 tag resolved to $target"
    log "Verified ${!tag} $target"
}

fetch() {
    local version=v_$1 url=url_$1 sha=sha256_$1 file
    file="$CACHE_DIR/$1-${!version}.archive"
    if [[ ! -f $file ]]; then
        curl -fsSL --retry 3 -o "$file.tmp" "${!url}" || return 1
        echo "${!sha}  $file.tmp" | shasum -a 256 -c --status || die "$1 SHA-256 mismatch"
        mv "$file.tmp" "$file" || return 1
    fi
    echo "${!sha}  $file" | shasum -a 256 -c --status || die "$1 SHA-256 mismatch"
    log "Verified $1 ${!sha}"
    echo "$file"
}

# Entries are lock name, relative path, and a required file within the gitlink.
modules() {
    case "$1" in
        libplacebo)
            echo 'glad 3rdparty/glad glad/__main__.py'
            echo 'fast_float 3rdparty/fast_float include/fast_float/fast_float.h'
            echo 'jinja 3rdparty/jinja src/jinja2/__init__.py'
            echo 'markupsafe 3rdparty/markupsafe src/markupsafe/__init__.py'
            echo 'vulkan_headers 3rdparty/Vulkan-Headers include/vulkan/vulkan.h'
            ;;
        mbedtls) echo 'framework subprojects/mbedtls/framework CMakeLists.txt' ;;
        freetype) echo 'dlg subprojects/dlg include/dlg/dlg.h' ;;
    esac
}

extract_to() {
    mkdir -p "$2"
    tar -xf "$1" --strip-components=1 -C "$2"
}

prepare() {
    local pkg=$1 dest="$SRC_DIR/$1" archive hash module path marker f root
    local hash_stale=0 module_archive
    local -a archives=()
    verify_tag "$pkg"
    archive=$(fetch "$pkg")
    hash=$({
        cat download.sh include/depinfo.sh
        for f in "wrappers/$pkg/"* "patches/$pkg/"*; do
            if [[ -f $f ]]; then shasum -a 256 "$f"; fi
        done
    } | shasum -a 256 | awk '{print $1}')
    while read -r module path marker; do
        module_archive=$(fetch "$module")
        archives+=("$module_archive")
        [[ -f $dest/$path/$marker ]] || hash_stale=1
    done < <(modules "$pkg")
    if [[ -f $dest/.subx-prepared && $(cat "$dest/.subx-prepared") == "$hash" && $hash_stale == 0 ]]; then
        return 0
    fi
    if [[ -d $dest ]]; then
        chmod -R u+w "$dest"
        rm -rf "$dest"
    fi
    root=$dest
    case "$pkg" in
        mbedtls|uchardet) root="$dest/subprojects/$pkg" ;;
    esac
    extract_to "$archive" "$root"
    case "$pkg" in
        brotli|mbedtls|uchardet|libpng|libass|libxml2|ffmpeg) cp "wrappers/$pkg/meson.build" "$dest/" ;;
    esac
    case "$pkg" in
        ffmpeg)
            cp wrappers/ffmpeg/meson.options "$dest/"
            echo "$v_ffmpeg" >"$dest/FF_VERSION" ;;
        mpv) echo "${v_mpv#v}" >"$dest/MPV_VERSION" ;;
    esac
    local i=0
    while read -r module path marker; do
        extract_to "${archives[i]}" "$dest/$path"
        [[ -f $dest/$path/$marker ]] || die "Incomplete $module"
        i=$((i+1))
    done < <(modules "$pkg")
    # The SDK/Objective-C patch precedes the Cocoa guards.
    local -a patches=()
    if [[ $pkg == mpv ]]; then
        patches=(patches/mpv/mpv-darwin-objc.patch patches/mpv/mpv-cocoa-without-swift.patch patches/mpv/mpv-video-cache-continuation-refresh.patch)
    else
        shopt -s nullglob
        patches=(patches/"$pkg"/*.patch)
    fi
    for f in "${patches[@]}"; do
        log "Applying $f"
        patch -p1 -F 0 --batch --forward -d "$dest" <"$f"
    done
    echo "$hash" >"$dest/.subx-prepared"
    chmod -R a-w "$dest"
}

[[ $# -gt 0 ]] || set -- "${sources[@]}"
for pkg in "$@"; do
    [[ $pkg =~ ^[a-z0-9]+$ && " ${sources[*]} " == *" $pkg "* ]] || die "Unknown source: $pkg"
    prepare "$pkg"
done
