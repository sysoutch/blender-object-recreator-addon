"""Encode numeric arrays (vertex positions, UVs, weights...) as source code.

Compact mode packs the raw little-endian bytes, compresses them with zlib and
writes them as base85 text (``_A("f", "...")``), which keeps large meshes
small and exact. Readable mode writes plain Python lists. Packed mode keeps
the raw bytes in :attr:`ArrayCodec.blobs` (``_A("f", 3)``): the generator
compresses them together with the build code, which compresses far better
than compressing each array on its own.
"""

import array
import base64
import sys
import zlib

from .options import ENCODING_COMPACT, ENCODING_PACKED, ENCODING_READABLE

# Arrays shorter than this are always written as plain lists: packing tiny
# arrays makes the script harder to read and is not smaller.
MIN_PACKED_LENGTH = 24
# Characters per line of packed base85 text.
PACKED_LINE_WIDTH = 96
ZLIB_LEVEL = 9


class ArrayCodec:
    def __init__(self, formatter, encoding=ENCODING_COMPACT):
        self.formatter = formatter
        self.compact = encoding != ENCODING_READABLE
        self.raw = encoding == ENCODING_PACKED
        self.blobs = []  # raw array bytes of the Packed format

    def encode(self, values, typecode, indent=""):
        """Return source code that evaluates to a flat sequence of ``values``.

        ``typecode`` follows :mod:`array`: ``f`` float32, ``i`` int32,
        ``b`` int8 (used for booleans).
        """
        if not isinstance(values, array.array) or values.typecode != typecode:
            values = array.array(typecode, values)
        if not self.compact or len(values) < MIN_PACKED_LENGTH:
            return self.formatter.flat_list(values, typecode, indent)
        if sys.byteorder != "little":
            values = array.array(typecode, values)
            values.byteswap()
        if self.raw:
            self.blobs.append(values.tobytes())
            return '_A("%s", %d)' % (typecode, len(self.blobs) - 1)
        packed = base64.b85encode(zlib.compress(values.tobytes(), ZLIB_LEVEL)).decode("ascii")
        return '_A("%s", %s)' % (typecode, wrap_string(packed, indent))

    def blob(self, data, indent=""):
        """Encode raw bytes (embedded images, fonts)."""
        packed = base64.b85encode(zlib.compress(bytes(data), ZLIB_LEVEL)).decode("ascii")
        return wrap_string(packed, indent)


def wrap_string(text, indent):
    if len(text) <= PACKED_LINE_WIDTH:
        return '"%s"' % text
    inner = indent + "    "
    chunks = [text[i:i + PACKED_LINE_WIDTH] for i in range(0, len(text), PACKED_LINE_WIDTH)]
    return "(\n" + "\n".join('%s"%s"' % (inner, chunk) for chunk in chunks) + "\n" + indent + ")"
