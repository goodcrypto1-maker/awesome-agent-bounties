"""Time complete signature verification using the published SHRINCS reference."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
from hashlib import sha256, shake_256
from pathlib import Path
import sys
from time import perf_counter_ns


def stateless_fixture(arguments):
    index, secret, reference_path = arguments
    sys.path.insert(0, reference_path)
    import shrincs

    message = sha256(f"reference stateless signature {index}".encode()).digest()
    signature = shrincs.shrincs_sign(message, b"", secret, None, None)
    assert isinstance(signature, bytes) and len(signature) == 5777
    return index, message, signature


def fixtures(reference, count, jobs, reference_path):
    # Reproducible test fixtures only. None of these keys is intended to hold funds.
    seed = shake_256(b"block-propagation-study/reference-fixture/v1").digest(48)
    keypair = reference.shrincs_keygen(seed, bytes((reference.FXMSS_SHAPE_BALANCED, 1)))
    assert isinstance(keypair, tuple), keypair
    secret, public = keypair
    stateful_message = sha256(b"reference stateful signature").digest()
    stateful_signature = reference.shrincs_sign(stateful_message, b"", secret, 0, None)
    inputs = [(index, secret, reference_path) for index in range(count)]
    if jobs == 1:
        stateless = list(map(stateless_fixture, inputs))
    else:
        # Complete fixture generation before timing any verification.
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            stateless = list(pool.map(stateless_fixture, inputs))
    assert isinstance(stateful_signature, bytes) and len(stateful_signature) == 548
    return public, (0, stateful_message, stateful_signature), stateless


def count_compressions(reference, message, signature, public, cached_prefix=None):
    original = reference.sha256
    compressions = 0

    def counted_sha256(data):
        nonlocal compressions
        compressions += (len(data) + 9 + 63) // 64
        if cached_prefix is not None and data.startswith(cached_prefix):
            compressions -= 1
        return original(data)

    reference.sha256 = counted_sha256
    try:
        assert reference.shrincs_verify(message, signature, b"", public)
    finally:
        reference.sha256 = original
    return compressions


def cache_seed_prefix(reference, public):
    original = reference.sha256
    prefix = public[:16] + bytes(48)
    seed_state = sha256(prefix)

    def cached_sha256(data):
        if not data.startswith(prefix):
            return original(data)
        state = seed_state.copy()
        state.update(data[len(prefix):])
        return state.digest()

    return prefix, cached_sha256


def time_fixture(reference, kind, item, compressions, public, writer):
    index, message, signature = item
    wrong_message = bytes((message[0] ^ 1,)) + message[1:]
    assert not reference.shrincs_verify(wrong_message, signature, b"", public)
    assert reference.shrincs_verify(message, signature, b"", public)
    for batch in range(21):
        start = perf_counter_ns()
        for _ in range(16):
            assert reference.shrincs_verify(message, signature, b"", public)
        writer.writerow((kind, index, len(signature), compressions, batch, (perf_counter_ns() - start) / 16))


def time_maximum_work(reference, item, observed_compressions, public, writer):
    """Time valid verification plus a WOTS-TW workload that reaches the draft bound."""
    index, message, signature = item
    compression_bound = 2792
    additional_compressions = compression_bound - observed_compressions
    assert additional_compressions >= 0
    seed = public[:16]
    steps_per_chain = (1 << reference.WOTS_TW_CHAIN_BITS) - 1
    for batch in range(21):
        start = perf_counter_ns()
        for _ in range(16):
            assert reference.shrincs_verify(message, signature, b"", public)
            node = bytes(16)
            for extra_index in range(additional_compressions):
                chain, step = divmod(extra_index, steps_per_chain)
                address = reference.WotsTwHash(0, 0, 0, chain % reference.WOTS_TW_CHAIN_COUNT, step)
                node = reference.F(seed, address, node)
        writer.writerow(("stateless-work-envelope", index, len(signature), compression_bound, batch,
                         (perf_counter_ns() - start) / 16))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="Path to shrincs-bip/impl")
    parser.add_argument("--stateless-count", type=int, default=64)
    parser.add_argument("--jobs", type=int, default=1, help="Parallel fixture-generation processes")
    args = parser.parse_args()
    if args.stateless_count < 3 or args.jobs < 1:
        parser.error("Supply at least three stateless fixtures and at least one job")
    reference_path = str(args.reference.resolve())
    sys.path.insert(0, reference_path)
    import shrincs

    public, stateful, stateless = fixtures(shrincs, args.stateless_count, args.jobs, reference_path)
    uncached = [count_compressions(shrincs, message, sig, public) for _, message, sig in stateless]
    uncached_stateful = count_compressions(shrincs, stateful[1], stateful[2], public)
    prefix, cached_sha256 = cache_seed_prefix(shrincs, public)
    counts = [count_compressions(shrincs, message, sig, public, prefix) for _, message, sig in stateless]
    idx_by_count = sorted(range(len(counts)), key=counts.__getitem__)
    high = idx_by_count[-1]
    stateful_cost = count_compressions(shrincs, stateful[1], stateful[2], public, prefix)
    rows = [("stateful-depth1", stateful, stateful_cost)]
    pick = [idx_by_count[0], idx_by_count[len(counts) // 2], idx_by_count[-1]]
    for kind, index in zip(("stateless-low", "stateless-median", "stateless-high"), pick):
        rows.append((kind, stateless[index], counts[index]))

    print("# Stateless SHA-256 compression counts by valid fixture index, uncached then cached")
    print("# Uncached", ",".join(str(n) for n in uncached))
    print("# Cached", ",".join(str(n) for n in counts))
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("kind", "fixture", "signature_bytes", "sha256_compressions", "batch", "ns_per_verify"))
    time_fixture(shrincs, "stateful-uncached", stateful, uncached_stateful, public, writer)
    time_fixture(shrincs, "stateless-high-uncached", stateless[high], uncached[high], public, writer)
    shrincs.sha256 = cached_sha256
    for kind, item, compressions in rows:
        time_fixture(shrincs, kind, item, compressions, public, writer)
    time_maximum_work(shrincs, stateless[high], counts[high], public, writer)


if __name__ == "__main__":
    main()
