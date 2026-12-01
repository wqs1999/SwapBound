"""紧凑存储按顺序排列的双比特交互。

Store ordered two-qubit interactions compactly.
"""

from array import array
from collections.abc import Sequence
import gzip
import hashlib
import sys


class Events(Sequence):
    """紧凑存储操作数对，读取时返回 Python 整数。

    Store operand pairs compactly and return Python integers when reading.
    """

    def __init__(self, flat=None):
        self.flat = array("I") if flat is None else flat
        if self.flat.itemsize != 4 or len(self.flat) % 2:
            raise ValueError("invalid uint32 pair buffer")

    def __len__(self):
        return len(self.flat) // 2

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [self[i] for i in range(*index.indices(len(self)))]
        if index < 0:
            index += len(self)
        if not 0 <= index < len(self):
            raise IndexError(index)
        return self.flat[2 * index], self.flat[2 * index + 1]

    def __iter__(self):
        it = iter(self.flat)
        return zip(it, it)

    def append(self, u, v):
        self.flat.extend((u, v))

    def save(self, path):
        if sys.byteorder != "little":
            raise RuntimeError("little-endian storage required")
        with open(path, "wb") as stream:
            with gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as out:
                out.write(memoryview(self.flat))

    @classmethod
    def load(cls, path):
        if sys.byteorder != "little":
            raise RuntimeError("little-endian storage required")
        flat = array("I")
        with gzip.open(path, "rb") as src:
            for chunk in iter(lambda: src.read(2**20), b""):
                flat.frombytes(chunk)
        return cls(flat)

    def sha256(self):
        return hashlib.sha256(memoryview(self.flat)).hexdigest()
