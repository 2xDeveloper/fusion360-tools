"""Runs the part scripts and measures what comes out. All sizes in millimeters."""

import importlib.util
import unittest
from pathlib import Path

import manifold3d

import fake_adsk

ROOT = Path(__file__).resolve().parent.parent


def load(path):
    app = fake_adsk.install()
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, app


def run_part(name):
    module, app = load(ROOT / 'parts' / name / (name + '.py'))
    module.run(None)
    message = app.userInterface.messages[-1]
    if 'could not be built' in message:
        raise AssertionError(message)
    return module, app.activeProduct.rootComponent


def solid_mm(component):
    """The one body of a component, scaled to millimeters."""
    assert component.bRepBodies.count == 1, 'expected one body'
    solid = component.bRepBodies[0].solid.scale((10, 10, 10))
    assert len(solid.decompose()) == 1, 'the part has loose pieces'
    return solid


def size(solid):
    x1, y1, z1, x2, y2, z2 = solid.bounding_box()
    return x2 - x1, y2 - y1, z2 - z1


def overlap(a, b):
    return (a ^ b).volume()


class RoundMagnetCaseTest(unittest.TestCase):
    def test_board_and_magnet_fit(self):
        part, root = run_part('RoundMagnetCase')
        case = solid_mm(root)
        width = part.MAGNET_DIAMETER + part.MAGNET_DIAMETER_GAP + 2 * part.WALL
        self.assertAlmostEqual(size(case)[0], width, delta=0.05)

        magnet = manifold3d.Manifold.cylinder(part.MAGNET_THICKNESS, part.MAGNET_DIAMETER / 2)
        board_floor = part.MAGNET_THICKNESS + part.MAGNET_DEPTH_GAP + part.FLOOR_BETWEEN
        board = manifold3d.Manifold.cylinder(part.BOARD_HEIGHT, part.BOARD_DIAMETER / 2).translate((0, 0, board_floor))
        self.assertAlmostEqual(overlap(case, magnet), 0, places=3)
        self.assertAlmostEqual(overlap(case, board), 0, places=3)


class MirrorClipTest(unittest.TestCase):
    def test_clip_only_pinches_at_the_mouth(self):
        part, root = run_part('MirrorClip')
        clip = solid_mm(root)
        self.assertAlmostEqual(size(clip)[0], part.REACH, places=3)
        self.assertAlmostEqual(size(clip)[1], part.WIDTH, places=3)

        # The sheets of mirror and monitor, pushed in until they meet the braces.
        inside = part.BACK + part.CORNER
        middle = clip.bounding_box()[2] + part.ARM + part.FIT_GAP / 2
        sheets = manifold3d.Manifold.cube((60, 100, part.STACK)).translate((inside, -50, middle))
        behind_mouth = manifold3d.Manifold.cube((part.REACH - part.LEAD_IN - inside, 200, 200))
        behind_mouth = behind_mouth.translate((inside, -100, -100))
        self.assertGreater(overlap(clip, sheets), 0)
        self.assertAlmostEqual(overlap(clip ^ behind_mouth, sheets), 0, places=3)

    def test_bad_sizes_are_refused(self):
        part, _ = run_part('MirrorClip')
        part.PINCH_PER_ARM = 4
        with self.assertRaises(ValueError):
            part.check_sizes()


class BoardCaseTest(unittest.TestCase):
    def setUp(self):
        self.part, root = run_part('BoardCase')
        self.bottom, top = (solid_mm(component) for component in root.children)
        # Turn the printed top over and set it on the seam.
        self.top = top.rotate((0, 180, 0)).translate((0, 0, self.part.OUTER_HEIGHT))

    def test_closed_size(self):
        closed = self.bottom + self.top
        self.assertAlmostEqual(size(closed)[0], self.part.OUTER_WIDTH, places=2)
        self.assertAlmostEqual(size(closed)[2], self.part.OUTER_HEIGHT, places=2)

    def test_halves_close_without_touching_inside(self):
        self.assertAlmostEqual(overlap(self.bottom, self.top), 0, places=3)

    def test_board_fits(self):
        part = self.part
        board = manifold3d.Manifold.cube((part.BOARD_WIDTH, part.BOARD_LENGTH, part.BOARD_HEIGHT))
        board = board.translate((-part.BOARD_WIDTH / 2, -part.BOARD_LENGTH / 2, part.WALL + part.BOARD_GAP))
        self.assertAlmostEqual(overlap(self.bottom + self.top, board), 0, places=3)

    def test_usb_plug_goes_through(self):
        part = self.part
        plug = manifold3d.Manifold.cube((part.USB_WIDTH - 0.1, 10, part.USB_HEIGHT - 0.1), True)
        plug = plug.translate((0, -part.OUTER_LENGTH / 2, part.SEAM))
        self.assertAlmostEqual(overlap(self.bottom + self.top, plug), 0, places=3)


if __name__ == '__main__':
    unittest.main()
