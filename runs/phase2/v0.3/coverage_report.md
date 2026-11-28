# v0.3 coverage of reviewed sites

Stack `phase2-stack-v0.3.0`, bands: elevation, slope, tpi_90m, tpi_300m, ndvi, ndbi, mndwi, built_up, water_distance.
Windows are the 64-cell owning windows of every cell touched by each point's uncertainty circle. Valid means every retained predictor is present. It does not mean that a band is accurate there.

| Evidence ID | Point row, col | Uncertainty cells valid | Window origin row, col | Inside stack | Valid input cells | Valid core cells |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| panathur-2022-09-07 | 823, 955 | 8/8 | 784, 912 | 4096/4096 | 4088/4096 | 1024/1024 |
| kalyan-underbridge-2022-09-05 | 500, 719 | 13/13 | 464, 688 | 4096/4096 | 4096/4096 | 1024/1024 |
| kr-circle-2023-05-21 | 681, 519 | 8/8 | 656, 496 | 4096/4096 | 4096/4096 | 1024/1024 |
| lingarajapuram-2023-11-06 | 560, 645 | 8/8 | 528, 624 | 4096/4096 | 4096/4096 | 1024/1024 |
| panathur-2024-10-15 | 823, 955 | 9/9 | 784, 912 | 4096/4096 | 4088/4096 | 1024/1024 |
| panathur-2024-10-21 | 823, 955 | 9/9 | 784, 912 | 4096/4096 | 4088/4096 | 1024/1024 |
| thindlu-underpass-2024-10-21 | 364, 468 | 13/13 | 336, 432 | 4096/4096 | 4096/4096 | 1024/1024 |
| lowry-2024-10-15 | 585, 857 | 8/8 | 560, 816 | 4096/4096 | 4096/4096 | 1024/1024 |

Sites with every required window inside the stack: 6/6. Sites with every required window fully valid: 5/6. Distinct required windows: 6.
