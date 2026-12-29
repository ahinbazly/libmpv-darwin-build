#!/bin/bash -e
# Verify (or create with --setup) the pinned host build tools.
# Host tools never link into target slices; the leak gate enforces that.

cd "$(dirname "${BASH_SOURCE[0]}")/.."
. ./include/depinfo.sh
. ./include/path.sh

export SOURCE_DATE_EPOCH=315532800
if [ "${1:-}" == "--setup" ]; then
	py="${PYTHON:-python3.14}"
	command -v "$py" >/dev/null || die "$py not found"
	rm -rf "$VENV_DIR"
	"$py" -m venv "$VENV_DIR"
	"$VENV_DIR/bin/pip" install -q "meson==$v_host_meson" "cmake==$v_host_cmake" "Jinja2==$v_host_jinja" "MarkupSafe==$v_host_markupsafe" --only-binary=:all:
fi

fail=0
check() { if ! "$@"; then fail=1; fi; }

[ -x "$VENV_DIR/bin/meson" ] || die "no venv; run: include/host-tools.sh --setup"
check "$VENV_DIR/bin/python3" -I - "$v_host_jinja" "$v_host_markupsafe" <<'PYTHON'
import sys
from importlib.metadata import version
import jinja2, markupsafe
if sys.version_info[:2] != (3, 14) or [version('Jinja2'), version('MarkupSafe')] != sys.argv[1:]:
    sys.exit("unexpected Python or code generation dependencies")
print("Jinja2=%s MarkupSafe=%s" % tuple(sys.argv[1:]))
PYTHON
mv="$("$VENV_DIR/bin/meson" --version)"
cv="$("$VENV_DIR/bin/cmake" --version | head -1 | awk '{print $3}')"
[ "$mv" == "$v_host_meson" ] || { echo "meson $mv != $v_host_meson"; fail=1; }
[ "$cv" == "$v_host_cmake" ] || { echo "cmake $cv != $v_host_cmake"; fail=1; }
for t in ninja pkg-config unzip rsync bc make perl xcrun lipo vtool otool install_name_tool codesign plutil; do
	command -v "$t" >/dev/null || { echo "missing host tool: $t"; fail=1; }
done
xv="$(DEVELOPER_DIR="$DEVELOPER_DIR" xcodebuild -version | head -1 | awk '{print $2}')"
case "$xv" in
	"$v_host_xcode_major_minor"*) ;;
	*) echo "WARNING: Xcode $xv (0.6.6-subx1 baseline used Xcode 26.1.1); minos clamps may differ" ;;
esac
echo "meson=$mv cmake=$cv ninja=$(ninja --version) pkg-config=$(pkg-config --version) python=$("$VENV_DIR/bin/python3" --version | awk '{print $2}') xcode=$xv"
[ $fail -eq 0 ] || die "host tool check failed"
