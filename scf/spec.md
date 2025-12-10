Simple Columnar File Format (SCF) — SPEC
Version: 1.0

Overview:
This document defines the binary layout for the Simple Columnar File (SCF) designed for educational purposes. SCF stores tabular data in a column-oriented layout where each column is stored as a contiguous block. Blocks are compressed with zlib, and the file header contains metadata enabling direct seeks to individual column blocks for efficient selective reads.

Endianness: Little-endian for all multi-byte integers and floats.

All offsets are byte offsets from the start of the file.

High-level file layout:
+-----------------+
| File Header     |
+-----------------+
| Column Block 1  |
+-----------------+
| Column Block 2  |
+-----------------+
| ...             |
+-----------------+
| Column Block N  |
+-----------------+
The header contains metadata about the schema, number of rows, and per-column metadata (offsets, sizes, types).

Supported Data Types (u8 type codes)
- 0x01 → INT32 (32-bit integer)
- 0x02 → FLOAT64 (double)
- 0x03 → STRING (UTF-8 variable length)

HEADER LAYOUT
The header contains:
1) Fixed prefix (24 bytes)
| Field       | Type    | Size                 | Description            |
| ----------- | ------- | -------------------- | ---------------------- |
| magic       | 8 bytes | ASCII `"SCF1.0\0\0"` | identifies file format |
| version     | u8      | 1                    | always 1               |
| flags       | u8      | 1                    | reserved (0)           |
| num_columns | u16     | 2                    | number of columns      |
| num_rows    | u64     | 8                    | total row count        |
| schema_len  | u32     | 4                    | bytes of schema blob   |

2) Schema Blob (variable-length)
For each column:
| Field    | Type  | Description       |
| -------- | ----- | ----------------- |
| name_len | u16   | length in bytes   |
| name     | bytes | UTF-8 column name |
| type     | u8    | type code         |
This lets readers reconstruct names and order.

3) Column Metadata Array (num_columns × 40 bytes)
Each entry is exactly 40 bytes (padding for future expansion).
| Field             | Type | Size |                      |
| ----------------- | ---- | ---- | -------------------- |
| col_idx           | u16  | 2    |                      |
| reserved          | u16  | 2    |                      |
| type              | u8   | 1    |                      |
| compression       | u8   | 1    | (0 = none, 1 = zlib) |
| padding           | u32  | 4    |                      |
| uncompressed_size | u64  | 8    |                      |
| compressed_size   | u64  | 8    |                      |
| data_offset       | u64  | 8    |                      |
Total: 34 bytes + 6 bytes padding = 40 bytes.

COLUMN BLOCK ENCODING:
INT32 Column (uncompressed payload):
Sequence of N × 4 bytes (<i little-endian int32).
FLOAT64 Column (uncompressed payload):
Sequence of N × 8 bytes (<d little-endian IEEE double).
STRING Column:
Two parts inside the uncompressed block:
1.Offsets array:
(num_rows + 1) × u64 entries
offsets[i] = position of start of string i
offsets[num_rows] = total UTF-8 bytes
2.Concatenated UTF-8 byte buffer:
All strings glued together.
This makes reconstructing each string trivial:
string[i] = buffer[ offsets[i] : offsets[i+1] ]

COMPRESSION:
compression field:
- 0x00 → no compression
- 0x01 → zlib compression

Writer must store:
- uncompressed_size
- compressed_size
- data_offset

Reader uses these to seek directly and decompress only needed columns.

FOOTER:
Not used in v1.0

WRITER LOGIC (High-Level)
1.Parse CSV → build column arrays (one list per column).
2.Infer types or accept given types.
3.Build schema blob.
4.Write header prefix.
5.Write schema blob.
6.Write placeholder metadata (num_columns × 40 bytes).
7.For each column:
    -serialize uncompressed payload
    -compress using zlib
    -record offset, sizes
    -write compressed block
8.Seek back and patch metadata entries.

READER LOGIC (High-Level)
1.Read prefix.
2.Read schema blob.
3.Read metadata array.
4.For each requested column:
    -seek to offset
    -read compressed bytes
    -decompress
    -parse into Python list according to type

This enables column pruning (reading only selected columns).

VALIDATION RULES
Reader should check:
    -Magic matches "SCF1.0\0\0"
    -num_columns > 0
    -schema_len is reasonable
    -Offsets + sizes do not exceed file size
    -STRING offsets are monotonically increasing

FUTURE EXTENSIONS:
    -Column indexes
    -Null bitmaps
    -Checksums
    -Bloom filters
