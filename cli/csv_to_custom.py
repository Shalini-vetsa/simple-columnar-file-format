import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

#!/usr/bin/env python3
# cli/csv_to_custom.py
import click
from scf.writer import SCFWriter

@click.command()
@click.argument("input_csv", type=click.Path(exists=True))
@click.argument("output_scf", type=click.Path())
def cli(input_csv, output_scf):
    """Convert CSV -> SCF"""
    w = SCFWriter(input_csv, output_scf)
    w.write()
    click.echo(f"Wrote SCF: {output_scf}")

if __name__ == "__main__":
    cli()
