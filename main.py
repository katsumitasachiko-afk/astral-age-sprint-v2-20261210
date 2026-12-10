"""Copy the video-derived contact sheet into the competition output directory."""

import os
from pathlib import Path
import shutil


def main():
    source = Path(__file__).resolve().with_name("keyframes.jpg")
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    if not output_dir.is_absolute():
        output_dir = source.parent / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / "entry.png"
    shutil.copyfile(source, output)
    output.chmod(0o644)
    print(output)


if __name__ == "__main__":
    main()
