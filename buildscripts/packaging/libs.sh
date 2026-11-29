#!/bin/bash -e
# Port of nix/packages/mk-out-libs (single-arch branch).
#   libs.sh <slice> <out-dir>
# Collects the slice's dylibs, renames libfoo.N.dylib -> libfoo.dylib, sets
# @rpath ids, rewrites build-prefix deps to @rpath/libfoo.dylib, and strips
# every non-@ LC_RPATH (must happen per single-arch slice, before lipo).

set -o pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
. ./include/depinfo.sh
. ./include/path.sh

slice="$1"
out="$2"
[ -n "$slice" ] && [ -n "$out" ] || die "usage: libs.sh <slice> <out-dir>"

rm -rf "$out"
mkdir -p "$out"

for pkg in "${libs_order[@]}"; do
	lib="$PREFIX_ROOT/$slice/$pkg/lib"
	[ -d "$lib" ] || die "[$slice] missing $lib (build $pkg first)"
	find "$lib" -type f -name '*.dylib' ! -name '*-subset.*.dylib' -exec cp {} "$out/" \;
done

for file in "$out"/lib*.dylib; do
	new_path="$(echo "$file" | sed -E 's/^(.*\/lib[^.]*).*$/\1.dylib/')"
	[ "$file" == "$new_path" ] || mv "$file" "$new_path"
done

for file in "$out"/lib*.dylib; do
	install_name_tool -id "@rpath/$(basename "$file")" "$file"
done

# Build-prefix deps (Nix: /nix/store/**) -> @rpath/<basename>
for file in "$out"/lib*.dylib; do
	for dep in $(otool -L "$file" | tail -n +3 | sed -n "s|^[[:space:]]*\($PREFIX_ROOT/[^ ]*\).*|\1|p"); do
		install_name_tool -change "$dep" "@rpath/$(basename "$dep")" "$file"
	done
done

# @rpath/libfoo.99.dylib -> @rpath/libfoo.dylib
for file in "$out"/lib*.dylib; do
	for dep in $(otool -L "$file" | tail -n +3 | sed -n 's|^[[:space:]]*\(@rpath/[^ ]*\).*|\1|p'); do
		name="$(echo "$dep" | sed -n 's|@rpath/\(lib[^.]*\).*|\1.dylib|p')"
		[ "$dep" == "@rpath/$name" ] || install_name_tool -change "$dep" "@rpath/$name" "$file"
	done
done

for file in "$out"/lib*.dylib; do
	otool -l "$file" | awk '$1 == "cmd" && $2 == "LC_RPATH" { getline; getline; print $2 }' |
		while read -r rp; do
			case "$rp" in
			@*) ;;
			*) install_name_tool -delete_rpath "$rp" "$file" ;;
			esac
		done
done

log "[$slice] libs: $(ls "$out" | wc -l | tr -d ' ') dylibs -> $out"
