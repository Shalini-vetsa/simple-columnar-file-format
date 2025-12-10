# Simple Columnar File Format (SCF)

This project implements a custom columnar file format similar to Parquet/ORC.  
It includes a writer (CSV → SCF), a reader (SCF → CSV), selective column reading,  
compression using zlib, and a formal file format specification.

---

## Features
- Custom binary columnar file format
- Column-wise data blocks with zlib compression
- Supported types: INT32, FLOAT64, STRING
- Selective column reads (column pruning)
- CLI tools for CSV to SCF and SCF to CSV conversion
- Automated round-trip testing
- Simple performance benchmark comparing CSV vs SCF reads

---

## Directory Structure

scf/
spec.md – Full file format specification
writer.py – Writes CSV → SCF
reader.py – Reads SCF → Python (supports selective columns)

cli/
csv_to_custom.py – CSV → SCF
custom_to_csv.py – SCF → CSV

samples/
sample_small.csv – Example dataset

tests/
test_roundtrip.py – Round-trip correctness test

bench/
compare_csv_vs_scf.py – Benchmark script




## Setup
python -m venv venv
Windows: .\venv\Scripts\Activate.ps1
source venv/bin/activate

Install dependencies: pip install -r requirements.txt


## Usage

### Convert CSV → SCF
python cli/csv_to_custom.py samples/sample_small.csv samples/output.scf


### Convert SCF → CSV
python cli/custom_to_csv.py samples/output.scf samples/output.csv


### Read only selected columns
python cli/custom_to_csv.py samples/output.scf - name score


## Running Tests
pytest -q


## Benchmark
python bench/compare_csv_vs_scf.py

