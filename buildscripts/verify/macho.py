"""Minimal Mach-O reader (thin + fat, 64-bit) used by leak-check and parity audit."""

import struct

CPU = {0x0100000C: "arm64", 0x01000007: "x86_64"}
PLATFORM = {1: "MACOS", 2: "IOS", 7: "IOSSIMULATOR"}

LC_REQ_DYLD = 0x80000000
LC_LOAD_DYLIB = 0xC
LC_ID_DYLIB = 0xD
LC_LOAD_WEAK_DYLIB = 0x18 | LC_REQ_DYLD
LC_RPATH = 0x1C | LC_REQ_DYLD
LC_REEXPORT_DYLIB = 0x1F | LC_REQ_DYLD
LC_LAZY_LOAD_DYLIB = 0x20
LC_LOAD_UPWARD_DYLIB = 0x23 | LC_REQ_DYLD
LC_CODE_SIGNATURE = 0x1D
LC_SYMTAB = 0x2
LC_VERSION_MIN_MACOSX = 0x24
LC_VERSION_MIN_IPHONEOS = 0x25
LC_BUILD_VERSION = 0x32

DYLIB_LOADS = {
    LC_LOAD_DYLIB: "LC_LOAD_DYLIB",
    LC_LOAD_WEAK_DYLIB: "LC_LOAD_WEAK_DYLIB",
    LC_REEXPORT_DYLIB: "LC_REEXPORT_DYLIB",
    LC_LAZY_LOAD_DYLIB: "LC_LAZY_LOAD_DYLIB",
    LC_LOAD_UPWARD_DYLIB: "LC_LOAD_UPWARD_DYLIB",
}

MH_MAGIC_64 = 0xFEEDFACF
FAT_MAGIC = 0xCAFEBABE


def _ver(v):
    return f"{v >> 16}.{(v >> 8) & 0xFF}" + (f".{v & 0xFF}" if v & 0xFF else "")


def is_macho(data):
    if len(data) < 4:
        return False
    return struct.unpack_from(">I", data, 0)[0] == FAT_MAGIC or struct.unpack_from("<I", data, 0)[0] == MH_MAGIC_64


def _cstr(data, start, end):
    return data[start:end].split(b"\0")[0].decode()


def _thin(data, off):
    magic = struct.unpack_from("<I", data, off)[0]
    if magic != MH_MAGIC_64:
        raise ValueError(f"unsupported Mach-O magic {magic:#x}")
    cpu, _sub, _ft, ncmds, _size, _flags, _res = struct.unpack_from("<iiIIIII", data, off + 4)
    s = {
        "arch": CPU.get(cpu, hex(cpu)),
        "id": None,
        "loads": [],
        "rpaths": [],
        "platform": None,
        "minos": None,
        "sdk": None,
        "version_cmd": None,
        "signed": False,
        "oso": 0,
    }
    p = off + 32
    for _ in range(ncmds):
        cmd, cs = struct.unpack_from("<II", data, p)
        if cmd == LC_ID_DYLIB:
            s["id"] = _cstr(data, p + struct.unpack_from("<I", data, p + 8)[0], p + cs)
        elif cmd in DYLIB_LOADS:
            s["loads"].append(_cstr(data, p + struct.unpack_from("<I", data, p + 8)[0], p + cs))
        elif cmd == LC_RPATH:
            s["rpaths"].append(_cstr(data, p + struct.unpack_from("<I", data, p + 8)[0], p + cs))
        elif cmd == LC_CODE_SIGNATURE:
            s["signed"] = True
        elif cmd == LC_BUILD_VERSION:
            plat, minos, sdk, _nt = struct.unpack_from("<IIII", data, p + 8)
            s.update(platform=PLATFORM.get(plat, str(plat)), minos=_ver(minos), sdk=_ver(sdk), version_cmd="LC_BUILD_VERSION")
        elif cmd in (LC_VERSION_MIN_MACOSX, LC_VERSION_MIN_IPHONEOS):
            v, sdk = struct.unpack_from("<II", data, p + 8)
            name = "LC_VERSION_MIN_MACOSX" if cmd == LC_VERSION_MIN_MACOSX else "LC_VERSION_MIN_IPHONEOS"
            s.update(minos=_ver(v), sdk=_ver(sdk), version_cmd=name)
        elif cmd == LC_SYMTAB:
            symoff, nsyms, _stroff, _strsize = struct.unpack_from("<IIII", data, p + 8)
            base = off + symoff
            s["oso"] = sum(1 for i in range(nsyms) if data[base + 16 * i + 4] == 0x66)
        p += cs
    return s


def parse(data):
    """Return {"fat": bool, "nfat": int, "slices": [slice dict...]}."""
    if struct.unpack_from(">I", data, 0)[0] == FAT_MAGIC:
        n = struct.unpack_from(">I", data, 4)[0]
        slices = []
        for i in range(n):
            _cpu, _sub, off, _size, _align = struct.unpack_from(">iiIII", data, 8 + 20 * i)
            slices.append(_thin(data, off))
        return {"fat": True, "nfat": n, "slices": slices}
    return {"fat": False, "nfat": 0, "slices": [_thin(data, 0)]}
