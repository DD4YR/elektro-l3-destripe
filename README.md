# Elektro-L3 RDAS destriper

[Deutsche Version](README.de.md)

Removes the fixed vertical stripes from Elektro-L3 MSU-GS VIS images received via RDAS and decoded with
[SatDump](https://github.com/SatDump/SatDump). On request it then runs
[rdas_layer_aligner](https://github.com/Digitelektro/rdas_layer_aligner) by Digitelektro on the corrected images.

![Before and after](images/before_after.png)

*Sahara, 2026-12-28 12:59 UTC, original scale. The section lies entirely in VIS1, and this day was not used for the
VIS1 tables. For display only, the channels were registered, the contrast was stretched and the image was turned north
up.*

## What it does

1. Checks that the reception is complete, unprocessed and from Elektro-L3.
2. Writes corrected copies of the six VIS images to a **new** folder. Your original images are only read.
3. With `--aligner`: runs rdas_layer_aligner on the copies, then exits.

You open the aligned product in SatDump yourself. This program does not create composites.

Every sensor column has its own small brightness error. It is removed with fixed tables, pixel by pixel:
`value = black + (DN - black - offset) / gain`. There is no smoothing, so no sharpness is lost.

## Calibration tables: validity

- **Satellite:** the tables are valid for **Elektro-L3 only**. Other satellites have other sensors and need their own
  tables.
- **Measured in December 2026:** the column errors come from the 12:59 UTC receptions of 16, 19, 22 and 25 December. The
  seam between VIS1 and VIS2 was matched with receptions from seven days between 19 and 29 December.
- **Check again in spring:** all of these receptions have the same satellite orientation. After the satellite's seasonal
  180-degree rotation in spring, the tables must be checked again and may have to be measured again.

## Installation

Needs Python 3 with NumPy and Pillow, about 1.5 GB of free memory and 3 GB of free disk space.

Linux:

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Windows (PowerShell, in the project folder):

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The aligner is **not included**. For aligned images, build it as described in
[its repository](https://github.com/Digitelektro/rdas_layer_aligner). Its instructions currently cover a Linux-style
build only.

## Usage

Give the reception folder that contains `MSUGS_VIS1` and `MSUGS_VIS2`.

Linux:

```sh
.venv/bin/python elektro_l3_destripe.py "path/to/reception" --aligner path/to/rdas_layer_aligner/build/rdas_aligner
```

Windows (PowerShell), stripes only:

```powershell
.\.venv\Scripts\python.exe elektro_l3_destripe.py "path\to\reception"
```

The result is written to `<reception>_destriped` next to the reception. A different folder can be given as the second
argument. It must not exist yet.

With the aligner, open `MSUGS_VIS_Aligned/product.cbor` from the output folder in SatDump.
**Without `--aligner` only the stripes are removed.** The channels are then still shifted against each other, and a
colour composite will not fit.

| Option | Meaning |
| --- | --- |
| `--aligner PROGRAM` | path to the `rdas_aligner` program |
| `--aligner-dir FOLDER` | folder with the aligner's `config.json`, if it is not found automatically |
| `--skip-sensor-check` | skip the Elektro-L3 check, only if you are sure about the satellite |

**"NOTE: no config.json found next to the aligner":** The aligner needs its `config.json` in the folder it runs in. This
program looks for it next to `rdas_aligner` and one folder above.

- **Harmless** if the program ends with `Done.` This is the case, for example, if `--aligner` points to a start script
  that changes to the right folder itself.
- **Use `--aligner-dir`** if the aligner then fails (exit code 3). Give the folder that contains the aligner's
  `config.json`, usually the main folder of rdas_layer_aligner: `--aligner-dir path/to/rdas_layer_aligner`

Exit codes: 0 = finished, 1 = nothing written because of an error, 2 = wrong command line, 3 = images corrected, but the
aligner failed.

## Checks

The program stops with a message if files are missing or damaged, if an image is not 6004 x 17200 pixels in 16-bit
greyscale, or if the images were already corrected.

SatDump may only write "ELEKTRO-L" without a number into `dataset.json`. The program therefore also compares the dark
pattern of the sensor with the tables. At night, stray light can make this check impossible.

## Known limits

- **Channel 1 in dark areas:** near the day/night line there is little or no improvement, and very dark areas can even
  get slightly worse. The dark level of the sensor drifts during the day, but the tables only know its state at
  12:59 UTC.
- The tables are only valid for a certain satellite and period, see [validity](#calibration-tables-validity).
- Weak wide bands can remain in some places.
- **Seam between VIS1 and VIS2:** the brightness step is corrected with fixed values. Small differences can remain,
  mainly in channel 3, depending on the time of day and the ground.
- Infrared channels are not processed.

Remaining stripes in percent of the image brightness, original -> corrected. Measured on 18 daytime receptions
(05:59 to 18:59 UTC) of 26 and 28 December 2026. These days were not used for the column errors, only for matching the
seam:

| Brightness above dark level | Channel 1 | Channel 2 | Channel 3 |
| --- | --- | --- | --- |
| over 100 DN | 1.05 -> 0.35 | 1.27 -> 0.13 | 1.60 -> 0.28 |
| 30 to 100 DN | 1.42 -> 0.52 | 1.54 -> 0.27 | 2.85 -> 0.64 |
| 10 to 30 DN | 2.90 -> 2.59 | 3.21 -> 1.08 | 6.93 -> 2.95 |

## What has been tested

Tested on Ubuntu 24.04 with Python 3.12, NumPy 1.26 and Pillow 10.2, unless stated otherwise:

- Destriping of one complete reception. All six images are pixel-identical to those of the script this program is based
  on. That script's output went through the real aligner and SatDump successfully.
- This program together with the real aligner, with the same reception on 30 December 2026: exit code 0, all four aligned
  files were written.
- Windows with Python 3.12.6, without the aligner: quick tests passed, and all six corrected images of the same reception
  are pixel-identical to those from Linux.
- Sensor check with a daytime, an evening and a midnight reception. Mirrored and already corrected images were refused.
- Error messages for missing, damaged and unsuitable files.

**Not tested:**

- **The aligner on Windows.** Only the destriping was tested there.
- Receptions made with an unmodified SatDump. All test data came from a station with a bladeRF and FPGA demodulation.
- Refusal of real images from other satellites, as none were available.
- macOS and other Python, NumPy or Pillow versions.

Quick tests without satellite data:

```sh
.venv/bin/python -m unittest discover tests
```

Windows (PowerShell):

```powershell
.\.venv\Scripts\python.exe -m unittest discover tests
```

## Thanks

- **Digitelektro** for [rdas_layer_aligner](https://github.com/Digitelektro/rdas_layer_aligner) and
  [FPGA-Demod](https://github.com/Digitelektro/FPGA-Demod)
- **The SatDump developers** for [SatDump](https://github.com/SatDump/SatDump)

This is an independent project. It does not contain any software from these projects.

## License

[MIT](LICENSE). rdas_layer_aligner and SatDump have their own licenses.
