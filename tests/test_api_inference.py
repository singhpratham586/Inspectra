import io

from PIL import Image

from services.api import inference


def test_preview_model_decisions_and_native_geometry():
    normal = inference.preview("normal")
    defect = inference.preview("defect")
    quality = inference.preview("quality")
    assert [r["decision"] for r in (normal, defect, quality)] == ["pass", "fail", "review"]
    assert "blur" in quality["quality"]
    assert defect["regions"]
    overlay = Image.open(io.BytesIO(inference.public_heatmap("scratch").body))
    assert overlay.size == (defect["width"], defect["height"])
    assert overlay.mode == "RGBA"
    x0, y0, x1, y1 = defect["regions"][0]
    assert overlay.getchannel("A").crop((x0, y0, x1, y1)).getbbox()
