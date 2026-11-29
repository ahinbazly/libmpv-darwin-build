#!/bin/bash
# Slice table. Names follow the Nix targets (os-arch, amd64 = x86_64).

slices_ios=(ios-arm64 iossimulator-arm64 iossimulator-amd64)
slices_macos=(macos-arm64 macos-amd64)

# Universal groups: <os>-universal <- slices (lipo input order matches Nix targets order)
universal_ios=(ios-arm64)
universal_iossimulator=(iossimulator-arm64 iossimulator-amd64)
universal_macos=(macos-arm64 macos-amd64)

slice_os() { echo "${1%-*}"; }
slice_arch() { echo "${1##*-}"; }
