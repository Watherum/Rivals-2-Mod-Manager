"""Reads the file list of an Unreal .pak (its index only: nothing is unpacked, so it is fast even for big paks).
   list_pak(path) -> {"mount": "../../../", "files": {"Rivals2/Content/....uasset": fingerprint, ...}, "version": 11}
   fingerprint = sizes + SHA-1 of the stored file as hex (equal fingerprints = the same file content), or None when it cannot be read.
   Raises PakError when the list cannot be read (not a pak, encrypted index, no directory index)."""
import struct, os, zlib
MAGIC = 0x5A6F12E1
class PakError(Exception): pass

class _R:
    def __init__(self, b): self.b = b; self.p = 0
    def take(self, n):
        if n < 0 or self.p + n > len(self.b): raise PakError("the pak's index is cut short")
        v = self.b[self.p:self.p + n]; self.p += n; return v
    def u32(self): return struct.unpack("<I", self.take(4))[0]
    def i32(self): return struct.unpack("<i", self.take(4))[0]
    def u64(self): return struct.unpack("<Q", self.take(8))[0]
    def fstr(self):
        n = self.i32()
        if n == 0: return ""
        if n < 0: return self.take(-n * 2).decode("utf-16-le", "replace").rstrip("\0")
        if n > 4096: raise PakError("the pak's index is damaged")
        return self.take(n).decode("utf-8", "replace").rstrip("\0")

def _footer(f, size):
    """(version, index offset, index size, index encrypted) - the footer's length depends on the version, so the magic number is searched for"""
    n = min(size, 512); f.seek(size - n); tail = f.read(n)
    at = tail.rfind(struct.pack("<I", MAGIC))
    while at >= 0:
        if at + 24 <= len(tail):
            version, off, isz = struct.unpack("<IQQ", tail[at + 4:at + 24])
            if 1 <= version <= 12 and off + isz <= size and isz > 0:
                return version, off, isz, (version >= 4 and at >= 1 and tail[at - 1] == 1)
        at = tail.rfind(struct.pack("<I", MAGIC), 0, at)
    raise PakError("not an Unreal pak file")

def _legacy_entry(r, version):
    start = r.p
    r.take(24)                                              # offset, size, uncompressed size
    method = r.u32() if version >= 8 else r.i32()
    if version <= 1: r.take(8)
    r.take(20)
    fp = (r.b[start + 8:start + 28] + r.b[r.p - 20:r.p]).hex()
    if version >= 3:
        if method != 0: r.take(16 * r.u32())
        r.take(5)                                           # encrypted flag, block size
    return fp

def _record_fp(f, enc, at, size):
    """fingerprint of one file of a version 10+ pak: its record in the pak's body starts with offset, sizes, method, SHA-1"""
    if at < 0 or at + 8 > len(enc): return None
    flags = struct.unpack_from("<I", enc, at)[0]; p = at + 4
    if flags & 0x3f == 0x3f: p += 4
    if flags >> 31: off = struct.unpack_from("<I", enc, p)[0]
    else:
        if p + 8 > len(enc): return None
        off = struct.unpack_from("<Q", enc, p)[0]
    if off + 48 > size: return None
    f.seek(off + 8); return f.read(40).hex(), off

def list_pak(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        version, off, isz, encrypted = _footer(f, size)
        if encrypted: raise PakError("the pak's index is encrypted")
        f.seek(off); r = _R(f.read(isz))
        mount = r.fstr(); count = r.i32(); files = {}; where = {}
        if version >= 10:
            r.u64()                                         # path hash seed
            if r.u32(): r.take(36)                          # path hash index: offset, size, hash
            if not r.u32(): raise PakError("the pak has no file name list")
            doff, dsz = r.u64(), r.u64()
            if doff + dsz > size: raise PakError("the pak's index is damaged")
            r.take(20); enc = r.take(r.u32())
            f.seek(doff); d = _R(f.read(dsz))
            for _ in range(d.u32()):
                folder = d.fstr()
                for _ in range(d.u32()):
                    name = d.fstr(); at = d.i32()
                    got = _record_fp(f, enc, at, size); n = (folder.lstrip("/") if folder != "/" else "") + name
                    files[n] = got and got[0]
                    if got: where[n] = got[1]
        else:
            for _ in range(count):
                name = r.fstr().lstrip("/"); where[name] = struct.unpack_from("<Q", r.b, r.p)[0]; files[name] = _legacy_entry(r, version)
    return {"mount": mount, "files": files, "version": version, "where": where}

def read_file(path, at, version, limit=64 << 20):
    """the content of one file of a pak, given its record's place (list_pak's "where"). None when it cannot be unpacked here
       (encrypted, a compression other than zlib, bigger than `limit`, damaged)."""
    try:
        with open(path, "rb") as f:
            f.seek(at); h = f.read(28 + (8 if version <= 1 else 0) + 20)
            csize, usize, method = struct.unpack_from("<QQI", h, 8)
            if usize > limit or csize > limit: return None
            blocks = []
            if version >= 3:
                if method != 0:
                    n = struct.unpack("<I", f.read(4))[0]
                    if n > 65536: return None
                    blocks = [struct.unpack("<QQ", f.read(16)) for _ in range(n)]
                if f.read(1) != b"\0": return None          # encrypted
                f.read(4)
            if method == 0: d = f.read(usize)
            else:
                d = b""
                for s, e in blocks:
                    f.seek((at if version >= 5 else 0) + s); d += zlib.decompress(f.read(e - s))
            return d if len(d) == usize else None
    except (OSError, struct.error, zlib.error, ValueError, MemoryError): return None

def game_path(mount, name):
    """a pak entry as a path from the game's root folder, however the pak's mount point was written"""
    parts = []
    for s in (mount.replace("\\", "/") + "/" + name).split("/"):
        if s in ("", ".", ".."): continue
        parts.append(s)
    return "/".join(parts)

if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        try:
            d = list_pak(p); print("%s  v%d  mount %s  %d files" % (os.path.basename(p), d["version"], d["mount"], len(d["files"])))
            for n in sorted(d["files"])[:int(os.environ.get("N", "5"))]: print("   ", game_path(d["mount"], n), d["files"][n])
        except PakError as e: print(os.path.basename(p), "ERROR", e)
