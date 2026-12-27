# What to research

The prototype answers "does the test bench work?" Your project answers "what happens on real Zambian networks, and does a smarter schedule help?" This file lists what to read, what to find out, and which numbers in the code to replace.

## 1. The research question

**Main question:** under real Zambian mobile-network traces, which sync design and schedule minimises data at risk per kwacha spent?

Hypotheses the prototype is built to test:

- **H1.** Designs that need more round trips (digest sync) fail more often when connectivity windows are short, so ranking by bytes alone is misleading.
- **H2.** For small daily workloads, connection set-up (handshakes, headers) costs more than the data itself, so batching matters.
- **H3.** A schedule that uses connectivity history and the published load-shedding schedule lowers data at risk at equal or lower cost than a fixed 30-minute job.

On the synthetic traces, digest sync failed more often than delta sync, and the forecast schedule was cheaper and safer than the 30-minute job. Treat these as signs the bench can detect differences, **not as results**.

## 2. Read these first, in this order

**Foundations (week 1)**

1. Kleppmann, Wiggins, van Hardenberg, McGranaghan. *Local-first software: you own your data, in spite of the cloud.* Onward! 2019. [Link](https://martin.kleppmann.com/2019/10/23/local-first-at-onward.html). Why offline-first matters and how CRDTs fit.
2. Preguiça. *Conflict-free Replicated Data Types: An Overview.* 2018. [arXiv 1806.10254](https://arxiv.org/pdf/1806.10254). The vocabulary: state-based, operation-based, delta-state, synchronisation models.
3. Almeida, Shoker, Baquero. *Delta State Replicated Data Types.* J. Parallel Distrib. Comput. 111 (2018). [arXiv 1603.01529](https://arxiv.org/abs/1603.01529). The design behind `sync/delta.py`.

**Closest related work (weeks 2–3)**

4. Gomes, Rodrigues, Baquero. *ConflictSync: Bandwidth Efficient Synchronization of Divergent State.* arXiv 2025. [arXiv 2505.01144](https://arxiv.org/abs/2505.01144v1). Digest-driven sync; reports up to 18× less data than state-based sync. Your digest method is a simpler relative.
5. Barreto, Paulino, Silva, Preguiça. *PS-CRDTs: CRDTs in highly volatile environments.* Future Gener. Comput. Syst. 141 (2023). [Record](https://run.unl.pt/handle/10362/151540?locale=en).
6. *Delta-State-Based Synchronization of CRDTs in Opportunistic Networks.* [HAL](https://hal.archives-ouvertes.fr/hal-03405138). Delta sync over unreliable mobile contacts.
7. *Lessons from the REDCap Mobile Application* (designed with sub-Saharan research teams for intermittent connectivity). [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC8435658).

**Measuring and replaying networks (weeks 3–4)**

8. Netravali et al. *Mahimahi: Accurate Record-and-Replay for HTTP.* USENIX ATC 2015. [Link](https://www.usenix.org/conference/atc15/technical-session/presentation/netravali).
9. Sentosa, Chandrasekaran et al. *CellReplay: Towards accurate record-and-replay for cellular networks.* USENIX NSDI 2025. [Link](https://www.usenix.org/conference/nsdi25/presentation/sentosa). Shows naive replay can bias results. Your validation chapter should answer this paper.
10. Mathis, Semke, Mahdavi, Ott. *The macroscopic behavior of the TCP congestion avoidance algorithm.* ACM SIGCOMM CCR, 1997. The loss-limited throughput formula used in `network.py`. (Classic; find it through the UNZA library or Google Scholar.)

**African and Zambian network context**

11. Fanou, Tyson et al. *Exploring and Analysing the African Web Ecosystem.* ACM TWEB 2018. [Link](https://www-old.caida.org/publications/papers/2018/exploring_analysing_african_web/). Content often served from abroad; more transparent proxies than in Europe or the US. This matters for where you put your probe server and why you should use HTTPS.
12. Babasanmi, Chavula. *Measuring Cloud Latency in Africa.* IEEE CloudNet 2022. [Link](https://pubs.cs.uct.ac.za/id/eprint/1704/).
13. Alhamwy, Alshebane, Hohlfeld. *Power Out, Internet Down? Measuring Internet Resilience in South Africa.* ACM IMC 2025 poster. [DOI record](https://api.openalex.org/works/doi:10.1145%2F3730567.3768611).
14. Internet Society Pulse. *How Does Zambia Accelerate its Internet Resilience.* 2024. [Link](https://pulse.internetsociety.org/blog/how-does-zambia-accelerate-its-internet-resilience).

## 3. Facts to establish about Zambia

Each one replaces an `ASSUMPTION` in the code.

| What to find out | What is known now | How to find out | Replaces |
|---|---|---|---|
| Current data prices per GB, by operator and bundle size | US$8.01/GB average in Cable.co.uk's 2023 survey ([report](https://zambiamonitor.com/?p=27053)) | Operator websites and USSD menus; record date, bundle size, validity | `CostModel.price_per_gb` |
| Load-shedding now, and the schedule for your study area | 8 h/day in March 2024, rising to about 21 h/day by September 2024, back to 3–5 h in late November 2024 ([Crisis24](https://crisis24.garda.com/alerts/2024/10/zambia-utility-likely-to-maintain-prolonged-rolling-power-cuts-through-late-november-update-8), [Zambia Monitor](https://zambiamonitor.com/?p=53006)) | ZESCO announcements and published schedules; save copies with dates | `zesco.json`, `synthesize(shedding_hours=...)` |
| Tower backup time | At most 4 hours, per the GSMAZ statement of July 2024 ([Connecting Africa](https://connectingafrica.com/connectivity/zambia-s-prolonged-power-blackouts-negatively-impacting-telcos)) | Your own traces during outages; ask operators | `backup_hours` |
| How field teams actually work | Unknown | Interview 2–3 people who run data collection (district health office, an NGO, a survey project): records per day, number of devices, which app, how often sync fails | `workload.py` rates |
| Real connection costs | Assumed 700 B up / 4.5 kB down per HTTPS handshake | Capture one sync with tcpdump or Wireshark against your own server | `CostModel.handshake_*`, headers |
| How "degraded" links behave | Assumed 30% of requests stall | Your logger data: failed and very slow probes while the phone shows a signal | `degraded_stall_p`, `DEGRADED` |
| Radio energy | Assumed 8 s tail after the last byte | One battery experiment on a real phone (see below) | `tail_s` |

## 4. Skills to learn

- **Python, well**: dataclasses, `pytest`, profiling. You already have a working codebase to learn from.
- **CRDT basics and Merkle trees**: enough to explain in a viva why merging converges.
- **TCP and HTTPS basics**: handshakes, slow start, loss. Enough to explain why small requests are expensive.
- **Linux networking**: `tc`/`netem`, network namespaces, `tcpdump`/Wireshark.
- **Statistics for experiments**: medians and interquartile ranges, bootstrap confidence intervals, why you repeat runs with different seeds.
- **Android basics**: Termux is enough for the prototype. A small Kotlin logger app is better for the final version, because Android stops background apps.

## 5. Measurement pitfalls to plan for

- **Small probes underestimate speed.** A 32 kB download never leaves TCP slow start. That is fine for this project, since sync messages are small too, but say so.
- **Android kills background apps.** Use `termux-wake-lock`, turn off battery optimisation for Termux, and check logs for gaps (the converter flags them).
- **Wi-Fi contamination.** Turn Wi-Fi off on logging phones, or you measure campus Wi-Fi.
- **Server location changes everything.** A server in Johannesburg and one in Europe give different latencies. Choose deliberately and report it.
- **Middleboxes.** Use HTTPS so mobile-network proxies cannot cache or alter probes.
- **Time zones.** The logger records UTC; Zambia is UTC+2. Convert when you match traces to load-shedding schedules.
- **Ethics.** Log only your own SIMs and phones. The logger collects no location or personal data; keep it that way, and still ask your supervisor whether ethics approval is needed.

## 6. Questions to take to your supervisor

1. Does a measurement-plus-protocol project satisfy the final-year regulations, or must there be a deployed system?
2. Is synthetic data acceptable for part of the evaluation if real traces are limited, provided it is clearly labelled?
3. Can the department pay for 3 SIMs' data for 2–3 months (about 1–2 GB a month in total)?
4. Is there a server the department can lend for the probe endpoint?
5. Who in the faculty knows distributed systems or networking well enough to co-supervise?

## 7. Your first month

- [ ] Week 1: read papers 1–3. Run the tests and the experiment. Read `sim.py` until you can explain data at risk in your own words.
- [ ] Week 2: set up the probe server. Run the logger on one phone for 7 days. Convert and look at the trace.
- [ ] Week 3: interview 2 people who run field data collection. Update `workload.py`. Read papers 4–9.
- [ ] Week 4: add the other operators' phones. Rerun the experiment on real traces. Write a two-page proposal with the first real numbers.
