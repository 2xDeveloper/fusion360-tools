# Fusion 360 tools

[![tests](https://github.com/2xDeveloper/fusion360-tools/actions/workflows/tests.yml/badge.svg)](https://github.com/2xDeveloper/fusion360-tools/actions/workflows/tests.yml)

Python scripts for Autodesk Fusion that draw 3D-printed cases from a list of measurements, plus two tools for working faster. Change a number, run the script again, and the part fits a different board.

![A two-part case for a small board, a round case with a deep pocket, and a small clip](docs/parts.png)

## Parts

| Script | What it draws |
|---|---|
| [`BoardCase`](parts/BoardCase/BoardCase.py) | A two-part case for a small board with a screen: window, USB-C slot, vents, button holes and a key ring loop. |
| [`RoundMagnetCase`](parts/RoundMagnetCase/RoundMagnetCase.py) | A round case for a round display board, with a pocket for a magnet ring in the back. |
| [`MirrorClip`](parts/MirrorClip/MirrorClip.py) | A clip that holds a sheet of two-way mirror against a thin monitor. |

## Tools

| Tool | What it does |
|---|---|
| [`ExportBodies`](tools/ExportBodies/ExportBodies.py) | Saves every visible body in the design as its own STL file. |
| [`LiveBridge`](tools/LiveBridge/LiveBridge.py) | An add-in that takes commands over HTTP, so other programs on the same computer can draw in Fusion. |

## How it works

- **Sizes come first.** Every script starts with the measurements of the real thing and the gaps around it. The outside of the case follows from those.
- **Parts are drawn to print without supports.** In `BoardCase` the seam runs through the middle of the USB-C port, so each half gets an open notch and not a hole with a roof.
- **The clip pinches at the mouth.** The arms of `MirrorClip` are parallel and only lean in over the last 3.5 mm. The script checks the numbers first and stops if the arms would touch.
- **LiveBridge has two sides.** Fusion's API only works on its main thread, but a web server needs its own. The server thread queues a command, fires a custom event and waits. Fusion runs the command on the main thread and wakes the server with the answer. It only listens on `127.0.0.1` and asks for a header that web pages can't send.

## Use a script

1. In Fusion, press `Shift+S` to open Scripts and Add-Ins.
2. Click the plus sign and pick the folder of a script, for example `parts/BoardCase`.
3. Run it. It opens a new design, so your other work stays as it is.

To change a part, edit the numbers at the top of its script and run it again.

With the `LiveBridge` add-in running, try this from a terminal:

```bash
python tools/LiveBridge/client.py new_design
python tools/LiveBridge/client.py box width=40 depth=30 height=12 name=Base
```

## Tests

Fusion can't run inside a test, so [`tests/fake_adsk.py`](tests/fake_adsk.py) stands in for the parts of its API that these scripts use, and builds the shapes for real. The tests then measure them: every part is one solid piece, the halves of the case close without hitting each other, and the board, the magnet and a USB plug fit. The picture above was made from the same shapes.

```bash
pip install -r tests/requirements.txt
cd tests
python -m unittest
```

## Built with

Python, the Autodesk Fusion API, and for the tests shapely and manifold3d.
