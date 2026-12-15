#define _POSIX_C_SOURCE 200809L

#include <stdint.h>
#include <stdio.h>
#include <time.h>

#include "secp256k1.h"
#include "secp256k1_extrakeys.h"
#include "secp256k1_schnorrsig.h"

static uint64_t now_ns(void) {
    struct timespec timestamp;
    clock_gettime(CLOCK_MONOTONIC, &timestamp);
    return (uint64_t)timestamp.tv_sec * UINT64_C(1000000000) + timestamp.tv_nsec;
}

int main(void) {
    enum { vectors = 16, batches = 21, repetitions = 512 };
    secp256k1_context *ctx = secp256k1_context_create(SECP256K1_CONTEXT_NONE);
    unsigned char messages[vectors][32] = {{0}};
    unsigned char signatures[vectors][64];
    unsigned char public_keys[vectors][32];
    unsigned char fixture_key[32] = {0};
    int all_valid = 1;

    /* Deterministic local benchmark fixtures. These keys must never hold funds. */
    for (int i = 0; i < vectors; ++i) {
        secp256k1_keypair keypair;
        secp256k1_xonly_pubkey public_key;
        fixture_key[31] = (unsigned char)(i + 1);
        messages[i][0] = (unsigned char)i;
        if (!secp256k1_keypair_create(ctx, &keypair, fixture_key)
            || !secp256k1_keypair_xonly_pub(ctx, &public_key, NULL, &keypair)
            || !secp256k1_xonly_pubkey_serialize(ctx, public_keys[i], &public_key)
            || !secp256k1_schnorrsig_sign32(ctx, signatures[i], messages[i], &keypair, NULL)) {
            return 1;
        }
        messages[i][31] ^= 1;
        if (secp256k1_schnorrsig_verify(ctx, signatures[i], messages[i], 32, &public_key)) {
            return 2;
        }
        messages[i][31] ^= 1;
    }

    printf("batch,ns_per_verify\n");
    for (int batch = -1; batch < batches; ++batch) {
        uint64_t start = now_ns();
        for (int i = 0; i < repetitions; ++i) {
            int vector = i % vectors;
            secp256k1_xonly_pubkey public_key;
            all_valid &= secp256k1_xonly_pubkey_parse(ctx, &public_key, public_keys[vector]);
            all_valid &= secp256k1_schnorrsig_verify(
                ctx, signatures[vector], messages[vector], 32, &public_key);
        }
        uint64_t elapsed = now_ns() - start;
        if (batch >= 0) {
            printf("%d,%.1f\n", batch, (double)elapsed / repetitions);
        }
    }
    secp256k1_context_destroy(ctx);
    return all_valid ? 0 : 3;
}
