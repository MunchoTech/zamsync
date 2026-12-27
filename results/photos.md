# Whole-photo against resumable uploads

> **Synthetic data**, with assumed photo sizes and network behaviour. Not a finding about real Zambian networks.

Delta sync, 10 photos per phone per working day, 14 days, medians over 5 seeds. Overhead is billed data beyond the photos delivered: failed attempts, retransmissions, headers and handshakes.

| Network | When | Upload | Delivered % | Median wait (min) | Overhead % | Battery (mAh/day) |
|---|---|---|---:|---:|---:|---:|
| urban | Every 30 min | whole | 100.0 | 15.3 | 0.5 | 22.9 |
| urban | Every 30 min | 32 kB chunks | 100.0 | 15.4 | 3.0 | 23.1 |
| urban | On connect | whole | 100.0 | 0.5 | 0.5 | 24.8 |
| urban | On connect | 32 kB chunks | 100.0 | 0.5 | 3.0 | 25.1 |
| urban | Forecast | whole | 100.0 | 16.8 | 0.5 | 10.5 |
| urban | Forecast | 32 kB chunks | 100.0 | 16.8 | 3.0 | 10.8 |
| periurban | Every 30 min | whole | 100.0 | 16.2 | 2.6 | 27.6 |
| periurban | Every 30 min | 32 kB chunks | 100.0 | 16.3 | 3.9 | 28.1 |
| periurban | On connect | whole | 100.0 | 0.6 | 3.7 | 31.4 |
| periurban | On connect | 32 kB chunks | 100.0 | 0.6 | 4.2 | 32.3 |
| periurban | Forecast | whole | 100.0 | 18.3 | 3.6 | 14.4 |
| periurban | Forecast | 32 kB chunks | 100.0 | 18.0 | 4.2 | 15.9 |
| loadshedding | Every 30 min | whole | 100.0 | 19.7 | 4.4 | 28.2 |
| loadshedding | Every 30 min | 32 kB chunks | 100.0 | 19.7 | 4.6 | 29.2 |
| loadshedding | On connect | whole | 100.0 | 0.8 | 8.2 | 34.6 |
| loadshedding | On connect | 32 kB chunks | 100.0 | 0.8 | 5.2 | 35.7 |
| loadshedding | Forecast | whole | 100.0 | 16.4 | 6.6 | 21.9 |
| loadshedding | Forecast | 32 kB chunks | 100.0 | 16.6 | 5.0 | 23.4 |
