"""Write the standalone offline demo to stdout, without loading any local data."""
from pathlib import Path
import sys


def bundle(root):
    html = (root / "demo.html").read_text(encoding="utf-8")
    scene = (root / "prism_scene.js").read_text(encoding="utf-8")
    license_text = (root / "LICENSE").read_text(encoding="utf-8")
    tag = '<script src="prism_scene.js"></script>'
    if html.count(tag) != 1 or "</script" in scene.lower() or "-->" in license_text:
        raise ValueError("Unexpected offline demo template or source")
    script = f"<!--\n{license_text}-->\n<script>\n{scene}\n</script>"
    return html.replace(tag, script)


if __name__ == "__main__":
    sys.stdout.buffer.write(bundle(Path(__file__).resolve().parents[1]).encode("utf-8"))
