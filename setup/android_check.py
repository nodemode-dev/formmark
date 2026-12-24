"""Stops the Android build when a library in the APK asks for another one that neither the APK nor Android has. Such an APK
builds and installs, and then the engine cannot start on the device.

  python3 setup/android_check.py android/app/build/outputs/apk/release/app-release.apk

It reads what every library in the APK needs from the library itself: the ones Android installs (lib/arm64-v8a), the
Python runtime's (assets/chaquopy/bootstrap-native, stdlib-arm64-v8a.imy) and the packages' (requirements-*.imy). Exit 1
names each missing library and what needs it.
"""
import argparse
import io
import struct
import sys
import zipfile
from pathlib import Path

ABI = "arm64-v8a"
SYSTEM = frozenset("lib" + name + ".so" for name in (
    "aaudio", "amidi", "android", "binder_ndk", "c", "camera2ndk", "dl", "EGL", "GLESv1_CM", "GLESv2", "GLESv3", "icu",
    "jnigraphics", "log", "m", "mediandk", "nativehelper", "nativewindow", "neuralnetworks", "OpenMAXAL", "OpenSLES",
    "stdc++", "sync", "vulkan", "z"))
UNUSED = {"PIL/_imagingft.so": "FormMark draws no text through Pillow, so FreeType is left out"}
PT_LOAD, PT_DYNAMIC, DT_NEEDED, DT_STRTAB = 1, 2, 1, 5


def needed(data: bytes) -> list[str]:
    if data[:6] != b"\x7fELF\x02\x01":
        raise SystemExit("not a 64-bit little-endian library")
    table = struct.unpack_from("<Q", data, 32)[0]
    size, count = struct.unpack_from("<HH", data, 54)
    loads, dynamic = [], None
    for i in range(count):
        kind, _, offset, address, _, length = struct.unpack_from("<IIQQQQ", data, table + i * size)
        if kind == PT_LOAD:
            loads.append((address, offset, length))
        elif kind == PT_DYNAMIC:
            dynamic = (offset, length)
    if dynamic is None:
        return []
    entries = list(struct.iter_unpack("<qQ", data[dynamic[0]:dynamic[0] + dynamic[1]]))
    names = next(value for tag, value in entries if tag == DT_STRTAB)
    start = next(offset + names - address for address, offset, length in loads if address <= names < address + length)
    return [data[start + value:data.index(b"\0", start + value)].decode() for tag, value in entries if tag == DT_NEEDED]


def libraries(apk: Path) -> dict[str, list[str]]:
    found = {}
    with zipfile.ZipFile(apk) as app:
        for name in app.namelist():
            if name.startswith((f"lib/{ABI}/", f"assets/chaquopy/bootstrap-native/{ABI}/")) and name.endswith(".so"):
                found[name] = needed(app.read(name))
            elif name.startswith("assets/chaquopy/") and name.endswith(".imy"):
                with zipfile.ZipFile(io.BytesIO(app.read(name))) as inner:
                    found.update({item: needed(inner.read(item)) for item in inner.namelist() if item.endswith(".so")})
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("apk", type=Path)
    args = parser.parse_args()
    found = libraries(args.apk)
    carried = {Path(name).name for name in found if name.startswith((f"lib/{ABI}/", "chaquopy/lib/"))}
    missing: dict[str, list[str]] = {}
    for name, wants in found.items():
        for want in wants:
            if want not in SYSTEM and want not in carried and name not in UNUSED:
                missing.setdefault(want, []).append(name)
    for want, names in sorted(missing.items()):
        print(f"{want} is not in the APK, and {', '.join(sorted(names))} cannot load without it", file=sys.stderr)
    if missing:
        print("Add the package that carries it to backend/requirements_android.txt (Chaquopy publishes such libraries as chaquopy-*).",
              file=sys.stderr)
        return 1
    print(f"libraries: {len(found)} in the APK, and each has the libraries it needs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
