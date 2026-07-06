"""Convert optical generation JSON into a COMSOL interpolation table.

Input JSON shape:
{
  "x": [.. meters ..],
  "y": [.. meters ..],
  "z": [.. meters ..],
  "G": [[[.. generation rate ..]]]
}
"""

import argparse
import json
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from mcp_tools.comsol_bridge import convert_json_generation_file


def main():
    parser = argparse.ArgumentParser(
        description="Convert Lumerical optical generation data to COMSOL table text."
    )
    parser.add_argument("input_json", help="JSON file containing x, y, z, and G arrays")
    parser.add_argument("output_table", help="Output .txt/.csv table for COMSOL")
    parser.add_argument(
        "--coordinate-unit",
        choices=["m", "um", "nm"],
        default="um",
        help="Coordinate unit written to the output table",
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=1.0,
        help="Multiplier applied to generation values",
    )
    args = parser.parse_args()

    result = convert_json_generation_file(
        args.input_json,
        args.output_table,
        coordinate_unit=args.coordinate_unit,
        scale=args.scale,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
