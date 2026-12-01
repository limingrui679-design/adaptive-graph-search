"""Verify the published ANN-Benchmarks file and losslessly pack byte descriptors."""

import argparse
import hashlib
import json
import os
import struct
import sys
import urllib.request
from pathlib import Path

import h5py
import numpy as np

URL = "https://ann-benchmarks.com/sift-128-euclidean.hdf5"
EXPECTED_BYTES = 525_128_288
K = 10
SPLIT_SEED = 20261201


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def publisher_fingerprint(path):
    # The source host exposes its multipart ETag. Report its digest alongside SHA-256.
    parts = []
    with path.open("rb") as stream:
        while block := stream.read(8 * 1024 * 1024):
            parts.append(hashlib.md5(block, usedforsecurity=False).digest())
    return (
        hashlib.md5(b"".join(parts), usedforsecurity=False).hexdigest()
        + "-"
        + str(len(parts))
    )


def write_matrix(dataset, path):
    temporary = path.with_suffix(path.suffix + ".partial")
    try:
        with temporary.open("wb") as stream:
            stream.write(struct.pack("<II", *dataset.shape))
            for start in range(0, len(dataset), 8192):
                rows = dataset[start : start + 8192]
                encoded = rows.astype(np.uint8)
                if not np.array_equal(encoded, rows):
                    raise ValueError(
                        "Descriptors cannot be represented losslessly as bytes"
                    )
                stream.write(encoded.tobytes())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    if sys.byteorder != "little":
        raise RuntimeError(
            "Binary benchmark interchange currently requires little-endian storage"
        )
    root = args.directory
    root.mkdir(parents=True, exist_ok=True)
    source = args.source or root / "sift-128-euclidean.hdf5"
    if not source.is_file():
        incoming = source.with_suffix(".download")
        with (
            urllib.request.urlopen(URL, timeout=90) as response,
            incoming.open("wb") as stream,
        ):
            while chunk := response.read(1024 * 1024):
                stream.write(chunk)
        if incoming.stat().st_size != EXPECTED_BYTES:
            raise ValueError("Incomplete publisher download")
        os.replace(incoming, source)
    if source.stat().st_size != EXPECTED_BYTES:
        raise ValueError("Publisher content length differs")
    digest = sha256(source)
    etag = publisher_fingerprint(source)
    if etag != "2bf1ef4c0c3e17031bd64980774eea09-63":
        raise ValueError("Publisher multipart fingerprint differs")
    lock = Path(__file__).resolve().parents[1] / "results" / "source.json"
    if lock.exists() and json.loads(lock.read_text())["sha256"] != digest:
        raise ValueError("Source checksum differs from the published experiment")
    with h5py.File(source) as file:
        if file["train"].shape != (1_000_000, 128) or file["test"].shape != (
            10_000,
            128,
        ):
            raise ValueError("Unexpected descriptor shape")
        write_matrix(file["train"], root / "base.u8")
        write_matrix(file["test"], root / "queries.u8")
        truth = file["neighbors"][:, :K].astype(np.int32)
        np.save(root / "truth.npy", truth, allow_pickle=False)
        # Compute the exact squared boundary from the IDs, avoiding floating-point tie decisions.
        base = np.memmap(
            root / "base.u8", offset=8, mode="r", dtype="u1", shape=(1_000_000, 128)
        )
        queries = np.memmap(
            root / "queries.u8", offset=8, mode="r", dtype="u1", shape=(10_000, 128)
        )
        difference = queries.astype(np.int32) - base[truth[:, -1]].astype(np.int32)
        radius = np.sum(difference * difference, axis=1, dtype=np.int32)
        np.save(root / "radii.npy", radius, allow_pickle=False)
        if not np.allclose(
            np.sqrt(radius), file["distances"][:, K - 1], rtol=1e-5, atol=1e-4
        ):
            raise ValueError(
                "Official boundary distances disagree with independent distances"
            )
    ids = np.random.default_rng(SPLIT_SEED).permutation(len(truth))
    np.savetxt(root / "validation.ids", ids[:2000], fmt="%d")
    np.savetxt(root / "test.ids", ids[2000:], fmt="%d")
    np.savetxt(root / "exact-latency.ids", ids[2000:2200], fmt="%d")
    info = {
        "url": URL,
        "sha256": digest,
        "publisher_etag": etag,
        "bytes": source.stat().st_size,
        "base_vectors": len(base),
        "dimensions": base.shape[1],
        "published_queries": len(queries),
        "validation_queries": 2000,
        "held_out_queries": 8000,
        "split_seed": SPLIT_SEED,
        "sha256_validation_ids": sha256(root / "validation.ids"),
        "sha256_test_ids": sha256(root / "test.ids"),
    }
    (root / "source.json").write_text(json.dumps(info, indent=2) + "\n")
    print(json.dumps(info), flush=True)


if __name__ == "__main__":
    main()
