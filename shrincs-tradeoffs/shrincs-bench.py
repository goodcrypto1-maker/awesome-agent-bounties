"""Time complete signature verification using the published SHRINCS reference."""

import argparse
import csv
from hashlib import sha256, shake_256
from pathlib import Path
import sys
from time import perf_counter_ns


def fixtures(reference, count):
    # Reproducible test fixtures only. None of these keys is intended to hold funds.
    seed = shake_256(b"block-propagation-study/reference-fixture/v1").digest(48)
    keypair = reference.shrincs_keygen(seed, bytes((reference.FXMSS_SHAPE_BALANCED, 1)))
    assert isinstance(keypair, tuple), keypair
    secret, public = keypair
    stateful_message = sha256(b"reference stateful signature").digest()
    stateful_signature = reference.shrincs_sign(stateful_message, b"", secret, 0, None)
    stateless = []
    for index in range(count):
        message = sha256(f"reference stateless signature {index}".encode()).digest()
        signature = reference.shrincs_sign(message, b"", secret, None, None)
        assert isinstance(signature, bytes) and len(signature) == 5777
        stateless.append((index, message, signature))
    assert isinstance(stateful_signature, bytes) and len(stateful_signature) == 548
    return public, (0, stateful_message, stateful_signature), stateless


def count_compressions(reference, message, signature, public):
    original = reference.sha256
    compressions = 0

    def counted_sha256(data):
        nonlocal compressions
        compressions += (len(data) + 9 + 63) // 64
        return original(data)

    reference.sha256 = counted_sha256
    try:
        assert reference.shrincs_verify(message, signature, b"", public)
    finally:
        reference.sha256 = original
    return compressions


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="Path to shrincs-bip/impl")
    parser.add_argument("--stateless-count", type=int, default=64)
    args = parser.parse_args()
    sys.path.insert(0, str(args.reference.resolve()))
    import shrincs

    public, stateful, stateless = fixtures(shrincs, args.stateless_count)
    counts = [count_compressions(shrincs, message, sig, public) for _, message, sig in stateless]
    idx_by_count = sorted(range(len(counts)), key=counts.__getitem__)
    rows = [("stateful-depth1", stateful, count_compressions(shrincs, stateful[1], stateful[2], public))]
    pick = [idx_by_count[0], idx_by_count[len(counts) // 2], idx_by_count[-1]]
    for kind, index in zip(("stateless-low", "stateless-median", "stateless-high"), pick):
        rows.append((kind, stateless[index], counts[index]))

    print("# Successful stateless SHA-256 compression counts by fixture index")
    print("#", ",".join(str(n) for n in counts))
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("kind", "fixture", "signature_bytes", "sha256_compressions", "batch", "ns_per_verify"))
    for kind, item, compressions in rows:
        time_fixture(shrincs, kind, item, compressions, public, writer)


if __name__ == "__main__":
    main()
