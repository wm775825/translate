"""Preserve Map 2/3 CCITT image streams in reversible TIFF containers.

English source-image extraction only.  Does not alter the PDF, translation,
progress, or existing assets.  PNG crops are temporary review derivatives.
"""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
import hashlib
import json

from PIL import Image
from pypdf import PdfReader
from pypdf.filters import CCITTFaxDecode


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "15 中华人民共和国下册（英文原书·缺第1章）.pdf"
TMP = ROOT / "tmp/volume15/main-visual"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_new_or_identical(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        assert path.read_bytes() == data, f"Refusing to overwrite differing file: {path}"
    else:
        path.write_bytes(data)


def main() -> None:
    reader = PdfReader(SOURCE)
    source_hash = sha(SOURCE.read_bytes())
    for number, page_number, directory_page, image_pages, caption in (
        (2, 77, 154, [52, 53], "Map 2. PRC: political (Wade-Giles romanization)"),
        (3, 79, 156, [54, 55], "Map 3. PRC: political (pinyin romanization)"),
    ):
        page = reader.pages[page_number - 1]
        obj = page["/Resources"]["/XObject"]["/Im0"].get_object()
        assert obj["/Subtype"] == "/Image"
        assert obj["/Filter"] == "/CCITTFaxDecode"
        assert obj["/BitsPerComponent"] == 1
        assert obj["/ColorSpace"] == "/DeviceGray"
        assert "/Decode" not in obj, "Explicit Decode array needs separate review."
        stream = obj._data
        params = obj["/DecodeParms"]
        width, height = int(obj["/Width"]), int(obj["/Height"])
        assert int(params["/K"]) == -1
        tiff = CCITTFaxDecode.decode(stream, params, height)
        asset = ROOT / f"第十五卷/assets/map-{number:02d}-source-p{page_number:03d}.tiff"
        with Image.open(BytesIO(tiff)) as image:
            image.load()
            assert image.size == (width, height)
            assert image.mode == "1"
            offsets = image.tag_v2[273]
            counts = image.tag_v2[279]
            strips = b"".join(tiff[o:o + c] for o, c in zip(offsets, counts))
            assert strips == stream
            assert int(image.tag_v2[259]) == 4
            pixel_hash = sha(image.tobytes())
            colors = image.getcolors()
            photometric = int(image.tag_v2[262])
            write_new_or_identical(asset, tiff)
            TMP.mkdir(parents=True, exist_ok=True)
            derivatives = {}
            boxes = {
                "NW": (0, 0, width // 2 + 100, height // 2 + 100),
                "NE": (width // 2 - 100, 0, width, height // 2 + 100),
                "SW": (0, height // 2 - 100, width // 2 + 100, height),
                "SE": (width // 2 - 100, height // 2 - 100, width, height),
                "bottom-page-numbers": (0, height - 400, width, height),
            }
            for label, box in boxes.items():
                target = TMP / f"map-{number:02d}-{label}-native-crop.png"
                output = BytesIO()
                image.crop(box).save(output, format="PNG")
                write_new_or_identical(target, output.getvalue())
                derivatives[label] = {"path": target.relative_to(ROOT).as_posix(), "crop_box": list(box)}
        manifest = {
            "source_file": SOURCE.name,
            "source_sha256": source_hash,
            "source_pdf_page": page_number,
            "directory_map_number": number,
            "directory_printed_page": directory_page,
            "position_printed_page_range": [directory_page, directory_page + 1],
            "image_printed_numbers": image_pages,
            "printed_page_mapping": "Native bottom crops visibly show image-internal pages " + ("52-53" if number == 2 else "54-55") + "; the original volume directory locates this map at " + str(directory_page) + ". These values are recorded separately; their discrepancy is not silently reconciled and no whole-volume page map is changed.",
            "caption": caption,
            "xobject_resource": "/Im0",
            "xobject_filter": "/CCITTFaxDecode",
            "xobject_color_space": "/DeviceGray",
            "bits_per_component": 1,
            "decode_parameters": {str(k): getattr(v, "value", int(v) if isinstance(v, int) else str(v)) for k, v in params.items()},
            "pixel_dimensions": [width, height],
            "mode": "1",
            "asset": asset.relative_to(ROOT).as_posix(),
            "asset_bytes": len(tiff),
            "asset_sha256": sha(tiff),
            "original_xobject_stream_bytes": len(stream),
            "original_xobject_stream_sha256": sha(stream),
            "tiff_strip_sha256": sha(strips),
            "tiff_strip_bytes_equal_original_xobject_stream": strips == stream,
            "tiff_compression_tag": 4,
            "tiff_photometric_interpretation": photometric,
            "decoded_pixels_sha256": pixel_hash,
            "decoded_pixel_counts": colors,
            "exact_encoded_stream_preserved": True,
            "resampled": False,
            "image_recompressed": False,
            "extraction": "pypdf.filters.CCITTFaxDecode.decode added a TIFF header to the unchanged original Group 4 encoded stream. Reopened with Pillow; checked the TIFF strip bytes are byte-for-byte identical to XObject._data. No JPEG conversion or image recompression.",
            "source_page_size_pt": [float(page.mediabox.width), float(page.mediabox.height)],
            "review_derivatives": derivatives,
            "note": "TIFF includes the complete source XObject image. The separately overlaid Cambridge Histories Online copyright footer is excluded. Source PDF unchanged.",
        }
        target = ROOT / f"data/volume15/map-{number:02d}-source.json"
        write_new_or_identical(target, (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        print(json.dumps({"map": number, "asset": manifest["asset"], "asset_sha256": manifest["asset_sha256"], "pixel_dimensions": manifest["pixel_dimensions"], "original_stream_sha256": manifest["original_xobject_stream_sha256"], "tiff_strip_identical": True}, ensure_ascii=False))


if __name__ == "__main__":
    main()
