# scf/reader.py
import struct
import zlib
import csv
import sys
from typing import List, Dict, Any, Tuple

MAGIC = b"SCF1.0\x00\x00"
VERSION_SUPPORTED = 1

TYPE_INT32 = 0x01
TYPE_FLOAT64 = 0x02
TYPE_STRING = 0x03

COMPRESSION_NONE = 0x00
COMPRESSION_ZLIB = 0x01


class SCFReader:
    def __init__(self, path: str):
        self.path = path
        self.num_columns = 0
        self.num_rows = 0
        self.schema_len = 0
        self.names: List[str] = []
        self.types: List[int] = []
        self.col_meta: List[Dict[str, Any]] = []
        # open file on demand in methods

    def _read_prefix_and_schema(self, f) -> None:
        # Read fixed prefix
        prefix = f.read(8 + 1 + 1 + 2 + 8 + 4)
        if len(prefix) < 24:
            raise ValueError("File too small to contain prefix")
        magic = prefix[:8]
        if magic != MAGIC:
            raise ValueError(f"Bad magic: {magic!r}")
        version = prefix[8]
        if version != VERSION_SUPPORTED:
            raise ValueError(f"Unsupported version: {version}")
        # flags = prefix[9]
        num_columns = struct.unpack("<H", prefix[10:12])[0]
        num_rows = struct.unpack("<Q", prefix[12:20])[0]
        schema_len = struct.unpack("<I", prefix[20:24])[0]

        self.num_columns = num_columns
        self.num_rows = num_rows
        self.schema_len = schema_len

        # read schema blob
        schema_blob = f.read(schema_len)
        if len(schema_blob) < schema_len:
            raise ValueError("Unexpected EOF while reading schema blob")

        # parse schema blob
        idx = 0
        names = []
        types = []
        for _ in range(num_columns):
            if idx + 2 > len(schema_blob):
                raise ValueError("Invalid schema blob: truncated name_len")
            name_len = struct.unpack_from("<H", schema_blob, idx)[0]
            idx += 2
            if idx + name_len > len(schema_blob):
                raise ValueError("Invalid schema blob: truncated name")
            name = schema_blob[idx: idx + name_len].decode("utf-8")
            idx += name_len
            if idx + 1 > len(schema_blob):
                raise ValueError("Invalid schema blob: missing type")
            t = schema_blob[idx]
            idx += 1
            names.append(name)
            types.append(t)

        self.names = names
        self.types = types

    def _read_metadata_array(self, f) -> None:
        # Each metadata entry is 40 bytes
        self.col_meta = []
        for i in range(self.num_columns):
            entry_bytes = f.read(40)
            if len(entry_bytes) < 40:
                raise ValueError("Unexpected EOF while reading metadata array")
            # unpack according to spec:
            col_idx = struct.unpack_from("<H", entry_bytes, 0)[0]
            # reserved = struct.unpack_from("<H", entry_bytes, 2)[0]
            t = entry_bytes[4]
            compression = entry_bytes[5]
            # padding (4 bytes) at 6..9
            uncompressed_size = struct.unpack_from("<Q", entry_bytes, 10)[0]
            compressed_size = struct.unpack_from("<Q", entry_bytes, 18)[0]
            data_offset = struct.unpack_from("<Q", entry_bytes, 26)[0]
            meta = {
                "col_idx": col_idx,
                "type": t,
                "compression": compression,
                "uncompressed_size": uncompressed_size,
                "compressed_size": compressed_size,
                "data_offset": data_offset,
            }
            self.col_meta.append(meta)

    def _ensure_loaded(self):
        # load header/schema/meta if not loaded
        if self.names:
            return
        with open(self.path, "rb") as f:
            self._read_prefix_and_schema(f)
            self._read_metadata_array(f)

    def _read_single_column(self, f, meta) -> List[Any]:
        """
        Given an open file at arbitrary position and a column meta dict,
        read, decompress (if needed) and decode the uncompressed payload into Python values.
        Returns a list of length num_rows.
        """
        data_offset = meta["data_offset"]
        compressed_size = meta["compressed_size"]
        uncompressed_size = meta["uncompressed_size"]
        compression = meta["compression"]
        t = meta["type"]

        f.seek(data_offset)
        comp_bytes = f.read(compressed_size)
        if len(comp_bytes) < compressed_size:
            raise ValueError("Unexpected EOF while reading compressed column bytes")

        if compression == COMPRESSION_ZLIB:
            uncompressed = zlib.decompress(comp_bytes)
        elif compression == COMPRESSION_NONE:
            uncompressed = comp_bytes
        else:
            raise ValueError(f"Unsupported compression: {compression}")

        if len(uncompressed) != uncompressed_size:
            # not fatal but suspicious
            # raise ValueError(f"Uncompressed size mismatch: expected {uncompressed_size}, got {len(uncompressed)}")
            pass

        # decode by type
        if t == TYPE_INT32:
            # each entry 4 bytes
            expected = self.num_rows * 4
            if len(uncompressed) < expected:
                raise ValueError("INT32 column payload too short")
            fmt = "<{}i".format(self.num_rows)
            vals = list(struct.unpack(fmt, uncompressed[: expected]))
            return vals

        elif t == TYPE_FLOAT64:
            expected = self.num_rows * 8
            if len(uncompressed) < expected:
                raise ValueError("FLOAT64 column payload too short")
            fmt = "<{}d".format(self.num_rows)
            vals = list(struct.unpack(fmt, uncompressed[: expected]))
            return vals

        elif t == TYPE_STRING:
            # offsets: (num_rows + 1) * 8 bytes
            off_count = self.num_rows + 1
            off_bytes_len = off_count * 8
            if len(uncompressed) < off_bytes_len:
                raise ValueError("STRING column payload too short for offsets array")
            offsets = [struct.unpack_from("<Q", uncompressed, i * 8)[0] for i in range(off_count)]
            string_buf = uncompressed[off_bytes_len:]
            # offsets are relative to start of string_buf
            vals = []
            for i in range(self.num_rows):
                start = offsets[i]
                end = offsets[i + 1]
                if end > len(string_buf) or start > end:
                    raise ValueError("Invalid string offsets")
                vals.append(string_buf[start:end].decode("utf-8"))
            return vals

        else:
            raise ValueError(f"Unknown column type: {t}")

    def read_columns(self, col_names: List[str]) -> Tuple[List[str], List[List[Any]]]:
        """
        Read only the requested columns by name.
        Returns (selected_names, list_of_columns) where each column is a list of length num_rows.
        """
        self._ensure_loaded()
        # map requested names to indices
        if not col_names:
            # return all
            indices = list(range(self.num_columns))
            selected_names = self.names
        else:
            indices = []
            selected_names = []
            for name in col_names:
                if name not in self.names:
                    raise ValueError(f"Column not found: {name}")
                i = self.names.index(name)
                indices.append(i)
                selected_names.append(name)

        results = []
        with open(self.path, "rb") as f:
            for i in indices:
                meta = self.col_meta[i]
                col_vals = self._read_single_column(f, meta)
                results.append(col_vals)
        return selected_names, results

    def read_all(self) -> Tuple[List[str], List[List[Any]]]:
        """Read all columns and return (names, columns_as_lists)"""
        return self.read_columns([])


def write_csv_from_columns(names: List[str], cols: List[List[Any]], out_file):
    """
    Given column-major data, write a CSV to stdout or file-like object.
    """
    num_rows = 0
    if cols:
        num_rows = len(cols[0])
    w = csv.writer(out_file)
    w.writerow(names)
    for r in range(num_rows):
        row = []
        for c in cols:
            row.append(c[r])
        w.writerow(row)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scf/reader.py input.scf [col1 col2 ...]")
        sys.exit(1)
    path = sys.argv[1]
    cols_req = sys.argv[2:]
    r = SCFReader(path)
    try:
        names, cols = r.read_columns(cols_req)
    except Exception as e:
        print("Error:", e)
        sys.exit(1)

    # Write CSV to stdout
    write_csv_from_columns(names, cols, sys.stdout)
