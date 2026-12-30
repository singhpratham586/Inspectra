# Inspectra in five minutes

Open [the product overview](https://inspectra-zeta.vercel.app). The camera hero and optional 3D view illustrate the fixture. Scroll to **Inspection lab** for a fresh CPU prediction. Select **Scratch**, compare **Original** with **Heatmap**, then select **Blurred** to see why a high score can require review.

## 1. Follow a part through the station

[Launch the demo](https://inspectra-zeta.vercel.app/app/live?demo=1). Anonymous visitors receive separate workspaces. Pause the line, select **Restart** and press **Step** three times to examine each opening condition at your own pace.

| Capture | patch-v1 score | Expected decision | What to inspect |
| --- | ---: | --- | --- |
| Normal | 0.151 | Pass | Machining texture with no injected damage |
| Scratch | 0.722 | Fail | The mark between the two upper-right bolt holes |
| Blur | 0.747 | Review | Defocus makes the defect score unreliable |

The line is simulated. Each step runs the registered model, writes a new result and generates events. A stream restart keeps the history. The hosted line advances while clients are connected. The portable [sample PNG](media/sample-input.png) also works in **Inspect image**.

## 2. Make a review auditable

Pause, open **Review queue**, and select the scratch. Switch to **Split**, drag the divider, zoom and lower the opacity. Select **Fail**, enter the visual reason and save. Reload the browser and check **Activity**. The prediction and reviewer decision are separate records.

## 3. Choose a model

Open [Evaluation](https://inspectra-zeta.vercel.app/app/evaluation). Lower a threshold and watch false positives and recall on validation. Switch to **Locked test** to see frozen thresholds. Reconstruction misses five defects but localizes their boundaries more precisely on average. Discuss which error is more costly for a particular station.

In **Model registry**, turn on **Run in shadow** for recon-v1. Inspect a new part with the active model. Check the shadow output and disagreement count. As sandbox owner, check validation, then use **Promote** and **Approve promotion** on the candidate. Run another frame and verify its recorded version. Use **Roll back** and **Confirm rollback** on patch-v1. This changes only the simulated assignment in this workspace.

## 4. Investigate the camera

With patch-v1 active, restart the stream with shift off. Run 20 frames at 4× and pause. Compare **Monitoring** with a second batch under **Simulate lighting shift**. The most recent 20 frames enter the score comparison. **Investigate** links the synthetic sensor readings and procedures to individual frames. The correlation cannot establish a physical fault. The [API guide](api.md#recorded-shift-study) gives the exact controlled experiment.

## 5. Train a candidate on the live demo

Open [Training](https://inspectra-zeta.vercel.app/app/training). Use the existing 64 normal parts, or first approve a rights-cleared, aligned normal image under **Datasets**. Choose **Reconstruction → Start training** to watch 18 optimization epochs. **Patch memory → Start fitting** builds a bank of normal features. Open **Run log** to follow progress. A refresh resumes the view.

Compare validation F1, recall and cutoff on the 80 validation images. Choose **Inspect with model**, select **Scratch** and run an inspection. Check the recorded model ID against **View registry**. The station assignment changes only after owner approval. New versions have no locked test results. If shared capacity is full, try again later or use [local setup](../README.md#local-setup).

## 6. Train on your own images

1. Open [Upload dataset](https://inspectra-zeta.vercel.app/app/datasets?import=1), name the product and choose **Create dataset**. Pick 8–128 distinct, defect-free normal photos. Use **Files** or **Folder** under **Normal images**. Keep the product, angle, framing and lighting consistent. Select only a single class per group. A folder picker may include subfolders.
2. The browser accepts PNG, JPEG and WebP stills up to 3.75 MiB each, 64–4096 pixels per side and 8 MP. Images are uploaded in batches, oriented and converted to 128 × 128 grayscale. Duplicate normalized pixels are rejected within a dataset. Check the thumbnails and remove mistakes. Earlier accepted batches remain available on refresh.
3. If you leave **Validation normals** empty, the app holds out 20% of the normals, rounded up. For a separate validation set, add 2–32 normal images from another capture session. Optionally add 1–32 known defects to **Validation defects**. Neither validation group contributes to fitted weights.
4. Review the counts and choose **Freeze dataset → Confirm split**. Then choose **Train on dataset**. Check the dataset name before starting a patch memory fit or an 18-epoch reconstruction run. A custom run uses only that version of your dataset. The benchmark images and approved flange references stay separate.
5. Use **Inspect with model** to score a reserved image or **Upload image** to inspect a new part. Check the heatmap, score, threshold and model ID. The registry lets you repeat validation. A small validation set can give unreliable estimates. With no labelled defects, only false alarms and the cutoff are available for evaluation.

Each demo supports two datasets and four experiments during its 24-hour session. You can delete a dataset until a job references it. To clear trained versions and their evidence, choose **Settings → Reset demo → Delete my demo**. This removes only that workspace and its associated evidence. Keep your source files and avoid uploading confidential factory material.
