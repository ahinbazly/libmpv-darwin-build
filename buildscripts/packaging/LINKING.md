# SubX native SDK 0.42.subx.3.0

Use only headers matching the binary and target. Pass -I followed by the slice's
include directory. For iOS 15 use ios-arm64 on device and iossimulator-arm64
in Simulator. For macOS 12 use macos-arm64 or macos-amd64 for Intel. Check the
per-framework minimum OS values in native-manifest.json for SDK clamps.

Use the matching CocoaPods archive or all 18 SwiftPM binary targets. Add the
selected XCFramework slice directories to the framework search paths. Link
-framework Mpv -framework Avcodec -framework Avformat -framework Avutil
-framework Avfilter -framework Swscale -framework Swresample. Embed and sign
all 18 frameworks once. Use @executable_path/Frameworks on iOS and
@executable_path/../Frameworks on macOS. Never link another FFmpeg runtime.

FFmpeg is LGPLv3 or later. Preserve the notices under licenses and allow
replacement of the shared libraries. The sources table identifies upstream
archives and revisions. Use the recorded revision of
https://github.com/ahinbazly/libmpv-darwin-build for patches and build recipes.
The manifest hashes runtime archives and SDK contents. The external
checksums.sha256 covers the manifest and completed SDK archive as well.
