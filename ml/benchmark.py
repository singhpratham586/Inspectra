"""Export the reconstruction model, verify parity and measure hot CPU inference."""

import argparse
import json
import platform
from pathlib import Path
from time import perf_counter_ns

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto
from onnx import helper as h
from onnx import numpy_helper as nh

from . import patch, recon
from .catalog import digest
from .evaluate import frozen_pair
from .imaging import preprocess
from .runner import checked_image, runtime, select
from .serving import ROOT, score_map


def export(state, path):
    """Export learned reconstruction, leaving input decoding and localisation on CPU."""
    tensors = [nh.from_array(v, name=k) for k, v in state.items()]
    tensors.append(nh.from_array(np.array([128, 128], np.int64), name="shape"))
    nodes = [
        h.make_node("AveragePool", ["image"], ["bins"], kernel_shape=[32, 32], strides=[32, 32]),
        h.make_node("Flatten", ["bins"], ["features"]),
        h.make_node("Sub", ["features", "center"], ["centered"]),
        h.make_node("Div", ["centered", "scale"], ["normalized"]),
        h.make_node("Gemm", ["normalized", "weights", "bias"], ["output"]),
        h.make_node("Reshape", ["output", "shape"], ["reconstruction"]),
    ]
    graph = h.make_graph(
        nodes,
        "inspectra-linear-reconstruction",
        [h.make_tensor_value_info("image", TensorProto.FLOAT, [1, 1, 128, 128])],
        [h.make_tensor_value_info("reconstruction", TensorProto.FLOAT, [128, 128])],
        tensors,
    )
    model = h.make_model(graph, ir_version=9, opset_imports=[h.make_opsetid("", 17)])
    onnx.checker.check_model(model)
    onnx.save(model, path)
    options = ort.SessionOptions()
    options.inter_op_num_threads = options.intra_op_num_threads = 1
    session = ort.InferenceSession(str(path), sess_options=options, providers=["CPUExecutionProvider"])
    return lambda x: session.run(None, {"image": x[None, None]})[0]


def parity(images, state, optimized, threshold):
    errors, deltas, differences = [], [], 0
    for image in images:
        x = preprocess(image)
        a, b = recon.reconstruct(x, state), optimized(x)
        errors.append(float(np.abs(a - b).max()))
        s1, s2 = (score_map(recon.residual_map(x, reconstruction))[0] for reconstruction in [a, b])
        deltas.append(abs(s1 - s2))
        differences += int((s1 >= threshold) != (s2 >= threshold))
    if max(errors) > 1e-4 or max(deltas) > 1e-4 or differences:
        raise ValueError("ONNX parity failed")
    return {
        "frames": len(images),
        "max_pixel_error": max(errors),
        "max_score_error": max(deltas),
        "decision_differences": differences,
    }


def cpu():
    if platform.system() == "Windows":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            ) as key:
                return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    return platform.processor() or platform.machine()


def measure(images, distance, size):
    for image in images[:10]:
        score_map(distance(preprocess(image)))
    observations = []
    for image in images:
        t0 = perf_counter_ns()
        x = preprocess(image)
        t1 = perf_counter_ns()
        score_map(distance(x))
        end = perf_counter_ns()
        observations.append(((t1 - t0) / 1e6, (end - t0) / 1e6))
    prep, total = np.array(observations).T
    return {
        "n": len(images),
        "bytes": size,
        "p50_pre_ms": float(np.median(prep)),
        "p50_ms": float(np.median(total)),
        "p95_ms": float(np.percentile(total, 95)),
        "images_s": float(1000 / total.mean()),
    }


def render(summary):
    env = summary["runtime"]
    p = summary["parity"]
    rows = [
        "# CPU inference benchmark",
        "",
        f"{summary['processor']} · {env['system']} · Python {env['python']} · NumPy {env['numpy']} · Pillow {env['pillow']} · ONNX Runtime {summary['onnxruntime']}.",
        "",
        "Each path ran ten warmups followed by the same 80 validation images in manifest order, batch size one, one request at a time. ONNX Runtime used one CPU thread. Input was decoded 256 × 256 RGB in memory. Timing covers luminance conversion, resize to 128 × 128, model execution, spatial scores and reduction to one image score. It excludes registry access, disk I/O, overlay rendering and HTTP.",
        "",
        "| Path | Artifact bytes | Preprocess p50 ms | Total p50 ms | Total p95 ms | Images/s |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, row in summary["results"].items():
        rows.append(
            f"| {name} | {row['bytes']:,} | {row['p50_pre_ms']:.3f} | {row['p50_ms']:.3f} | {row['p95_ms']:.3f} | {row['images_s']:.1f} |"
        )
    rows += [
        "",
        f"Process RSS after all three paths was {env['rss_mb']} MiB including cached frames, both models and the ONNX runtime. This is one observed workload. Host scheduling and CPU load can change absolute timings.",
        "",
        "## Export parity",
        "",
        f"On {p['frames']} validation images the maximum absolute reconstruction difference was {p['max_pixel_error']:.3g} on a 0–1 input scale. Maximum score error was {p['max_score_error']:.3g}. Binary decisions differed on {p['decision_differences']} images. The check fails at an error above 0.0001 or any decision difference.",
        "",
        "The ONNX graph implements the fixed pooling encoder, normalisation and learned linear decoder. NumPy computes residuals and reduces scores. Patch retrieval remains in NumPy. The API uses the original verified NPZ checkpoints. The optional ONNX export is for benchmarking.",
        "",
        f"ONNX SHA-256 `{summary['onnx_sha256']}`",
        "",
        "Run `python -m ml.benchmark` against the bundled pair, or pass `--root runs/benchmark` after training both models. Output defaults to `runs/benchmark-report`. See the [held-out evaluation](benchmark-evaluation.md) for quality measures.",
        "",
    ]
    return "\n".join(rows)


def run(root, output):
    output.mkdir(parents=True, exist_ok=True)
    pair = frozen_pair(root)
    m, r = pair["recon-v1"]
    p, b = pair["patch-v1"]
    path = output / "recon-v1.onnx"
    optimized = export(r, path)
    images = [checked_image(row) for row in select("validation", 80)]
    check = parity(images, r, optimized, m["threshold"])
    results = {
        "recon-v1 · NumPy": measure(images, lambda x: recon.distance(x, r), m["bytes"]),
        "recon-v1 · ONNX CPU": measure(
            images, lambda x: recon.residual_map(x, optimized(x)), path.stat().st_size
        ),
        "patch-v1 · NumPy": measure(images, lambda x: patch.distance(x, b), p["bytes"]),
    }
    summary = {
        "processor": cpu(),
        "runtime": runtime(),
        "onnx": onnx.__version__,
        "onnxruntime": ort.__version__,
        "onnx_sha256": digest(path.read_bytes()),
        "parity": check,
        "results": results,
    }
    (output / "benchmark.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    (output / "benchmark.md").write_text(render(summary), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=Path("runs/benchmark-report"))
    args = parser.parse_args()
    run(args.root, args.output)
