"""Independent single-flow routing with GRASS r.watershed (runs inside a GRASS session).

    grass85.bat --tmp-project EPSG:32643 --exec python grass_watershed.py DEM OUTPUT
"""

import sys

import grass.script as gs


def main():
    dem, output = sys.argv[1:3]
    gs.run_command("r.in.gdal", input=dem, output="dem", flags="o", quiet=True)
    gs.run_command("g.region", raster="dem")
    # -s: single flow direction. r.watershed uses least-cost search, without filling sinks.
    gs.run_command("r.watershed", elevation="dem", accumulation="accumulation",
                   flags="s", memory=2000, quiet=True)
    gs.run_command("r.out.gdal", input="accumulation", output=output, format="GTiff",
                   type="Float64", createopt="COMPRESS=DEFLATE", flags="c", quiet=True)
    print("GRASS", gs.version()["version"])


if __name__ == "__main__":
    main()
