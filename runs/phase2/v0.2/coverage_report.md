# v0.2 coverage of reviewed sites

Stack `phase2-stack-v0.2.0`, bands: elevation, slope, tpi_90m, tpi_300m, ndvi, ndbi, mndwi, built_up, water_distance.
Windows are the 64-cell owning windows of every cell touched by each point's uncertainty circle. Valid means every retained predictor is present. It does not mean that a band is accurate there.

| Evidence ID | Point row, col | Uncertainty cells valid | Window origin row, col | Inside stack | Valid input cells | Valid core cells |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| panathur-2022-09-07 | 519, 555 | 8/8 | 480, 512 | 4096/4096 | 4088/4096 | 1024/1024 |
| kalyan-underbridge-2022-09-05 | 196, 319 | 13/13 | 160, 288 | 4096/4096 | 4096/4096 | 1024/1024 |
| kr-circle-2023-05-21 | 377, 119 | 8/8 | 352, 96 | 4096/4096 | 4096/4096 | 1024/1024 |
| lingarajapuram-2023-11-06 | 256, 245 | 8/8 | 224, 224 | 4096/4096 | 4096/4096 | 1024/1024 |
| panathur-2024-10-15 | 519, 555 | 9/9 | 480, 512 | 4096/4096 | 4088/4096 | 1024/1024 |
| panathur-2024-10-21 | 519, 555 | 9/9 | 480, 512 | 4096/4096 | 4088/4096 | 1024/1024 |
| thindlu-underpass-2024-10-21 | 60, 68 | 13/13 | 32, 32 | 4096/4096 | 4096/4096 | 1024/1024 |
| lowry-2024-10-15 | 281, 457 | 8/8 | 256, 416 | 4096/4096 | 4096/4096 | 1024/1024 |

Sites with every required window inside the stack: 6/6. Sites with every required window fully valid: 5/6. Distinct required windows: 6.
