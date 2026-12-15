"""Reproduce the capacity, verification, relay and confirmation scenarios."""

import argparse
import csv
from dataclasses import dataclass
from math import exp, expm1
from pathlib import Path
from statistics import median, quantiles


YEAR_SECONDS = 365 * 24 * 60 * 60
BLOCK_OVERHEAD_WU = 4000
BLOCK_OVERHEAD_BYTES = 1000
TRANSACTION_NONWITNESS_BYTES = 137
SYNC_BITS_PER_SECOND = 25_000_000
STATELESS_COMPRESSION_BOUND = 2792


@dataclass(frozen=True)
class Transaction:
    name: str
    vbytes: int
    verification_ns: float

    @property
    def weight(self):
        return self.vbytes * 4

    @property
    def wire_bytes(self):
        return self.weight - 3 * TRANSACTION_NONWITNESS_BYTES


def load_timings(directory):
    with (directory / "schnorr-raw.csv").open() as stream:
        schnorr = [float(row["ns_per_verify"]) for row in csv.DictReader(stream)]
    pq_rows = {}
    counts = {}
    with (directory / "shrincs-raw.csv").open() as stream:
        rows = csv.DictReader(line for line in stream if not line.startswith("#"))
        for row in rows:
            kind = row["kind"]
            pq_rows.setdefault(kind, []).append(float(row["ns_per_verify"]))
            counts[kind] = int(row["sha256_compressions"])

    by_kind = {"schnorr": schnorr, **pq_rows}
    p95s = {kind: quantiles(values, n=100, method="inclusive")[94] for kind, values in by_kind.items()}
    return by_kind, counts, p95s


def physical_model(rows):
    mixes = (("stateful", (rows[1],)), ("stateless", (rows[2],)), ("half by count", (rows[1], rows[2])))
    print("limit_WU,mix,tx_per_block,wire_MB,inbound_kbps,year_TB,verify_s,sync_net_days,sync_cpu_days,sync_serial_days")
    for limit in (4_000_000, 8_000_000, 42_000_000):
        for name, group in mixes:
            copies = (limit - BLOCK_OVERHEAD_WU) // sum(t.weight for t in group)
            wire = BLOCK_OVERHEAD_BYTES + copies * sum(t.wire_bytes for t in group)
            verification_seconds = copies * sum(t.verification_ns for t in group) / 1e9
            blocks_in_year = YEAR_SECONDS / 600
            year_bytes = blocks_in_year * wire
            net_days = year_bytes * 8 / SYNC_BITS_PER_SECOND / 86400
            cpu_days = blocks_in_year * verification_seconds / 86400
            print(f"{limit},{name},{copies * len(group)},{wire / 1e6:.4f},{wire * 8 / 600 / 1000:.2f},"
                  f"{year_bytes / 1e12:.4f},{verification_seconds:.4f},{net_days:.3f},{cpu_days:.3f},{net_days + cpu_days:.3f}")


def read_heights(path):
    observations = {}
    with path.open(newline="") as stream:
        for height, block_hash, timestamp in csv.reader(stream):
            if height.isdigit() and len(block_hash) == 64 and timestamp.isdigit():
                key = (int(height), block_hash)
                current = int(timestamp)
                observations[key] = min(observations.get(key, current), current)
    return observations


def arrival_spread(first, second):
    common = sorted(first.keys() & second.keys())[-1000:]
    if len(common) < 50:
        raise SystemExit("The selected pair has too few common block observations")
    samples = [abs(first[key] - second[key]) / 1000 for key in common]
    p90 = quantiles(samples, n=100, method="inclusive")[89]
    print(f"# Arrival spread sample: {len(common)} common blocks, heights {common[0][0]} through {common[-1][0]}")
    print(f"# Absolute time difference: median {median(samples):.3f}s, p90 {p90:.3f}s, max {max(samples):.3f}s")
    return median(samples), p90


def interval_model(rows, spreads):
    # The public arrival samples measure an absolute difference between two listeners.
    # Use that difference as a scenario window, not as a network-wide stale fraction.
    print("interval_s,overlap_median_pct,overlap_p90_pct,stateful_extra_TB,stateless_extra_TB,half_extra_TB,"
          "unconfirmed_21s_next_pct,unconfirmed_21s_second_pct,unconfirmed_292s_next_pct,unconfirmed_292s_second_pct")
    for interval in (600, 300, 120, 60):
        values = [-expm1(-spread / interval) * 100 for spread in spreads]
        for group in ((rows[1],), (rows[2],), (rows[1], rows[2])):
            copies = (4_000_000 - BLOCK_OVERHEAD_WU) // sum(t.weight for t in group)
            wire = BLOCK_OVERHEAD_BYTES + copies * sum(t.wire_bytes for t in group)
            values.append(YEAR_SECONDS * (1 / interval - 1 / 600) * wire / 1e12)
        for exposure in (21, 292):
            rate = exposure / interval
            values.extend((100 * exp(-rate), 100 * exp(-rate) * (1 + rate)))
        print(str(interval) + "," + ",".join(f"{v:.4f}" for v in values))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmarks", type=Path)
    parser.add_argument("arrival_first", type=Path)
    parser.add_argument("arrival_second", type=Path)
    args = parser.parse_args()

    timings, compressions, p95s = load_timings(args.benchmarks)
    print("kind,median_ns,p95_batch_mean_ns,sha256_compressions,median_ns_per_signature_byte")
    for kind, values in timings.items():
        size = 64 if kind == "schnorr" else 548 if kind.startswith("stateful-") else 5777
        print(f"{kind},{median(values):.1f},{p95s[kind]:.1f},{compressions.get(kind, '')},{median(values) / size:.3f}")

    # Compare a simple scaled model with the same reference at the maximum
    # workload. The latter is valid verification plus additional WOTS-TW work.
    scaled_ns = p95s["stateless-high"] * STATELESS_COMPRESSION_BOUND / compressions["stateless-high"]
    envelope_ns = p95s["stateless-work-envelope"]
    worst_ns = max(scaled_ns, envelope_ns)
    print(f"# Stateless maximum-work linear estimate: {scaled_ns:.1f} ns")
    print(f"# Stateless maximum-work reference workload envelope: {envelope_ns:.1f} ns")
    print(f"# Schnorr to maximum-work stateless per-byte cost ratio: {(p95s['schnorr'] / 64) / (worst_ns / 5777):.3f}")

    rows = (Transaction("Schnorr", 154, p95s["schnorr"]),
            Transaction("Stateful SHRINCS", 298, p95s["stateful-depth1"]),
            Transaction("Stateless SHRINCS", 1605, worst_ns))
    physical_model(rows)
    spreads = arrival_spread(read_heights(args.arrival_first), read_heights(args.arrival_second))
    interval_model(rows, spreads)
    print("# Selfish-mining thresholds in the standard stylized model, by assumed tie share")
    for gamma in (0, 0.25, 0.5, 0.75):
        print(f"gamma={gamma:.2f}, threshold={(1 - gamma) / (3 - 2 * gamma):.4f}")


if __name__ == "__main__":
    main()
