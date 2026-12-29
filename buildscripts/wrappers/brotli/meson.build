project('brotli', 'c',
  version: '1.2.1',
  default_options: ['buildtype=release'],
)

pkgconfig = import('pkgconfig')

brotlidec_sources = [
  'c/common/constants.c',
  'c/common/context.c',
  'c/common/dictionary.c',
  'c/common/platform.c',
  'c/common/shared_dictionary.c',
  'c/common/transform.c',
  'c/dec/bit_reader.c',
  'c/dec/decode.c',
  'c/dec/huffman.c',
  'c/dec/prefix.c',
  'c/dec/state.c',
  'c/dec/static_init.c',
]

brotli_inc = include_directories('c/include')

libbrotlidec = static_library('brotlidec',
  brotlidec_sources,
  include_directories: brotli_inc,
  install: true,
)

install_headers(
  'c/include/brotli/decode.h',
  'c/include/brotli/port.h',
  'c/include/brotli/shared_dictionary.h',
  'c/include/brotli/types.h',
  subdir: 'brotli',
)

pkgconfig.generate(libbrotlidec,
  name: 'libbrotlidec',
  filebase: 'libbrotlidec',
  description: 'Brotli decoder library',
  version: meson.project_version(),
)
