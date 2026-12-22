"""Create three synthetic clips and an offline comparison report."""

from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys

import av
from PIL import Image, ImageDraw


def clip(path, variant):
    with av.open(str(path), "w") as output:
        stream = output.add_stream("libvpx", rate=12)
        stream.width, stream.height = 384, 216
        stream.pix_fmt = "yuv420p"
        stream.bit_rate = 350_000
        for step in range(24):
            image = Image.new("RGB", (384, 216), "#102440")
            draw = ImageDraw.Draw(image)
            draw.rectangle((0, 153, 384, 216), fill="#223b55")
            draw.line((0, 153, 384, 153), fill="#7795a2", width=2)
            for column in range(15, 384, 36):
                draw.line((column, 164, column - 12, 216), fill="#365474")
            draw.ellipse((301, 22, 339, 60), fill="#f9ce79")
            x = (50 + 4 * step) if variant == "parent" else (142 + 4 * step)
            if variant == "b":
                x += 44
            color = "#ecbd63" if variant != "b" else "#8be4c5"
            draw.ellipse((x - 21, 155, x + 36, 165), fill="#112133")
            draw.rounded_rectangle((x - 18, 102, x + 27, 153), 10, fill=color)
            draw.rectangle((x - 9, 115, x + 17, 137), fill="#1d3950")
            draw.ellipse((x + 4, 121, x + 9, 126), fill="#e4f5fb")
            draw.text((14, 14), {"parent":"PARENT", "a":"TAKE A", "b":"TAKE B"}[variant], fill="#e1edfb")
            for packet in stream.encode(av.VideoFrame.from_image(image)):
                output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="A new directory for synthetic media and review output")
    args = parser.parse_args()
    out = args.directory.resolve()
    out.mkdir(parents=True)
    project = out / "project"

    def run(*arguments):
        command = [sys.executable, "-m", "director", "--project-dir", str(project)]
        stdout = subprocess.check_output(command + [str(arg) for arg in arguments], encoding="utf-8")
        return json.loads(stdout) if stdout else None

    print("Creating synthetic demo project")
    run("create", "demo", "Moonlight delivery", "courtyard", "Across the courtyard")
    for name, seed in (("parent", 41), ("a", 42), ("b", 43)):
        media = out / f"{name}.webm"
        clip(media, name)
        asset = run("asset", "video", media)
        settings = out / f"{name}.json"
        settings.write_text(json.dumps({"source": "synthetic geometry", "demo_seed_label": seed, "fps": 12}), encoding="utf-8")
        args = [] if name == "parent" else ["--parent", "parent"]
        run("inspect", "courtyard", name if name == "parent" else f"take-{name}", asset, "--settings", settings, *args)
    run("approve", "take-a", "Demo reviewer", "--note", "Position and color continue across the boundary.")
    run("reject", "take-b", "Demo reviewer", "--note", "Position and color jump at the boundary.")
    run("approved", "--output", out / "approved.json")
    run("export", out / "history.json")
    print(run("report", out / "review"))


if __name__ == "__main__":
    main()
