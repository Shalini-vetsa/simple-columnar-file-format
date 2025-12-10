# tests/test_roundtrip.py
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
CLI = ROOT / "cli"

def run_cmd(cmd):
    p = subprocess.run(cmd, shell=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}")
    return p.stdout

def test_roundtrip_csv_to_scf_to_csv(tmp_path):
    src = SAMPLES / "sample_small.csv"
    scf = tmp_path / "sample_small.scf"
    out = tmp_path / "sample_small_roundtrip.csv"

    # Convert CSV -> SCF
    run_cmd([sys.executable, str(CLI / "csv_to_custom.py"), str(src), str(scf)])

    # Convert SCF -> CSV
    run_cmd([sys.executable, str(CLI / "custom_to_csv.py"), str(scf), str(out)])

    # Compare contents line-by-line (strip trailing whitespace)
    orig_lines = [l.rstrip() for l in src.read_text(encoding="utf-8").splitlines()]
    round_lines = [l.rstrip() for l in out.read_text(encoding="utf-8").splitlines()]

    assert orig_lines == round_lines, f"Round-trip mismatch:\nORIG:\n{orig_lines}\nROUND:\n{round_lines}"
