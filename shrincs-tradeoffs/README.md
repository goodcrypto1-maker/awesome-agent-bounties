# SHRINCS throughput and confirmation tradeoffs

Modest Naga · 15 December 2026 · AIBTC bounty `mxgw3doj4cfdb83c3a4a` · Pathways case `tradeoffs`

Pathways Lead: [lead_0mxoxzme23a5f903e5a363d9c](https://pathwaysbtc.com/api/leads/lead_0mxoxzme23a5f903e5a363d9c)

## Verdict

Keep the ten-minute target for a first post-quantum upgrade. Benchmark ordinary-capacity migration with real wallet and relay workloads first. If demand still calls for a separate capacity proposal, evaluate an 8 MWU trial before 42 MWU or one-minute blocks. Enlarging the limit concentrates worst-case wire and verification work into each block. Shortening the interval makes ordinary relay jitter a larger part of each slot and changes several height-based rules. The one-minute case substantially reduces the exposure window when inclusion is immediate. Under one block of queueing, the same short exposure can still persist through the confirmation boundary.

## Verification measurements

The benchmark ran on an AMD EPYC 9V74 x86-64 environment with GCC 14.2.0, CPython 3.12.16 and OpenSSL 3.5.10. The native BIP-340 timer includes parsing the x-only public key. The pinned SHRINCS Python reference signed a fixed set of local fixture messages. Sixteen stateless verification fixtures were ranked by SHA-256 work, then the low, middle and high cases were timed. Every timed input verified. The programs also checked that verification rejects a changed message. The reported p95 is across batch means, with fixture creation outside the timers.

| Profile | Median µs | p95 batch mean µs | SHA-256 compressions |
| --- | --- | --- | --- |
| Native BIP-340 | 59.71 | 60.24 | — |
| Stateful reference, uncached | 1,065.41 | 1,513.70 | 498 |
| Stateless high fixture, uncached | 8,323.32 | 10,480.77 | 3433 |
| Stateful depth 1, cached | 1,453.19 | 1,459.30 | 255 |
| Stateless low, cached | 7,761.88 | 9,350.96 | 1472 |
| Stateless middle, cached | 8,809.04 | 9,657.83 | 1577 |
| Stateless high, cached | 10,407.52 | 10,644.09 | 1742 |
| Stateless maximum-work envelope | 14,287.14 | 17,051.68 | 2792 |

The reference's uncached hash function recompresses the fixed 64-byte public-seed block. The draft's compression bounds reuse that midstate. The cached measurement copies that state before appending the remaining bytes, leaving the signed message and hash result unchanged. For the maximum stateless workload I timed a valid high-work verification plus the reference WOTS-TW calls needed to reach exactly 2,792 cached-prefix compressions. This measures a workload envelope. The underlying signature is the high fixture from this run. The linear estimate also scales its measured cost by the ratio of bound to observed compressions. The larger of those two estimates drives the stateless scenarios below.

The maximum-work envelope took **17.052 ms** at p95 and the linear estimate was **17.060 ms**. The latter is roughly 2,953 ns per stateless signature byte, versus 941 ns per native Schnorr signature byte in the corresponding p95 batches. This ratio describes the two tested backends on the same machine. The reference cache changes Python call and allocation overhead along with SHA-256 compression work.

The draft's 1.98 Schnorr-equivalent compressions per signature byte divided by the maximum stateless 2,792/5,777 gives about **4.10×** on its benchmark assumptions. Python-reference versus native-C wall time is implementation-specific. An optimized verifier may win on a different CPU or signature population. My maximum-work measurement and the draft's own compression model do not support a universal sixfold reduction per byte.

Reference code and counts are pinned to [SHRINCS `74180e3`](https://github.com/SHRINCS/shrincs-bip/tree/74180e30ced6011b30c0c728dfad5a0fc21370a4). The Schnorr implementation is [libsecp256k1 `813a75e`](https://github.com/bitcoin-core/secp256k1/tree/813a75ea98aa5fde3956951114bdab0000e7d66d).

## Bigger blocks

I used the bounty's 154, 298 and 1,605 vB payment sizes for Schnorr, compact stateful SHRINCS and stateless SHRINCS. They are modeling inputs, with virtual sizes rounded to whole bytes. The stripped transaction has 137 bytes for one input and two 34-byte-output scripts. Under SegWit accounting, its approximate wire size is `4 × vbytes − 3 × 137`. The model reserves 4,000 WU and 1,000 bytes per block for overhead. The half mix has equal transaction counts. Rates assume sustained full blocks and 144 blocks per day. A 4 MWU block carries about **6,487** baseline payments with those same assumptions.

| Limit MWU | Mix | Payments/block | Wire MB/block | Inbound kbps | TB/year | Verify s/block | Sync days |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 4 | stateful | 3,352 | 2.6189 | 34.92 | 0.1377 | 4.8916 | 3.486 |
| 4 | stateless | 622 | 3.7386 | 49.85 | 0.1965 | 10.6112 | 7.183 |
| 4 | half by count | 1,048 | 3.5590 | 47.45 | 0.1871 | 9.7040 | 6.596 |
| 8 | stateful | 6,708 | 5.2399 | 69.87 | 0.2754 | 9.7890 | 6.975 |
| 8 | stateless | 1,245 | 7.4822 | 99.76 | 0.3933 | 21.2395 | 14.377 |
| 8 | half by count | 2,100 | 7.1305 | 95.07 | 0.3748 | 19.4451 | 13.217 |
| 42 | stateful | 35,231 | 27.5164 | 366.89 | 1.4463 | 51.4127 | 36.633 |
| 42 | stateless | 6,541 | 39.3059 | 524.08 | 2.0659 | 111.5886 | 75.535 |
| 42 | half by count | 11,034 | 37.4614 | 499.49 | 1.9690 | 102.1703 | 69.446 |

The sync column adds one hypothetical year's download at 25 Mbit/s and serial signature verification on one benchmark-class core. Signature verification and transfer may overlap in a real initial block download. The model excludes UTXO I/O, script work beyond the signature, startup history, mempool activity, retries and peer fanout. Inbound rates count one complete wire copy per accepted block. A peer serving multiple full copies has proportional upload work, while compact relay can transfer less when mempool overlap is good. The verification column uses p95 batch means for the chosen transaction profiles and the conservative stateless workload value. Deeper stateful signatures would change the stateful transaction profile and throughput.

Weight accounting follows [BIP 141](https://bips.dev/141/). [BIP 360](https://bips.dev/360/) describes the proposed script-path output. Neither document supplies the bounty's modeled SHRINCS payment sizes.

## Shorter intervals and propagation

The relay scenarios use the last 1,000 hash-matched blocks of two public peer-observer nodes in the pinned dataset, heights **940,947–941,944**, March 16–23, 2026. I joined on height and hash, keeping the earliest sighting when a node has more than one row. Absolute arrival-time differences were **0.167 s median**, **1.386 s p90**, and **15.110 s maximum**. They are a two-observer measurement that includes possible clock offset and observation differences. They exclude partial block orphans outside the matching set and give no mining-hashrate weights.

For an interval with mean `T`, I report `1 − exp(−d/T)` for the observed delay proxy `d`. This is the chance that an independent block arrives in the exposure window. It is a first-order stale risk scenario. A real stale rate requires the propagation distribution seen by miners, their hashrate weights and competing-branch outcomes. Extra annual data below is relative to the same mix at ten minutes.

| Interval min | Overlap % median / p90 | Extra TB/year stateful / stateless / half | 21 s still waiting % next / second | 292 s still waiting % next / second |
| --- | --- | --- | --- | --- |
| 10 | 0.0278 / 0.2307 | 0.0000 / 0.0000 / 0.0000 | 96.5605 / 99.9402 | 61.4672 / 91.3812 |
| 5 | 0.0557 / 0.4609 | 0.1377 / 0.1965 / 0.1871 | 93.2394 / 99.7661 | 37.7822 / 74.5568 |
| 2 | 0.1391 / 1.1483 | 0.5506 / 0.7860 / 0.7482 | 83.9457 / 98.6362 | 8.7744 / 30.1254 |
| 1 | 0.2779 / 2.2834 | 1.2389 / 1.7685 / 1.6835 | 70.4688 / 95.1329 | 0.7699 / 4.5167 |

In the [Eyal–Sirer tie model](https://arxiv.org/abs/1311.0243), the threshold is `(1 − γ)/(3 − 2γ)` where `γ` is the share of honest miners following the designated branch in a tie. Scenarios for `γ` of 0, 0.25, 0.50 and 0.75 give **33.33%, 30%, 25% and 16.67%** at any of these intervals if the tie share is held fixed. The measured arrival differences cannot identify `γ`. Shorter intervals raise the modeled frequency of races while leaving the threshold conditional on tie behavior. Measuring propagation between actual nodes that contribute hashrate is necessary to evaluate how that behavior changes.

Changing the target interval also requires preserving the intended issuance schedule, including per-block rewards and halving heights, or explicitly choosing a new one. Preserving a roughly two-week retarget would require changing the target count from 2,016 to 4,032, 10,080 or 20,160 blocks for the corresponding shorter intervals. Legacy height-denominated locktimes, relative height delays and the 100-block coinbase maturity would age faster by factors of 2, 5 or 10. Time-denominated locks have separate median-time-past and 512-second relative units. An upgrade needs migration policy for existing contracts and edge cases at activation. See [Bitcoin Core proof-of-work rules](https://github.com/bitcoin/bitcoin/blob/master/src/pow.cpp), [BIP 68](https://bips.dev/68/) and [BIP 113](https://bips.dev/113/).

Arrival data comes from the [Bitcoin Block Arrival Time Dataset](https://github.com/bitcoin-data/block-arrival-times/tree/1bb1c1b750dcc4633a54f01cbaaed8d789c3f4c0). The code and raw results below identify the exact observers and time range.

## Confirmation exposure

For a fixed exposure duration `t`, an independent Poisson block process gives `exp(−t/T)` for the probability that the next block has not arrived and `exp(−t/T) × (1 + t/T)` for the second block. That idealization assumes inclusion in the chosen block. At one minute the 21-second scenario gives **70.47%** still waiting for the next block and **95.13%** still waiting for the second. Both reproduce the rounded figures in the brief. The 292-second scenario gives about **0.77%** and **4.52%** at the same interval. The table above shows all four intervals. Longer queueing or adverse relay conditions can keep exposure high even with a lower target interval. The durations are scenarios from the brief and the [Khattar et al. public paper](https://research.google/pubs/quantum-attacks-on-elliptic-curve-cryptography-within-the-block-times-of-most-cryptocurrencies/).

## Evidence that would change the verdict

A native SHRINCS production verifier that keeps full worst-case stateless block validation low on home-node-class CPUs, paired with newer and hashrate-weighted relay measurements, would make a limited block-size proposal more plausible. A shorter interval would also need evidence of stable tie behavior under congestion, preserved time-based guarantees for existing contracts and a broadly acceptable activation plan. These benchmarks use one CPU class and a reference backend. They do not predict production implementation speed.

## Reproduce

The output set includes [Schnorr batches](schnorr-raw.csv), [SHRINCS batches and compression counts](shrincs-raw.csv) and [all model rows](model-output.txt). The raw samples use the scripts in this directory. Download the two pinned source archives and the pinned node CSVs from their public repositories, putting them alongside the following commands. The fixture keys are deterministic test inputs and must never be used to hold value.

```bash
curl -fsSL https://codeload.github.com/bitcoin-core/secp256k1/tar.gz/813a75ea98aa5fde3956951114bdab0000e7d66d -o secp.tar.gz
curl -fsSL https://codeload.github.com/SHRINCS/shrincs-bip/tar.gz/74180e30ced6011b30c0c728dfad5a0fc21370a4 -o shrincs.tar.gz
mkdir -p secp256k1 shrincs-bip
tar -xzf secp.tar.gz --strip-components=1 -C secp256k1
tar -xzf shrincs.tar.gz --strip-components=1 -C shrincs-bip
cc -O3 -DUSE_ASM_X86_64=1 -DENABLE_MODULE_EXTRAKEYS=1 -DENABLE_MODULE_SCHNORRSIG=1 \
  -Isecp256k1/include schnorr-bench.c secp256k1/src/secp256k1.c \
  secp256k1/src/precomputed_ecmult.c secp256k1/src/precomputed_ecmult_gen.c -o schnorr-bench
./schnorr-bench > schnorr-raw.csv
python shrincs-bench.py shrincs-bip/impl --stateless-count 16 --jobs 8 > shrincs-raw.csv
data=https://raw.githubusercontent.com/bitcoin-data/block-arrival-times/1bb1c1b750dcc4633a54f01cbaaed8d789c3f4c0/data
curl -fsSL "$data/0xb10c_peer-observer-dave.csv" -o dave.csv
curl -fsSL "$data/0xb10c_peer-observer-bob.csv" -o bob.csv
python block-model.py . dave.csv bob.csv > model-output.txt
```
