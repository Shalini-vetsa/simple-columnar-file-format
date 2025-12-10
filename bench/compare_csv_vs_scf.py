import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# bench/compare_csv_vs_scf.py
import time
import csv
from scf.reader import SCFReader

def read_csv_column(path, col_name):
    start = time.time()
    values = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            values.append(row[col_name])
    end = time.time()
    return values, end - start

def read_scf_column(path, col_name):
    r = SCFReader(path)
    start = time.time()
    names, cols = r.read_columns([col_name])
    values = cols[0]
    end = time.time()
    return values, end - start

def main():
    csv_path = "samples/sample_small.csv"
    scf_path = "samples/sample_small.scf"
    column = "score"

    csv_vals, csv_time = read_csv_column(csv_path, column)
    scf_vals, scf_time = read_scf_column(scf_path, column)

    print("CSV parse time:", csv_time)
    print("SCF selective read time:", scf_time)
    print("Speedup:", csv_time / scf_time if scf_time > 0 else "∞")

    # sanity check: both outputs should match
    print("Values match?", csv_vals == [str(v) for v in scf_vals])

if __name__ == "__main__":
    main()
