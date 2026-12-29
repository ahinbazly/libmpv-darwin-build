project('libpng', 'c', version: '1.6.59', meson_version: '>=1.3')
sources = files(
  'png.c', 'pngerror.c', 'pngget.c', 'pngmem.c', 'pngpread.c',
  'pngread.c', 'pngrio.c', 'pngrtran.c', 'pngrutil.c', 'pngset.c',
  'pngtrans.c', 'pngwio.c', 'pngwrite.c', 'pngwtran.c', 'pngwutil.c',
)
if host_machine.cpu_family() == 'aarch64'
  sources += files('arm/arm_init.c', 'arm/filter_neon_intrinsics.c',
                   'arm/palette_neon_intrinsics.c')
  flags = ['-DPNG_ARM_NEON_OPT=2']
elif host_machine.cpu_family() == 'x86_64'
  sources += files('intel/intel_init.c', 'intel/filter_sse2_intrinsics.c')
  flags = ['-DPNG_INTEL_SSE_OPT=1']
else
  error('Unsupported Darwin CPU')
endif

conf = configure_file(input: 'scripts/pnglibconf.h.prebuilt',
                      output: 'pnglibconf.h', copy: true)
install_headers('png.h', 'pngconf.h', conf, subdir: 'libpng16')
png = shared_library('png16', sources, version: '16.59.0',
                     dependencies: dependency('zlib'), c_args: flags, install: true)
pc = import('pkgconfig')
foreach name : ['libpng16', 'libpng']
  pc.generate(png, name: 'libpng', filebase: name, subdirs: 'libpng16',
              description: 'PNG image library', requires_private: ['zlib'])
endforeach
