# Flange-256 · flange-v1

An original synthetic steel flange study by Pratham Singh Bisht. Source and reproduction are local to this repository in [ml](../ml/). No factory assets, real logos or third-party weights were used. No external dataset terms or downloads are required. This project does not add an independent licence grant for the generated data or weights.

Each image represents a different procedural object. Images are registered, with a fixed camera and 8-hole geometry. A split-specific seed range and distinct lighting offsets separate acquisition conditions. The contiguous groups of eight object IDs represent virtual production batches. Do not infer real prevalence or real camera accuracy from this design.

| Partition | Images | Use |
|---|---:|---|
| train | 64 | normals only, including preprocessing statistics |
| validation | 80 | 40 normals, 40 defects for threshold selection |
| test | 120 | 60 normals, 60 defects, score after freeze |
| demo | 6 | separate examples, including acquisition failures |

Binary image labels identify a present scratch (linear gouge), dent (local deformation), stain (surface contamination) or normal. Masks cover the injected area in source coordinates. Blur and shift are demo-only acquisition conditions, not an extra class of defect.


## Audit and replay

The [split manifest](../ml/flange-v1.json) records SHA-256 over decoded RGB bytes in row-major order. Mask hashes use one byte per source pixel, either 0 or 255. The generator also computes a 1,024-bit fingerprint from signs of block-averaged high-pass luminance. It rejects cross-split pairs with fewer than 11 differing bits. This screens for near copies in a fixed fixture. It cannot identify every transformed duplicate. Always keep acquisition groups disjoint. The stream adds separate captures from seed 70,000 onwards, outside the evaluated dataset.

Reproduce the bundled methods without changing the original registry. Use a fresh output directory for every training run.

~~~sh
python -m ml.train --profile smoke --root runs/smoke
python -m ml.train --root runs/benchmark
python -m ml.evaluate --root runs/benchmark
python -m ml.benchmark --root runs/benchmark
~~~

The smoke configuration uses eight normals and twelve validation samples. It has no locked test. Evaluation writes the report, JSON and CSV under runs/report. The ONNX graph, timing report and parity record go under runs/benchmark-report. Use the pinned Python environment for consistent pixels. The smoke path and the benchmark path perform CPU execution only.

## Local benchmark for rights-cleared real images

No real factory data or redistribution grant was supplied. No external corpus was downloaded or evaluated. To test an authorised set, prepare one fixed product category under local data/ or outside this repository. Obtain all images directly under their applicable terms. Record the dataset version, source, licence restrictions and any required citation in manifest.json. Confirm permission for local model fitting and retention before accepting those terms in the command.

Each record needs a relative path, label, split and acquisition group. This excerpt shows the format. Extend it to at least eight training normals plus both normal and defective examples in each of validation and test. The maximum is 512 records. Supply aligned binary masks for all anomalies in a split to obtain its localisation IoU. Missing masks produce a null value.

~~~json
{
  "id": "your-dataset-version",
  "source": "your acquisition record or dataset URL and citation",
  "license": "your applicable use and retention terms",
  "category": "your product category",
  "records": [
    {"path":"part-01.png","label":"normal","split":"train","group":"batch-a"},
    {"path":"part-21.png","label":"normal","split":"validation","group":"batch-b"},
    {"path":"part-41.png","label":"scratch","split":"test","group":"batch-c","mask":"mask-41.png"}
  ]
}
~~~

~~~sh
python -m ml.local data/manifest.json --accept-terms --output runs/private
~~~

The offline runner checks image format and dimensions, path boundaries, near duplicates and acquisition groups. It fits both methods exclusively on the private normals, freezes both thresholds on private validation data and writes separate checkpoints plus private-report.json. It makes no network requests. Keep the images, fitted weights, manifest and all reports private. Nothing is registered in the demo. The adapter was tested with generated fixtures only.
