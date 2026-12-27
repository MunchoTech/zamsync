# ZamSync results

> **Synthetic data.** These numbers come from generated traces and assumed costs (see `ASSUMPTION` comments in the code). They show the test bench works; they are not findings about Zambian networks until you rerun on your own traces.

Medians over 5 seeds of 14 days each, two phones, one server.

- **Cost**: data cost per 1,000 field writes, in the configured currency.
- **At risk**: field-hours per 1,000 writes that existed only on a phone (lower is safer). The range is the middle half of the runs.
- **Wait**: minutes from a change to the server holding it (median / 95th percentile).
- **Battery**: estimated radio charge per phone per day, in mAh (assumed current draw).
- **Lost**: field updates the final server copy is missing compared with field-level last-writer-wins.
- **Best trade-off**: no other design is both cheaper and safer on this trace.

## urban

| Method | When | Cost | At risk (range) | Wait med / p95 | Failed % | MB | Battery | Lost | Converged | Best trade-off |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| Delta sync | On connect | 0.011 | 8.5 (8-9) | 0.5 / 1.0 | 0.2 | 8.2 | 20.6 | 0 | yes | yes |
| Batch upload | On connect | 0.013 | 8.5 (8-9) | 0.5 / 1.0 | 0.2 | 8.9 | 20.6 | 1 | yes |  |
| Digest sync | On connect | 0.023 | 9.0 (8-9) | 0.5 / 1.0 | 0.5 | 16.3 | 21.4 | 0 | yes |  |
| Full-state sync | On connect | 0.994 | 9.3 (9-9) | 0.5 / 1.0 | 0.5 | 704.2 | 24.7 | 0 | yes |  |
| Delta sync | Forecast | 0.006 | 214.1 (211-216) | 10.2 / 30.7 | 0.4 | 3.9 | 9.2 | 0 | yes | yes |
| Batch upload | Forecast | 0.007 | 214.1 (211-216) | 10.1 / 30.7 | 0.4 | 4.7 | 9.2 | 4 | yes |  |
| Digest sync | Forecast | 0.014 | 214.2 (212-217) | 10.2 / 30.7 | 0.9 | 9.9 | 9.6 | 0 | yes |  |
| Full-state sync | Forecast | 0.429 | 214.4 (212-217) | 10.2 / 30.7 | 1.2 | 309.8 | 11.1 | 0 | yes |  |
| Delta sync | Every 30 min | 0.012 | 260.1 (256-263) | 15.8 / 28.5 | 0.4 | 8.7 | 22.3 | 0 | yes |  |
| Batch upload | Every 30 min | 0.013 | 260.1 (256-263) | 15.7 / 28.5 | 0.4 | 9.4 | 22.3 | 3 | yes |  |
| Digest sync | Every 30 min | 0.021 | 260.2 (256-265) | 16.0 / 28.8 | 0.4 | 15.0 | 22.6 | 0 | yes |  |
| Full-state sync | Every 30 min | 1.091 | 260.4 (256-265) | 16.0 / 28.8 | 0.6 | 776.2 | 26.8 | 0 | yes |  |

## periurban

| Method | When | Cost | At risk (range) | Wait med / p95 | Failed % | MB | Battery | Lost | Converged | Best trade-off |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| Delta sync | On connect | 0.011 | 17.6 (17-18) | 0.5 / 3.6 | 3.6 | 8.2 | 24.5 | 0 | yes | yes |
| Batch upload | On connect | 0.013 | 17.6 (17-18) | 0.5 / 3.6 | 3.6 | 9.0 | 24.6 | 1 | yes |  |
| Digest sync | On connect | 0.023 | 28.3 (28-29) | 0.6 / 9.4 | 7.3 | 16.4 | 28.7 | 0 | yes |  |
| Full-state sync | On connect | 0.976 | 32.0 (32-32) | 0.6 / 10.9 | 9.0 | 695.0 | 44.7 | 0 | yes |  |
| Delta sync | Forecast | 0.006 | 218.3 (218-226) | 10.4 / 30.8 | 3.9 | 4.0 | 11.1 | 0 | yes | yes |
| Batch upload | Forecast | 0.007 | 218.3 (218-226) | 10.4 / 30.8 | 3.9 | 4.8 | 11.1 | 4 | yes |  |
| Digest sync | Forecast | 0.014 | 227.6 (227-236) | 10.8 / 30.9 | 11.2 | 10.2 | 15.3 | 0 | yes |  |
| Full-state sync | Forecast | 0.437 | 237.5 (232-240) | 11.4 / 31.0 | 13.8 | 314.2 | 22.8 | 0 | yes |  |
| Delta sync | Every 30 min | 0.012 | 253.5 (253-264) | 15.2 / 29.4 | 3.3 | 8.6 | 25.3 | 0 | yes |  |
| Batch upload | Every 30 min | 0.013 | 253.5 (253-264) | 15.2 / 29.4 | 3.3 | 9.3 | 25.4 | 3 | yes |  |
| Digest sync | Every 30 min | 0.021 | 278.1 (271-283) | 15.7 / 34.2 | 4.1 | 14.9 | 26.6 | 0 | yes |  |
| Full-state sync | Every 30 min | 1.042 | 280.8 (275-290) | 15.9 / 38.0 | 6.2 | 746.2 | 44.6 | 0 | yes |  |

## loadshedding

| Method | When | Cost | At risk (range) | Wait med / p95 | Failed % | MB | Battery | Lost | Converged | Best trade-off |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| Delta sync | On connect | 0.011 | 166.5 (154-184) | 0.6 / 81.7 | 8.7 | 7.5 | 26.8 | 0 | yes | yes |
| Batch upload | On connect | 0.012 | 166.5 (154-184) | 0.6 / 81.5 | 8.7 | 8.3 | 26.8 | 1 | yes |  |
| Digest sync | On connect | 0.021 | 244.5 (214-250) | 0.7 / 101.0 | 13.3 | 15.0 | 31.4 | 0 | yes |  |
| Full-state sync | On connect | 0.847 | 255.1 (241-258) | 0.8 / 105.2 | 19.2 | 596.7 | 50.9 | 0 | yes |  |
| Delta sync | Forecast | 0.007 | 300.1 (275-308) | 6.8 / 81.7 | 9.9 | 4.7 | 16.8 | 0 | yes | yes |
| Batch upload | Forecast | 0.008 | 300.1 (275-308) | 6.8 / 81.5 | 9.9 | 5.5 | 16.9 | 3 | yes |  |
| Digest sync | Forecast | 0.016 | 363.9 (346-370) | 10.2 / 98.9 | 17.6 | 11.1 | 21.2 | 0 | yes |  |
| Full-state sync | Forecast | 0.500 | 380.5 (360-390) | 10.4 / 102.5 | 23.3 | 351.3 | 32.1 | 0 | yes |  |
| Delta sync | Every 30 min | 0.010 | 421.5 (393-447) | 18.3 / 94.9 | 7.2 | 7.3 | 24.5 | 0 | yes |  |
| Batch upload | Every 30 min | 0.011 | 421.5 (393-447) | 18.3 / 94.9 | 7.2 | 8.1 | 24.6 | 4 | yes |  |
| Digest sync | Every 30 min | 0.019 | 479.0 (474-493) | 19.4 / 111.4 | 9.1 | 13.3 | 26.9 | 0 | yes |  |
| Full-state sync | Every 30 min | 0.837 | 501.0 (498-504) | 19.6 / 118.8 | 14.4 | 596.1 | 45.6 | 0 | yes |  |

## Forecast compared with the other schedules

Delta sync only. Median difference (forecast minus the other schedule) within each seed, with a 95% bootstrap interval. Negative means forecast is lower, which is better. An interval that crosses zero is inconclusive; with few seeds the intervals are rough.

| Network | Compared with | At risk | Battery (mAh/day) | Cost |
|---|---|---:|---:|---:|
| urban | On connect | +206.1 [+195.0, +212.9] | -11.3 [-11.7, -11.1] | -0.0058 [-0.0063, -0.0058] |
| urban | Every 30 min | -46.0 [-52.4, -38.8] | -13.1 [-13.4, -12.7] | -0.0066 [-0.0070, -0.0066] |
| periurban | On connect | +202.1 [+193.6, +210.3] | -13.1 [-14.5, -12.3] | -0.0058 [-0.0063, -0.0056] |
| periurban | Every 30 min | -35.2 [-53.6, -27.0] | -14.0 [-14.8, -12.7] | -0.0064 [-0.0068, -0.0062] |
| loadshedding | On connect | +124.0 [+114.7, +139.5] | -9.3 [-10.4, -8.5] | -0.0039 [-0.0041, -0.0035] |
| loadshedding | Every 30 min | -121.4 [-139.2, -117.3] | -7.6 [-10.2, -5.8] | -0.0037 [-0.0041, -0.0033] |
