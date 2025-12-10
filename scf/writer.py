# scf/writer.py
import struct
import zlib
import csv
from typing import List

MAGIC = b"SCF1.0\x00\x00"
VERSION = 1

# Type codes
TYPE_INT32 = 0x01
TYPE_FLOAT64 = 0x02
TYPE_STRING = 0x03

COMPRESSION_NONE = 0x00
COMPRESSION_ZLIB = 0x01


class SCFWriter:
    def __init__(self, csv_path: str, output_path: str):
        self.csv_path = csv_path
        self.output_path = output_path
        self.columns: List[List[str]] = []
        self.types: List[int] = []
        self.names: List[str] = []
        self.num_rows: int = 0
        # metadata we will fill per column
        self.col_meta = []  # list of dicts with keys: col_idx,type,compression,uncompressed_size,compressed_size,data_offset

    def write(self):
        # Step 1: Read CSV and load columns
        self._load_csv()

        # Step 2: Build schema blob
        schema_blob = self._build_schema_blob()
        schema_len = len(schema_blob)

        # Step 3: Open binary file for writing
        with open(self.output_path, "wb") as f:
            # ---- Write FIXED PREFIX (24 bytes) ----
            f.write(MAGIC)

        with open(self.output_path, "wb") as f:
            # ---- Write FIXED PREFIX (24 bytes) ----
            f.write(MAGIC)
            f.write(struct.pack("<B", VERSION))
            f.write(struct.pack("<B", 0))  # flags = 0
            f.write(struct.pack("<H", len(self.columns)))  # num_columns
            f.write(struct.pack("<Q", self.num_rows))      # num_rows
            f.write(struct.pack("<I", schema_len))         # schema_len

            # ---- Write Schema Blob ----
            f.write(schema_blob)

            # ---- Write Placeholder Metadata ----
            # 40 bytes * num_columns
            self.metadata_positions = []
            for _ in self.columns:
                pos = f.tell()
                self.metadata_positions.append(pos)
                f.write(b"\x00" * 40)  # placeholder

            # ---- Write Column Blocks ----
            self.col_meta = []
            for col_idx, (name, t, col_values) in enumerate(zip(self.names, self.types, self.columns)):
                # serialize uncompressed payload
                uncompressed = self._serialize_column_payload(t, col_values)
                uncompressed_size = len(uncompressed)

                # compress with zlib
                compressed = zlib.compress(uncompressed)
                compressed_size = len(compressed)

                # record offset before writing compressed bytes
                data_offset = f.tell()
                f.write(compressed)

                # store metadata
                meta = {
                    "col_idx": col_idx,
                    "type": t,
                    "compression": COMPRESSION_ZLIB,
                    "uncompressed_size": uncompressed_size,
                    "compressed_size": compressed_size,
                    "data_offset": data_offset,
                }
                self.col_meta.append(meta)
                print(f"Wrote column {col_idx} '{name}': uncompressed={uncompressed_size}, compressed={compressed_size}, offset={data_offset}")

            # ---- Patch metadata entries by seeking back ----
            for meta_pos, meta in zip(self.metadata_positions, self.col_meta):
                f.seek(meta_pos)
                # Pack fields according to spec:
                # col_idx (u16), reserved (u16 zeros), type (u8), compression (u8),
                # padding (u32 zeros), uncompressed_size (u64), compressed_size (u64), data_offset (u64)
                entry = b""
                entry += struct.pack("<H", meta["col_idx"])
                entry += struct.pack("<H", 0)  # reserved
                entry += struct.pack("<B", meta["type"])
                entry += struct.pack("<B", meta["compression"])
                entry += struct.pack("<I", 0)  # padding
                entry += struct.pack("<Q", meta["uncompressed_size"])
                entry += struct.pack("<Q", meta["compressed_size"])
                entry += struct.pack("<Q", meta["data_offset"])
                # entry currently 34 bytes; pad to 40 bytes
                entry += b"\x00" * (40 - len(entry))
                assert len(entry) == 40
                f.write(entry)

        print(f"Finished writing SCF file: {self.output_path}")

    def _serialize_column_payload(self, t: int, values: List[str]) -> bytes:
        """
        Serialize uncompressed payload for a column based on type.
        - INT32: sequence of <i
        - FLOAT64: sequence of <d
        - STRING: offsets (num_rows+1) of u64 + concatenated utf-8 bytes
        """
        if t == TYPE_INT32:
            parts = []
            for v in values:
                # values are strings from CSV and should be non-empty if type inferred correctly
                ival = int(v)
                parts.append(struct.pack("<i", ival))
            return b"".join(parts)

        elif t == TYPE_FLOAT64:
            parts = []
            for v in values:
                fval = float(v)
                parts.append(struct.pack("<d", fval))
            return b"".join(parts)

        elif t == TYPE_STRING:
            # build offsets and buffer
            buf_parts = []
            offsets = []
            pos = 0
            for v in values:
                offsets.append(pos)
                b = v.encode("utf-8")
                buf_parts.append(b)
                pos += len(b)
            offsets.append(pos)  # final
            # pack offsets as u64 little-endian
            off_bytes = b"".join(struct.pack("<Q", o) for o in offsets)
            buf = b"".join(buf_parts)
            return off_bytes + buf

        else:
            raise ValueError(f"Unsupported type: {t}")

    def _load_csv(self):
        # (Same as previous implementation)
        with open(self.csv_path, newline="", encoding="utf-8") as csvfile:
            reader = csv.reader(csvfile)
            try:
                header = next(reader)
            except StopIteration:
                raise ValueError("CSV is empty")

            self.names = [h.strip() for h in header]
            num_columns = len(self.names)

            # initialize empty columns
            self.columns = [[] for _ in range(num_columns)]
            row_count = 0

            for row in reader:
                # allow rows shorter than header by padding with empty strings
                if len(row) < num_columns:
                    row = row + [""] * (num_columns - len(row))
                # if row is longer, truncate extras
                row = row[:num_columns]
                for i, cell in enumerate(row):
                    self.columns[i].append(cell.strip())
                row_count += 1

            self.num_rows = row_count

            if self.num_rows == 0:
                self.types = [TYPE_STRING] * num_columns
                return

            # Infer types
            self.types = []
            for col_values in self.columns:
                t = self._infer_column_type(col_values)
                self.types.append(t)

            type_name = {TYPE_INT32: "INT32", TYPE_FLOAT64: "FLOAT64", TYPE_STRING: "STRING"}
            inferred = ", ".join(f"{n}:{type_name[t]}" for n, t in zip(self.names, self.types))
            print(f"Inferred types: {inferred}")

    @staticmethod
    def _infer_column_type(values: List[str]) -> int:
        for v in values:
            if v == "":
                return TYPE_STRING
        try:
            for v in values:
                ival = int(v, 10)
                if ival < -2**31 or ival >= 2**31:
                    raise ValueError("int out of 32-bit range")
            return TYPE_INT32
        except Exception:
            pass
        try:
            for v in values:
                float(v)
            return TYPE_FLOAT64
        except Exception:
            pass
        return TYPE_STRING

    def _build_schema_blob(self) -> bytes:
        parts = []
        for name, t in zip(self.names, self.types):
            name_bytes = name.encode("utf-8")
            name_len = len(name_bytes)
            parts.append(struct.pack("<H", name_len))
            parts.append(name_bytes)
            parts.append(struct.pack("<B", t))
        return b"".join(parts)


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 3:
        print("Usage: python scf/writer.py input.csv output.scf")
        sys.exit(1)
    writer = SCFWriter(sys.argv[1], sys.argv[2])
    writer.write()
