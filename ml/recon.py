"""Linear autoencoder with a fixed pooling encoder and a learned decoder."""

import numpy as np


def encode(x):
    """Summarise low-frequency illumination in sixteen spatial bins."""
    return x.reshape(-1, 4, 32, 4, 32).mean(axis=(2, 4)).reshape(-1, 16)


def fit(train, config, progress):
    """Mini-batch SGD on squared pixel reconstruction error, normal images only."""
    rng = np.random.default_rng(config["seed"])
    features = encode(train)
    center, scale = features.mean(0), features.std(0).clip(min=0.01)
    bias = train.mean(0).reshape(-1)
    x = (features - center) / scale
    y = train.reshape(len(train), -1) - bias
    weights = np.zeros((16, y.shape[1]), np.float32)
    batch = config["batch_size"]
    losses = []
    for epoch in range(config["epochs"]):
        order = rng.permutation(len(x))
        for start in range(0, len(order), batch):
            idx = order[start : start + batch]
            residual = np.einsum("bi,ip->bp", x[idx], weights) - y[idx]
            grad = np.einsum("bi,bp->ip", x[idx], residual) / len(idx)
            weights -= config["learning_rate"] * grad
        residual = np.einsum("bi,ip->bp", x, weights) - y
        losses.append(float(np.mean(residual**2)))
        progress(f"Epoch {epoch + 1} · MSE {losses[-1]:.7f}", (epoch + 1) / config["epochs"])
    return {"center": center, "scale": scale, "bias": bias, "weights": weights}, losses


def reconstruct(image, state):
    features = (encode(image) - state["center"]) / state["scale"]
    output = np.einsum("bi,ip->bp", features, state["weights"]) + state["bias"]
    return output.reshape(128, 128)


def residual_map(image, reconstruction):
    """Average over a 3 × 3 support to suppress isolated sensor noise."""
    error = np.abs(image - reconstruction)
    pad = np.pad(error, 1, mode="edge")
    return sum(pad[i : i + 128, j : j + 128] for i in range(3) for j in range(3)) / 9


def distance(image, state):
    return residual_map(image, reconstruct(image, state))
