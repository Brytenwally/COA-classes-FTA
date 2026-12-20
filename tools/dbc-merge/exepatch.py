"""Write a copy of the FTA client's Wow.exe that can pick a random class among more than 10.

Usage: python exepatch.py WOW_EXE OUT_EXE

When the character creation screen opens (ResetCharCustomize) and when a race is picked, Wow.exe
calls a function at 0x4E0F50 that copies the classes allowed for the race into a 10-slot array on
the stack, [ebp-0x28], with no limit check, and returns one at random. With the CoA classes every
race has up to 31 classes, so the copy runs past the array, over the saved frame pointer and the
return address, and the client crashes (EIP 0x0000000D in the crash report).

The patch makes the function's stack frame 0x7C bytes and moves the array to [ebp-0x7C]: 31 slots.
That is the most an 8-bit "sub esp" can give without moving code, and it is enough for classes
1 to 32 without the Hero class (10). Adding a 32nd class (Hero) would need a bigger change.

The tool checks the SHA-1 of the input (the FTA client's Wow.exe, build 12340) and every original
byte before it writes anything, and never changes the input file.
"""
import hashlib
import struct
import sys

EXPECTED_SHA1 = "6c4ddbcb61d044882340e36234d1f040756be8f1"

# (virtual address, original bytes, new bytes, what it is)
EDITS = [
    (0x4E0F53, bytes.fromhex("83ec28"), bytes.fromhex("83ec7c"), "sub esp, 0x28 -> sub esp, 0x7c"),
    (0x4E0F8B, bytes.fromhex("894cb5d8"), bytes.fromhex("894cb584"),
     "mov [ebp+esi*4-0x28], ecx -> [ebp+esi*4-0x7c]"),
    (0x4E0FA0, bytes.fromhex("8b4485d8"), bytes.fromhex("8b448584"),
     "mov eax, [ebp+eax*4-0x28] -> [ebp+eax*4-0x7c] (no class)"),
    (0x4E0FC0, bytes.fromhex("8b4485d8"), bytes.fromhex("8b448584"),
     "mov eax, [ebp+eax*4-0x28] -> [ebp+eax*4-0x7c] (random class)"),
]


def file_offset(data, address):
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    sections = struct.unpack_from("<H", data, pe + 6)[0]
    optional = struct.unpack_from("<H", data, pe + 20)[0]
    base = struct.unpack_from("<I", data, pe + 24 + 28)[0]
    for i in range(sections):
        o = pe + 24 + optional + i * 40
        _, va, raw_size, raw_ptr = struct.unpack_from("<IIII", data, o + 8)
        if base + va <= address < base + va + raw_size:
            return raw_ptr + address - base - va
    sys.exit("address %#x is in no section" % address)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    source, target = sys.argv[1:3]
    if source == target:
        sys.exit("write to a new file, not over the input")
    data = bytearray(open(source, "rb").read())
    digest = hashlib.sha1(data).hexdigest()
    if digest != EXPECTED_SHA1:
        sys.exit("unexpected Wow.exe (sha1 %s, expected %s); not patched" % (digest, EXPECTED_SHA1))
    for address, old, new, what in EDITS:
        o = file_offset(data, address)
        if bytes(data[o:o + len(old)]) != old:
            sys.exit("bytes at %#x are %s, expected %s; not patched"
                     % (address, data[o:o + len(old)].hex(), old.hex()))
    for address, old, new, what in EDITS:
        o = file_offset(data, address)
        data[o:o + len(new)] = new
        print("%#x: %s" % (address, what))
    with open(target, "wb") as fh:
        fh.write(data)
    print("wrote %s, sha1 %s" % (target, hashlib.sha1(data).hexdigest()))


if __name__ == "__main__":
    main()
