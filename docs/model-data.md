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

