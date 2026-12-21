# libmpv build

Provides builds of [libmpv](https://github.com/mpv-player/mpv) for macOS & iOS,
used by [media_kit](https://github.com/alexmercerind/media_kit), compatible
with commercial use for playback, and GPL use for encoding.

Heavily inspired by [Homebrew](https://github.com/Homebrew/brew) and
[IINA](https://github.com/iina/iina).

## SubX build (Bash + Meson + Ninja + CMake + Xcode)

The Nix pipeline was replaced by `buildscripts/`, laid out like
`libmpv-android-video-build`. It produces only the two SubX artifacts:
`libmpv-xcframeworks_<version>_{ios,macos}-universal-video-default.tar.gz`.

### Setup

- Xcode 26.1.x (`DEVELOPER_DIR` defaults to `/Applications/Xcode.app/Contents/Developer`)
- Homebrew `ninja` and `pkgconf`
- Python 3.14 with Jinja2, Meson 1.6.0 and CMake 3.30.5 in a local venv:

```shell
$ cd buildscripts
$ ./include/host-tools.sh --setup
```

### Build

```shell
$ ./build.sh --target all --version 0.7.0-subx2          # all 4 slices + both tarballs
$ ./build.sh --slice ios-arm64 --skip-bundle             # one slice, no packaging
$ ./build.sh --slice macos-arm64 --only mpv              # rebuild one package
$ ./bundle.sh --target ios --version <v>                 # re-package cached builds
$ ls out/*.tar.gz
```

Sources are fetched into `deps/` and checked against the SHA-256 values in
`include/depinfo.sh`. Builds run under `env -i` with a curated `PATH` and a
per-package `PKG_CONFIG_LIBDIR`, so Homebrew libraries cannot leak in; each
package and the final xcframeworks pass `verify/leak_check.py`.

### VP9 VideoToolbox audit for FFmpeg n7.1.3

Retire `ffmpeg-fix-vp9-hwaccel.patch`. At `9031e43` the Apple wrapper
enabled the standard `vp9` decoder and the `vp9_videotoolbox` hardware
accelerator. The patch added a separate decoder in `libavcodec/allcodecs.c`
and moved the VideoToolbox hardware configuration from the standard
decoder to that custom decoder in `libavcodec/vp9.c`. Only the custom
decoder requested the Intel superframe merge workaround for FFmpeg #9599.

All five baseline `config_components.h` files set `CONFIG_VP9_DECODER`,
`CONFIG_VP9_VIDEOTOOLBOX_HWACCEL` and `CONFIG_VP9_SUPERFRAME_SPLIT_BSF`
to 1. Both `CONFIG_VP9_VIDEOTOOLBOX_DECODER` and
`CONFIG_VP9_SUPERFRAME_BSF` were 0. The macOS x86_64 codec and BSF lists
confirm registration of `ff_vp9_decoder` and `ff_vp9_superframe_split_bsf`.

At `f46e514`, `libavcodec/allcodecs.c:378` declares the standard decoder.
`libavcodec/vp9.c:1832–1872` keeps its split filter and exposes
`HWACCEL_VIDEOTOOLBOX(vp9)` on that same decoder. `configure:3118,3283–3284`
selects the split filter for VP9 and the VP9 decoder for the accelerator.
Retain this upstream path. The macOS x86_64 build and binary audits remain
required. This source review does not establish Intel hardware behavior.

### Verify against a published release

```shell
$ .venv/bin/python3 verify/parity_audit.py --baseline <published.tar.gz> --new out/<new.tar.gz>
$ verify/smoke/run_smoke.sh <published-macos.tar.gz> out/<new-macos.tar.gz>
```

### Release (manual)

CI (`.github/workflows/ci.yaml`) is `workflow_dispatch`-only and never creates
releases. Tag the commit, push the tag, and attach the two tarballs with
`gh release create <tag> --prerelease out/*.tar.gz`. Published tags (such as
`0.6.6-subx1`) are never moved or re-uploaded.

## Naming convention

```
libmpv-<format>_<version>_<os>-<arch>-<variant>-<flavor>.tar.gz
```

| Component   | Notes                           | Value                      |
| ----------- | ------------------------------- | -------------------------- |
| **format**  | Output format of built files    | libs, xcframeworks         |
| **version** | Semantic version                | v0.0.1, …                  |
| **os**      | Operating system                | ios, iossimulator, macos   |
| **arch**    | Architecture                    | arm64, amd64, universal    |
| **variant** | Usage context                   | audio, video               |
| **flavor**  | Available decoders and encoders | default, full, encodersgpl |

Inclusion:

- Variants: $audio \subset video$
- Flavors: $audio \subset full \subset encodersgpl$

## Minimum versions

<table>
  <thead>
    <tr>
      <th>Platform</th>
      <th>Arch</th>
      <th>Min Version</th>
      <th>Notes</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td rowspan="2"><strong>macOS</strong></td>
      <td>amd64</td>
      <td rowspan="2"><code>12.0</code></td>
      <td rowspan="2">Universal binary</td>
    </tr>
    <tr>
      <td>arm64</td>
    </tr>
    <tr>
      <td><strong>iOS</strong></td>
      <td>arm64</td>
      <td><code>15.0</code></td>
      <td>Device</td>
    </tr>
    <tr>
      <td><strong>iOS Simulator</strong></td>
      <td>arm64</td>
      <td><code>15.0</code></td>
      <td>Apple Silicon</td>
    </tr>
  </tbody>
</table>

## Dependencies

```mermaid
flowchart LR
    subgraph legend[Legend]
        direction TB
        subgraph links
            Q(node):::decoders -- "required" --> R(node):::decoders
            S(node):::decoders -. "optional" .-> T(node):::decoders
        end

        subgraph variants
            U(audio & video):::decoders
            V{{video only}}:::decoders
        end

        subgraph flavors
            W(default, full):::decoders
            X(encodersgpl):::encoders
        end
    end

    subgraph content[ ]
        direction LR
        A(mpv):::decoders -.-> B{{uchardet}}:::decoders
        A                 -.-> C{{libass}}:::decoders
        A                 -->  D(ffmpeg):::decoders
        A                 -->  PL(libplacebo, static):::decoders

        E(fftools-ffi):::encoders --> D

        %% libass
        G -.-> F{{libpng}}:::decoders
        C -->  G{{freetype}}:::decoders
        C -->  H{{fribidi}}:::decoders
        C -->  I{{harfbuzz}}:::decoders
        G -.-> I

        %% ffmpeg
        D -.-> J(mbedtls):::decoders
        D -.-> K{{dav1d}}:::decoders
        D -.-> L{{libxml2}}:::decoders
        D -.-> M(libvorbis):::encoders
        D -.-> N{{libvpx}}:::encoders
        D -.-> O{{libx264}}:::encoders
        M -->  P(libogg):::encoders
    end

    classDef decoders stroke:#888
    classDef encoders stroke:#14a,stroke-width:3px
    classDef legend fill:transparent,stroke:#8882
    classDef content fill:transparent,stroke:transparent
    classDef card fill:transparent,stroke:#888a

    legend:::legend
    content:::content
    links:::card
    variants:::card
    flavors:::card
```

- [**mpv**](https://github.com/mpv-player/mpv): A free (as in freedom) media
  player for the command line. It supports a wide variety of media file formats,
  audio and video codecs, and subtitle types

- [**ffmpeg**](https://ffmpeg.org): A cross-platform solution for converting,
  streaming, and recording audio and video, with support for a wide range of
  codecs and formats

- [**fftools-ffi**](https://github.com/moffatman/fftools-ffi): FFmpeg's
  command-line interface exposed as a shared library for FFI usage

- [**libass**](https://github.com/libass/libass): A library for rendering
  subtitles in videos, with support for advanced text formatting and positioning
  features (made optional with a patch)

- [**fribidi**](https://github.com/fribidi/fribidi): A library for handling
  bidirectional text (such as Arabic or Hebrew) in Unicode strings, with support
  for complex shaping and layout

- [**freetype**](https://sourceforge.net/projects/freetype/): A library for
  rendering high-quality text in graphics applications, with support for a wide
  range of font formats and glyph rendering techniques

- [**harfbuzz**](https://github.com/harfbuzz/harfbuzz): A library for shaping
  and laying out text in multiple languages and scripts, with support for
  advanced typography features such as ligatures and kerning

- [**libpng**](https://github.com/pnggroup/libpng): A library for reading and
  writing PNG (Portable Network Graphics) images, providing efficient image
  compression and lossless data handling

- [**dav1d**](https://code.videolan.org/videolan/dav1d): A library for
  cross-platform AV1 decoding

- [**libogg**](https://github.com/xiph/ogg): Reference implementation of the Ogg
  media container

- [**libvorbis**](https://github.com/xiph/vorbis): Reference implementation of
  the Ogg Vorbis audio format

- [**libvpx**](https://gitlab.freedesktop.org/gstreamer/meson-ports/libvpx):
  Reference implementation of the VP8 and VP9 video formats

- [**libx264**](https://www.videolan.org/developers/x264.html): Free software
  library for encoding video streams into the H.264/MPEG-4 AVC compression
  format

- [**mbedtls**](https://www.libressl.org/): An open source, portable, easy to
  use, readable and flexible TLS library

- [**libxml2**](http://xmlsoft.org/): A library for processing XML data, used by
  ffmpeg to support the Dash protocol

- [**uchardet**](https://www.freedesktop.org/wiki/Software/uchardet/): A C++
  port of the Universal Character Encoding Detector (used by Mozilla Firefox
  and Thunderbird) for detecting the encoding of input text

## Commercial use

### Default, Full flavors

| Dependency | Licence                                                | Commercial use |
| ---------- | ------------------------------------------------------ | :------------: |
| mpv        | LGPL-2.1 (`-Dgpl=false`)                               |       ✅       |
| ffmpeg     | LGPL-2.1 (`--enable-gpl` & `--enable-nonfree` omitted) |       ✅       |
| libass     | ISC                                                    |       ✅       |
| freetype   | FreeType                                               |       ✅       |
| harfbuzz   | MIT                                                    |       ✅       |
| fribidi    | LGPL-2.1                                               |       ✅       |
| libpng     | zlib/libpng                                            |       ✅       |
| mbedtls    | Apache 2.0                                             |       ✅       |
| uchardet   | MPL-1.1, GPL-2, LGPL-2.1                               |       ✅       |
| libxml2    | MIT                                                    |       ✅       |
| dav1d      | BSD-2-clause                                           |       ✅       |

### Encoders-GPL flavor

| Dependency  | Licence                              | Commercial use |
| ----------- | ------------------------------------ | :------------: |
| mpv         | LGPL-2.1 (`-Dgpl=false`)             |       ✅       |
| ffmpeg      | GPL-2.1 (`--enable-nonfree` omitted) |       ❌       |
| libass      | ISC                                  |       ✅       |
| freetype    | FreeType                             |       ✅       |
| harfbuzz    | MIT                                  |       ✅       |
| fribidi     | LGPL-2.1                             |       ✅       |
| libpng     | zlib/libpng                           |       ✅       |
| mbedtls     | Apache 2.0                           |       ✅       |
| uchardet    | MPL-1.1, GPL-2, LGPL-2.1             |       ✅       |
| libxml2     | MIT                                  |       ✅       |
| dav1d       | BSD-2-clause                         |       ✅       |
| fftools-ffi | LGPL-2.1                             |       ✅       |
| libx264     | GPL-2.0+                             |       ❌       |
| libvpx      | BSD-3-clause                         |       ✅       |
| libvorbis   | BSD-3-clause                         |       ✅       |
| libogg      | BSD-3-clause                         |       ✅       |

## Notes

- Some dependencies, which are not needed at the moment, may be added in the
  future:

  - [**libbluray**](https://code.videolan.org/videolan/libbluray): A library for
    reading and parsing Blu-ray discs, with support for advanced features such
    as BD-J menus and seamless branching

  - [**libarchive**](https://github.com/libarchive/libarchive): A library for
    reading various archive formats, including tar and zip, with support for
    compression and metadata, and a flexible API for reading and extracting
    archive contents

- We use `meson` as much as possible in order to simplify cross-compilation, at
  the cost of some heaviness regarding legacy packages

## How the libass optional patch was created

As the dependency of mpv on libass is deeply embedded in the code, the simplest
solution was to:

1. Remove the dynamic linking in `meson.build`.
2. Include the `ass/ass.h` and `ass/ass_types.h` headers directly in the code
3. Remove the call to `ass_library_version` in `player/command.c`
4. Remove the calls to `ass_library_init`, called by `mp_ass_init`, in
   `sub/osd_libass.c` and `sub/sd_ass.c`

## Resources

- https://github.com/stps/mpv-ios-scripts
- https://github.com/iina/homebrew-mpv-iina
- https://github.com/mpv-android/mpv-android
- https://github.com/jnozsc/mpv-nightly-build
- https://github.com/smplayer-dev/mpv
- https://github.com/smplayer-dev/smplayer
- https://github.com/ldwardx/mpv-build-mac-iOS
- https://github.com/birros/godot_tl/tree/ca2fc4151bd8141241151dd6e29768608600473a/toolchains
- https://github.com/Vargol/ffmpeg-apple-arm64-build
- https://github.com/arthenica/ffmpeg-kit
