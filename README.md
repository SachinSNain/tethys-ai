# TETHYS-AI

TETHYS-AI is a GIS project for mapping relative urban flood susceptibility and supporting ward-level intervention planning in Bengaluru. The planned benchmark compares logistic regression, Random Forest, XGBoost, FT-Transformer and hydrology-aware U-Net on spatially separated development sites.

This repository contains the Day 1 pilot. It verifies the path from a dated flood report and map reference to a 30 m raster cell. The inventory records are provisional, and the May 2025 event is reserved for final evaluation.

- [Implementation plan](implementation.md)
- [Day 1 findings and reproduction steps](day1_readiness.md)
- [Source register](configs/sources.csv) and [draft inventory](data/interim/day1_evidence.json)

## Run the local preview

Use Python 3.12 from the project root.

```console
python -m pip install -r requirements.txt
python -m streamlit run app/day1_preview.py
```

The preview reads the checked-in [pilot results](runs/day1/pilot.json) and can open without cloud credentials. To regenerate the raster locally, use the exact public DEM and ward vector listed in the source register and the command in the Day 1 notes. The model smoke tests also require PyTorch. Install the build appropriate for your CPU or CUDA environment.

Pilot sources include Copernicus GLO-30 Public 2021, OpenStreetMap contributors under ODbL, and OpenCity ward data mirrored by bharatlas. Source links and terms are in the source register. [Copernicus DEM](https://registry.opendata.aws/copernicus-dem/) [OpenStreetMap attribution](https://www.openstreetmap.org/copyright) [Ward data](https://bharatlas.com/view/wards_bengaluru_gba)
