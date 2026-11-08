"""Extract the original JPEG XObject for volume15 Map1 without resampling."""
from pathlib import Path
import hashlib
import json
from io import BytesIO

from PIL import Image
from pypdf import PdfReader

root = Path(__file__).resolve().parents[1]
source = root / "15 中华人民共和国下册（英文原书·缺第1章）.pdf"
asset = root / "第十五卷/assets/map-01-source-p031.jpg"
manifest_path = root / "data/volume15/map-01-source.json"
reader = PdfReader(source)
page = reader.pages[30]
xobject = page["/Resources"]["/XObject"]["/Im0"].get_object()
assert xobject["/Subtype"] == "/Image"
assert xobject["/Filter"] == "/DCTDecode"
original_stream = xobject._data
assert original_stream[:2] == b"\xff\xd8"
library_image = reader.pages[30].images[0]
with Image.open(BytesIO(original_stream)) as image:
    image.load()
    assert image.size == (1710, 1429)
    pixels_sha = hashlib.sha256(image.tobytes()).hexdigest()
    mode = image.mode
    convenience_pixels_differ = image.tobytes() != library_image.image.tobytes()
digest = hashlib.sha256(original_stream).hexdigest()
asset.parent.mkdir(parents=True, exist_ok=True)
if asset.exists():
    assert hashlib.sha256(asset.read_bytes()).hexdigest() == digest, "Existing asset differs; refusing overwrite."
else:
    asset.write_bytes(original_stream)
manifest = {
    "source_file": source.name,
    "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    "source_pdf_page": 31,
    "directory_map_number": 1,
    "directory_printed_page": 108,
    "printed_page_mapping": "Physical30 blank + physical31 complete landscape map correspond to original108—109 range; no visible Arabic number on map1 image.",
    "caption": "MAP 1. China's physical features",
    "xobject_resource": "/Im0",
    "xobject_filter": "/DCTDecode",
    "xobject_color_space": "/DeviceGray",
    "bits_per_component": 8,
    "pixel_dimensions": [1710, 1429],
    "mode": mode,
    "asset": asset.relative_to(root).as_posix(),
    "asset_bytes": len(original_stream),
    "asset_sha256": digest,
    "original_xobject_stream_sha256": digest,
    "decoded_pixels_sha256": pixels_sha,
    "exact_encoded_stream_preserved": True,
    "resampled": False,
    "jpeg_reencoded": False,
    "extraction": "Wrote original DCTDecode XObject encoded bytes unchanged; reopened JPEG and verified dimensions. Did not save page.images.data because that convenience export changes encoded JPEG bytes and decoded pixel values.",
    "pypdf_convenience_encoded_bytes_differ": library_image.data != original_stream,
    "pypdf_convenience_decoded_pixels_differ": convenience_pixels_differ,
    "source_page_size_pt": [float(page.mediabox.width), float(page.mediabox.height)],
    "note": "Image asset excludes the separately overlaid Cambridge Histories Online copyright footer; the source PDF remains unchanged.",
}
if manifest_path.exists():
    old = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert old == manifest, "Existing manifest differs; refusing overwrite."
else:
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(manifest, ensure_ascii=False, indent=2))
