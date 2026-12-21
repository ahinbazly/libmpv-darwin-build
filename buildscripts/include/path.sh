#!/bin/bash
# Paths and build-environment hygiene.
#
# Without Nix's sandbox, Meson/CMake/configure would happily discover
# /opt/homebrew or /usr/local libraries. Every package step therefore runs
# under `env -i` with a curated PATH (host-bin) and a PKG_CONFIG_LIBDIR that
# only contains the package's dependency closure.

BS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export BS_DIR
DEPS_DIR="$BS_DIR/deps"
CACHE_DIR="$DEPS_DIR/cache"
SRC_DIR="$DEPS_DIR/src"
BUILD_ROOT="$BS_DIR/build"
PREFIX_ROOT="$BS_DIR/prefix"
STAMP_ROOT="$BS_DIR/.stamps"
OUT_ROOT="$BS_DIR/out"
HOST_BIN="$BS_DIR/host-bin"
VENV_DIR="$BS_DIR/.venv"
EMPTY_PC_DIR="$BS_DIR/.empty-pkgconfig"
WORK_TMP="$BS_DIR/tmp"

: "${DEVELOPER_DIR:=/Applications/Xcode.app/Contents/Developer}"
export DEVELOPER_DIR
XCODE_APP="${DEVELOPER_DIR%/Contents/Developer}"

[ -z "${JOBS:-}" ] && JOBS=$(sysctl -n hw.ncpu)

log() { printf >&2 '\033[1;34m==> %s\033[m\n' "$*"; }
die() { printf >&2 '\033[1;31mERROR: %s\033[m\n' "$*"; exit 1; }

# Transitive dependency closure of a package (excluding itself), in build order.
dep_closure() {
	local pkg="$1" d
	local -a stack=() seen=()
	local varname="dep_${pkg}[@]"
	stack=(${!varname})
	while [ ${#stack[@]} -gt 0 ]; do
		d="${stack[0]}"; stack=("${stack[@]:1}")
		[[ " ${seen[*]} " == *" $d "* ]] && continue
		seen+=("$d")
		varname="dep_${d}[@]"
		stack+=(${!varname})
	done
	for d in "${packages[@]}"; do
		[[ " ${seen[*]} " == *" $d "* ]] && echo "$d"
	done
	return 0
}

# Render the checked-in cross-file template for a slice.
render_cross_file() {
	local slice="$1" out="$2"
	mkdir -p "$(dirname "$out")"
	# Map compiler source/debug paths and ld's separate N_OSO object paths.
	sed -E -e "s|@XCODE_APP@|$XCODE_APP|g" \
		-e "/^(c|cpp|objc|objcpp)_args /s@]\$@, '-ffile-prefix-map=$BS_DIR=/subx']@" \
		-e "/_link_args /s@]\$@, '-Wl,-oso_prefix,$BS_DIR/']@" \
		"$BS_DIR/cross-files/$slice.ini" >"$out.tmp"
	mv "$out.tmp" "$out"
}

# Curated PATH: only pinned host build tools + Apple system dirs.
setup_host_bin() {
	rm -rf "$HOST_BIN"
	mkdir -p "$HOST_BIN" "$EMPTY_PC_DIR" "$WORK_TMP"
	[ -x "$VENV_DIR/bin/meson" ] || die "missing $VENV_DIR (run include/host-tools.sh --setup)"
	ln -s "$VENV_DIR/bin/meson" "$HOST_BIN/meson"
	ln -s "$VENV_DIR/bin/cmake" "$HOST_BIN/cmake"
	# A symlink outside .venv can bypass Python's pyvenv.cfg lookup.
	printf '%s\n' '#!/bin/sh' 'exec "$BS_DIR/.venv/bin/python3" "$@"' >"$HOST_BIN/python3"
	chmod +x "$HOST_BIN/python3"
	ln -s python3 "$HOST_BIN/python"
	local tool real
	for tool in ninja pkg-config; do
		real="$(command -v "$tool" || true)"
		[ -n "$real" ] || die "host tool '$tool' not found"
		ln -s "$(realpath "$real")" "$HOST_BIN/$tool"
	done
	if [ -n "$(ls -A "$EMPTY_PC_DIR")" ]; then
		die "$EMPTY_PC_DIR must stay empty"
	fi
}

# Run a command with a sanitized environment.
#   run_sanitized <pkg-config-libdir> <cmd...>
run_sanitized() {
	local pc_libdir="$1"; shift
	env -i \
		HOME="$HOME" \
		USER="${USER:-}" \
		SOURCE_DATE_EPOCH=315532800 \
		TZ=UTC \
		LANG=C \
		LC_ALL=C \
		TMPDIR="$WORK_TMP" \
		DEVELOPER_DIR="$DEVELOPER_DIR" \
		PATH="$HOST_BIN:/usr/bin:/bin:/usr/sbin:/sbin" \
		PKG_CONFIG_LIBDIR="$pc_libdir" \
		BS_DIR="$BS_DIR" \
		JOBS="$JOBS" \
		SLICE="${SLICE:-}" \
		PKG="${PKG:-}" \
		SRC="${SRC:-}" \
		BUILD="${BUILD:-}" \
		PREFIX="${PREFIX:-}" \
		CROSS_FILE="${CROSS_FILE:-}" \
		NATIVE_FILE="${NATIVE_FILE:-}" \
		"$@"
}
