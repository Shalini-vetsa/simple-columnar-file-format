import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

#!/usr/bin/env python3
# cli/custom_to_csv.py
import click
import sys
from scf.reader import SCFReader, write_csv_from_columns

@click.command()
@click.argument("input_scf", type=click.Path(exists=True))
@click.argument("output_csv", type=click.Path(), required=False)
@click.argument("columns", nargs=-1)  # optional column names
def cli(input_scf, output_csv, columns):
    """Convert SCF -> CSV. Optionally pass column names to select."""
    r = SCFReader(input_scf)
    names, cols = r.read_columns(list(columns))
    if output_csv:
        with open(output_csv, "w", newline="", encoding="utf-8") as f:
            write_csv_from_columns(names, cols, f)
        click.echo(f"Wrote CSV: {output_csv}")
    else:
        write_csv_from_columns(names, cols, sys.stdout)

if __name__ == "__main__":
    cli()
