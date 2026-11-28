"""Read-only QGIS audit: open each delivered project in place and from a copied folder.

Run with QGIS 3.44's python-qgis-ltr.bat (QT_QPA_PLATFORM=offscreen):
    python-qgis-ltr.bat qgis_project_audit.py <output.json> <scratch_dir> <project.qgz> [...]
Nothing in the delivered folders is written: copies are opened from <scratch_dir>.
"""

import json
import os
import shutil
import sys
import zipfile
from pathlib import Path

from qgis.core import Qgis, QgsApplication, QgsProject


def project_text(path):
    with zipfile.ZipFile(path) as archive:
        return archive.read(next(n for n in archive.namelist() if n.endswith(".qgs"))).decode("utf-8")


def open_project(path):
    project = QgsProject()
    ok = project.read(str(path))
    layers = list(project.mapLayers().values())
    return ok, [{"name": l.name(), "valid": l.isValid(), "source": l.source(), "crs": l.crs().authid()}
                for l in layers]


def main():
    output, scratch, projects = Path(sys.argv[1]), Path(sys.argv[2]), [Path(p) for p in sys.argv[3:]]
    app = QgsApplication([], False)
    app.initQgis()
    results = {"qgis_version": Qgis.version(), "projects": []}
    for path in projects:
        folder = path.parent
        text = project_text(path)
        entry = {"project": str(path), "absolute_reference_to_own_folder": str(folder).replace("\\", "/") in text
                 or str(folder) in text}
        ok, layers = open_project(path)
        entry.update(opened_in_place=ok, layers_in_place=len(layers),
                     invalid_in_place=[l["name"] for l in layers if not l["valid"]])
        copy = scratch / f"copy_{folder.name}_{path.stem}"
        shutil.rmtree(copy, ignore_errors=True)
        shutil.copytree(folder, copy, ignore=shutil.ignore_patterns("*.aux.xml", "chips", "review_maps", "diagnostics"))
        ok_copy, layers_copy = open_project(copy / path.name)
        entry.update(opened_from_copy=ok_copy, layers_from_copy=len(layers_copy),
                     invalid_from_copy=[l["name"] for l in layers_copy if not l["valid"]],
                     copy_layers_read_from_copy=all(str(copy).replace("\\", "/").lower() in l["source"].replace("\\", "/").lower()
                                                    for l in layers_copy if l["valid"]),
                     crs=sorted({l["crs"] for l in layers_copy}))
        results["projects"].append(entry)
        shutil.rmtree(copy, ignore_errors=True)
    output.write_text(json.dumps(results, indent=1), encoding="utf-8")
    print(json.dumps(results, indent=1))
    sys.stdout.flush()
    os._exit(0)


main()
