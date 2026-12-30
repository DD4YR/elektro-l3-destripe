#!/usr/bin/env python3
"""Remove the fixed vertical stripes from Elektro-L3 MSU-GS VIS images decoded by SatDump.

Reads the six original images of one RDAS reception, writes corrected copies to a new
folder and optionally runs rdas_layer_aligner on them. The originals are only read.
"""
import argparse
import errno
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None       # the images are large, but their size is checked first

CALIBRATION = Path(__file__).resolve().parent / "calibration" / "Elektro-L3"
WIDTH, HEIGHT = 6004, 17200
CALIBRATION_ROWS = 512              # calibration rows at the top stay unchanged
SPACE_ROWS = slice(16200, 16800)    # rows that normally look into space
SATURATED = 1023 * 64               # 10-bit samples are stored multiplied by 64
MIN_MATCH = 0.7                     # Elektro-L3 test receptions reached 0.91 or more
MIN_FREE_BYTES = 3 * 1000**3

EXIT_ERROR, EXIT_ALIGNER = 1, 3


class Problem(Exception):
    """Expected problem, shown to the user without a traceback."""


def image_path(folder, half, channel):
    return folder / f"MSUGS_VIS{half}" / f"MSUGS-VIS-{channel}.png"


def images():
    return [(half, channel) for half in (1, 2) for channel in (1, 2, 3)]


def load_tables():
    tables = {}
    for half, channel in images():
        name = f"VIS{half}_CH{channel}"
        try:
            with np.load(CALIBRATION / f"{name}_offset.npz") as f:
                offset, black = f["offset"], float(f["black"])
            with np.load(CALIBRATION / f"{name}_gain_final_test.npz") as f:
                gain = f["gain"]
        except (OSError, KeyError, ValueError) as e:
            raise Problem(f"Calibration table {name} is missing or damaged: {e}")
        if (offset.shape != (WIDTH,) or gain.shape != (WIDTH,) or not np.isfinite(offset).all()
                or not np.isfinite(gain).all() or not (gain > 0).all() or not np.isfinite(black)):
            raise Problem(f"Calibration table {name} has unexpected content")
        tables[half, channel] = offset, black, gain
    return tables


def check_header(path):
    """Size and bit depth straight from the PNG header."""
    try:
        with open(path, "rb") as f:
            head = f.read(26)
    except OSError as e:
        raise Problem(f"Cannot read {path}: {e.strerror}")
    if len(head) < 26 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise Problem(f"Not a PNG image: {path}")
    width, height, depth, colour = struct.unpack(">IIBB", head[16:26])
    if (width, height) != (WIDTH, HEIGHT):
        raise Problem(f"{path} has {width} x {height} pixels, expected {WIDTH} x {HEIGHT}.\n"
                      "Only complete, unprocessed Elektro-L3 RDAS receptions are supported.")
    if (depth, colour) != (16, 0):
        raise Problem(f"{path} is not a 16-bit greyscale image. Please use the original SatDump output.")


def load_image(path):
    try:
        with Image.open(path) as im:
            raw = np.asarray(im).astype(np.uint16)
    except (OSError, SyntaxError, ValueError) as e:
        raise Problem(f"Image is damaged or incomplete: {path} ({e})")
    if raw.shape != (HEIGHT, WIDTH):
        raise Problem(f"Unexpected image layout: {path}")
    return raw


def check_recording(source):
    if not source.is_dir():
        raise Problem(f"Not a folder: {source}")
    for half in (1, 2):
        for path in [image_path(source, half, c) for c in (1, 2, 3)] + [source / f"MSUGS_VIS{half}" / "product.cbor"]:
            if not path.is_file():
                raise Problem(f"File not found: {path}\nPlease give the reception folder that contains "
                              "MSUGS_VIS1 and MSUGS_VIS2.")
    info = source / "dataset.json"
    if info.is_file():
        try:
            satellite = str(json.loads(info.read_text(encoding="utf-8")).get("satellite", ""))
        except (OSError, ValueError, AttributeError):
            satellite = ""
        name = re.sub(r"[^A-Z0-9]", "", satellite.upper())
        # SatDump may only write "ELEKTRO-L", so the number is checked with the sensor pattern
        if name and name not in ("ELEKTROL", "ELEKTROL3"):
            raise Problem(f"dataset.json names the satellite '{satellite}'. The tables are only valid for Elektro-L3.")
    for half, channel in images():
        check_header(image_path(source, half, channel))


def fine_pattern(profile):
    smooth = np.convolve(profile, np.ones(31) / 31, mode="valid")
    return profile[15:-15] - smooth


def sensor_match(raw, offset):
    """Correlation of the dark pattern seen in space with the table, None if there is no dark sky."""
    space = raw[SPACE_ROWS, 4:] / 64
    level = np.median(space, axis=1)
    space = space[(level > 20) & (level < 60)]
    if len(space) < 50:
        return None
    a, b = fine_pattern(np.minimum(space, 80).mean(axis=0)), fine_pattern(offset[4:].astype(float))
    return float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 else 0.0


def check_content(source, tables, skip_sensor_check):
    matches = []
    for half, channel in images():
        path = image_path(source, half, channel)
        raw = load_image(path)
        if np.any(raw & 63):
            raise Problem(f"{path} does not contain original 10-bit samples.\n"
                          "It was probably corrected or edited already. Please use the original SatDump output.")
        match = sensor_match(raw, tables[half, channel][0])
        if match is not None:
            matches.append(match)
    if skip_sensor_check:
        print("WARNING: sensor check skipped. The result is only valid for Elektro-L3.")
        return
    hint = "Use --skip-sensor-check only if you are sure that this is Elektro-L3."
    if len(matches) < 4:
        raise Problem("The sensor could not be identified, probably because of stray light at night.\n" + hint)
    match = float(np.median(matches))
    if match < MIN_MATCH:
        raise Problem(f"The sensor pattern does not match Elektro-L3 (match {match:.2f}, needed {MIN_MATCH}).\n"
                      "This is probably another satellite or a changed sensor readout. " + hint)
    print(f"Sensor pattern matches Elektro-L3 ({match:.2f})")


def correct(raw, offset, black, gain):
    """value = black + (DN - black - offset) / gain, every pixel on its own (no smoothing)."""
    out = np.empty_like(raw)
    for y in range(0, HEIGHT, 256):
        block = raw[y:y + 256]
        a = block.astype(np.float32) / 64
        a = black + (a - black - offset) / gain
        new = np.clip(np.rint(a * 64), 1, 65471).astype(np.uint16)
        keep = (block == 0) | (block >= SATURATED)
        new[keep] = block[keep]
        out[y:y + 256] = new
    out[:CALIBRATION_ROWS] = raw[:CALIBRATION_ROWS]
    return out


def check_output(source, target):
    if target.exists():
        raise Problem(f"Output folder already exists, nothing was changed: {target}")
    if source == target or source in target.parents:
        raise Problem("The output folder must be outside the reception folder.")
    if not target.parent.is_dir():
        raise Problem(f"Folder does not exist: {target.parent}")
    if shutil.disk_usage(target.parent).free < MIN_FREE_BYTES:
        raise Problem(f"Less than 3 GB free in {target.parent}")


def destripe(source, target, tables):
    # Work in a temporary folder, so that the output folder only ever appears complete
    work = Path(tempfile.mkdtemp(prefix=target.name + ".partial-", dir=target.parent))
    try:
        for half in (1, 2):
            folder = work / f"MSUGS_VIS{half}"
            folder.mkdir()
            shutil.copyfile(source / folder.name / "product.cbor", folder / "product.cbor")
        if (source / "dataset.json").is_file():
            shutil.copyfile(source / "dataset.json", work / "dataset.json")
        for half, channel in images():
            result = correct(load_image(image_path(source, half, channel)), *tables[half, channel])
            Image.fromarray(result).save(image_path(work, half, channel), compress_level=3)
            print(f"VIS{half} channel {channel} corrected", flush=True)
        os.chmod(work, 0o755)
        if target.exists():
            raise Problem(f"Output folder was created by someone else meanwhile: {target}")
        work.rename(target)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)     # only our own temporary folder
        raise


def find_aligner(program, folder):
    program = Path(program).expanduser().resolve()
    if not program.is_file():
        raise Problem(f"Aligner not found: {program}")
    if folder:
        folder = Path(folder).expanduser().resolve()
        if not folder.is_dir():
            raise Problem(f"Aligner folder not found: {folder}")
        return program, folder
    # The aligner reads ./config.json, so it has to run in the folder that contains it
    for candidate in (program.parent, program.parent.parent):
        if (candidate / "config.json").is_file():
            return program, candidate
    print("NOTE: no config.json found next to the aligner. If alignment fails, use --aligner-dir.")
    return program, program.parent


def run_aligner(program, folder, target):
    arguments = [str(program), "-s", "L3", "-d", str(target), "-m", "generate"]
    print(f"Running {program.name} ...", flush=True)
    try:
        code = subprocess.run(arguments, cwd=folder).returncode
    except OSError as e:
        if e.errno != errno.ENOEXEC or os.name == "nt":
            raise Problem(f"Could not start the aligner: {e}")
        code = subprocess.run(["/bin/sh", *arguments], cwd=folder).returncode   # script without #! line
    aligned = target / "MSUGS_VIS_Aligned"
    wanted = ["product.cbor"] + [f"MSUGS-VIS-{c}.png" for c in (1, 2, 3)]
    missing = [n for n in wanted if not (aligned / n).is_file() or (aligned / n).stat().st_size == 0]
    if code != 0 or missing:
        raise Problem(f"The aligner failed (exit code {code}, missing files: {', '.join(missing) or 'none'})")
    return aligned / "product.cbor"


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")    # odd characters in paths on Windows consoles
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("reception", help="reception folder with MSUGS_VIS1 and MSUGS_VIS2")
    p.add_argument("output", nargs="?", help="new output folder (default: <reception>_destriped)")
    p.add_argument("--aligner", metavar="PROGRAM", help="path to the rdas_aligner program")
    p.add_argument("--aligner-dir", metavar="FOLDER", help="folder with the aligner's config.json, if not found automatically")
    p.add_argument("--skip-sensor-check", action="store_true", help="do not check that the images are from Elektro-L3")
    args = p.parse_args()
    try:
        source = Path(args.reception).expanduser().resolve()
        target = (Path(args.output).expanduser() if args.output
                  else source.with_name(source.name + "_destriped")).resolve()
        if args.aligner_dir and not args.aligner:
            raise Problem("--aligner-dir needs --aligner")
        check_recording(source)
        check_output(source, target)
        aligner = find_aligner(args.aligner, args.aligner_dir) if args.aligner else None
        tables = load_tables()
        print("Checking the images ...", flush=True)
        check_content(source, tables, args.skip_sensor_check)
        destripe(source, target, tables)
    except (Problem, OSError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return EXIT_ERROR
    print(f"Corrected images: {target}")
    if aligner is None:
        print("\n*** NOT ALIGNED: no aligner given, only the stripes were removed. ***\n"
              "The channels are still shifted against each other, so a colour composite will not fit.\n"
              "Use --aligner with https://github.com/Digitelektro/rdas_layer_aligner")
        return 0
    try:
        product = run_aligner(*aligner, target)
    except (Problem, OSError) as e:
        print(f"ERROR: {e}\nThe corrected images are complete and were kept: {target}", file=sys.stderr)
        return EXIT_ALIGNER
    print(f"Done. Open this file in SatDump: {product}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
