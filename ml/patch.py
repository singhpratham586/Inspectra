"""Position-aware patch memory for a fixture-aligned inspection station.

A fixed Haar and centre-surround filter bank replaces a large pretrained
backbone. Retrieval stays at the same mechanical location across parts.
"""

import numpy as np


def embed(image):
    a = image[::2, ::2]
    b = image[::2, 1::2]
    c = image[1::2, ::2]
    d = image[1::2, 1::2]
    mean = (a + b + c + d) / 4
    horizontal = (a - b + c - d) / 4
    vertical = (a + b - c - d) / 4
    diagonal = (a - b - c + d) / 4
    pad = np.pad(mean, 1, mode="edge")
    smooth = sum(pad[i : i + 64, j : j + 64] for i in range(3) for j in range(3)) / 9
    return np.stack([0.35 * mean, horizontal, vertical, diagonal, mean - smooth], axis=0)


def fit(train, config, progress):
    """Greedy farthest-first selection covers diverse normal lighting conditions."""
    rng = np.random.default_rng(config["seed"])
    start = int(rng.integers(len(train)))
    features = np.stack([embed(frame) for frame in train])
    selected = [start]
    residual = np.full(len(train), np.inf)
    while len(selected) < config["bank_size"]:
        latest = features[selected[-1]]
        d2 = np.mean(np.square(features - latest), axis=(1, 2, 3))
        residual = np.minimum(residual, d2)
        residual[selected] = -1
        selected.append(int(np.argmax(residual)))
        progress(
            f"Reference {len(selected)} of {config['bank_size']}", len(selected) / config["bank_size"]
        )
    return {
        "bank": features[selected].astype("float16"),
        "indices": np.array(selected, dtype="int32"),
    }, []


def distance(image, state):
    query = embed(image)
    delta = state["bank"] - query[None, ...]
    d2 = np.einsum("bchw,bchw->bhw", delta, delta)
    return np.sqrt(d2.min(axis=0))
