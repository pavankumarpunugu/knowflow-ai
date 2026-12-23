"""Apply a guarded FastEmbed 0.10.0 text-only compatibility patch.

KnowFlow uses TextEmbedding only. FastEmbed 0.10.0 eagerly imports optional
image modules and a PIL-dependent type alias at package import time. This
patch removes those unused imports. It fails closed on an unexpected version
or upstream source layout so upgrades require a deliberate review.
"""
from importlib.metadata import distribution, version
from pathlib import Path

EXPECTED_VERSION = "0.10.0"
if version("fastembed") != EXPECTED_VERSION:
    raise SystemExit(f"Expected fastembed {EXPECTED_VERSION}; refusing to patch another version")

package = Path(distribution("fastembed").locate_file("fastembed"))
init_file = package / "__init__.py"
init_text = init_file.read_text()
if "from fastembed.image import ImageEmbedding" in init_text:
    init_file.write_text(
        '"""KnowFlow text-only FastEmbed entry point."""\n'
        "import importlib.metadata\n"
        "import os\n"
        'os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")\n'
        "from fastembed.text import TextEmbedding\n"
        '__version__ = importlib.metadata.version("fastembed")\n'
        '__all__ = ["TextEmbedding"]\n'
    )
elif not ('from fastembed.text import TextEmbedding' in init_text and '__all__ = ["TextEmbedding"]' in init_text):
    raise SystemExit("Unexpected FastEmbed initializer; refusing an unrecognized patch state")

types_file = package / "common" / "types.py"
types_text = types_file.read_text()
old_alias = "ImageInput: TypeAlias = PathInput | Image.Image"
if "from PIL import Image" in types_text and old_alias in types_text:
    types_text = types_text.replace("from PIL import Image\n", "")
    types_text = types_text.replace(old_alias, "ImageInput: TypeAlias = PathInput")
    types_file.write_text(types_text)
elif "from PIL import Image" in types_text or old_alias in types_text:
    raise SystemExit("Unexpected FastEmbed common.types layout; refusing an unrecognized patch state")

# This import is the exact API used by KnowFlow and must work without Pillow.
from fastembed import TextEmbedding  # noqa: E402,F401
print(f"FastEmbed {EXPECTED_VERSION} text-only compatibility patch verified")
