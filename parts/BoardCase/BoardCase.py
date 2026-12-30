"""Two-part case for a small board with a screen, made from the size of the board.

Bottom: open box with vents and a lip that slides into the top half.
Top: open box with a screen window and a loop for a key ring. It lies face down, ready to print.

The seam runs through the middle of the USB-C port. Both halves get an open notch there, so nothing needs supports.
The numbers are for a 1.64 inch AMOLED board. Measure your own board and change them.

Fusion works in centimeters. All sizes below are in millimeters.
"""

import traceback

import adsk.core
import adsk.fusion

NEW_BODY = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
JOIN = adsk.fusion.FeatureOperations.JoinFeatureOperation
CUT = adsk.fusion.FeatureOperations.CutFeatureOperation

# Board, screen included
BOARD_WIDTH = 29.12
BOARD_LENGTH = 44.0
BOARD_HEIGHT = 9.6
BOARD_GAP = 0.3             # air on every side

# Case
WALL = 1.8
CORNER = 3.0
INSIDE_CORNER = 1.0         # small, so a board with square corners still drops in
SEAM = 6.0                  # height of the middle of the USB-C port
LIP_HEIGHT = 2.0
LIP_THICKNESS = 0.8
LIP_GAP = 0.15

# Openings
WINDOW_WIDTH = 24.0
WINDOW_LENGTH = 39.8
WINDOW_CORNER = 2.5
USB_WIDTH = 12.0            # room for the plug, not only the port
USB_HEIGHT = 5.8
BUTTONS_Y = -14.8           # reset and boot sit on the long sides, measured from the middle
BUTTON_HOLE = 2.0
VENTS = 5
VENT_WIDTH = 1.2
VENT_LENGTH = 18.0
VENT_SPACING = 3.6

# Key ring loop
LOOP_OUTSIDE = 11.0
LOOP_HOLE = 6.5
LOOP_HEIGHT = 4.0
LOOP_OVERLAP = 1.5          # how far the loop runs into the wall, so it does not hang on a thin edge

OUTER_WIDTH = BOARD_WIDTH + 2 * (BOARD_GAP + WALL)
OUTER_LENGTH = BOARD_LENGTH + 2 * (BOARD_GAP + WALL)
OUTER_HEIGHT = BOARD_HEIGHT + BOARD_GAP + 2 * WALL
TOP_AT_X = OUTER_WIDTH + 12.0


def value(mm):
    return adsk.core.ValueInput.createByReal(mm / 10.0)


def point(x, y):
    return adsk.core.Point3D.create(x / 10.0, y / 10.0, 0)


def new_part(root, name, x):
    transform = adsk.core.Matrix3D.create()
    transform.translation = adsk.core.Vector3D.create(x / 10.0, 0, 0)
    component = root.occurrences.addNewComponent(transform).component
    component.name = name
    return component


def sketch_at(component, z):
    plane = component.xYConstructionPlane
    if z > 0:
        plane_input = component.constructionPlanes.createInput()
        plane_input.setByOffset(plane, value(z))
        plane = component.constructionPlanes.add(plane_input)
    return component.sketches.add(plane)


def extrude(component, sketch, height, operation, name):
    profiles = adsk.core.ObjectCollection.create()
    for i in range(sketch.profiles.count):
        profiles.add(sketch.profiles.item(i))
    feature = component.features.extrudeFeatures.addSimple(profiles, value(height), operation)
    feature.name = name
    return feature


def rounded_rectangle(sketch, width, length, radius):
    """Four lines and four corner arcs around the middle of the sketch."""
    lines = sketch.sketchCurves.sketchLines
    arcs = sketch.sketchCurves.sketchArcs
    x, y = width / 2, length / 2
    ix, iy = x - radius, y - radius
    lines.addByTwoPoints(point(-ix, -y), point(ix, -y))
    arcs.addByCenterStartEnd(point(ix, -iy), point(ix, -y), point(x, -iy))
    lines.addByTwoPoints(point(x, -iy), point(x, iy))
    arcs.addByCenterStartEnd(point(ix, iy), point(x, iy), point(ix, y))
    lines.addByTwoPoints(point(ix, y), point(-ix, y))
    arcs.addByCenterStartEnd(point(-ix, iy), point(-ix, y), point(-x, iy))
    lines.addByTwoPoints(point(-x, iy), point(-x, -iy))
    arcs.addByCenterStartEnd(point(-ix, -iy), point(-x, -iy), point(-ix, -y))


def slab(component, z, inset, height, operation, name, corner=None):
    """The outline of the case, moved in by `inset` on every side."""
    sketch = sketch_at(component, z)
    rounded_rectangle(sketch, OUTER_WIDTH - 2 * inset, OUTER_LENGTH - 2 * inset, corner or CORNER - inset)
    return extrude(component, sketch, height, operation, name)


def box_cut(component, z, x1, y1, x2, y2, height, name):
    sketch = sketch_at(component, z)
    sketch.sketchCurves.sketchLines.addTwoPointRectangle(point(x1, y1), point(x2, y2))
    return extrude(component, sketch, height, CUT, name)


def side_openings(component, seam):
    """Half of the USB-C slot and of the two button holes, open toward the seam."""
    front = -OUTER_LENGTH / 2
    box_cut(component, seam - USB_HEIGHT / 2, -USB_WIDTH / 2, front - 1, USB_WIDTH / 2, front + WALL + 0.2,
            USB_HEIGHT, 'USB-C slot')
    side = OUTER_WIDTH / 2 + 1
    box_cut(component, seam - BUTTON_HOLE / 2, -side, BUTTONS_Y - BUTTON_HOLE / 2, side, BUTTONS_Y + BUTTON_HOLE / 2,
            BUTTON_HOLE, 'Button holes')


def build_bottom(root):
    part = new_part(root, 'Bottom', 0)
    lip_inset = WALL - LIP_THICKNESS

    slab(part, 0, 0, SEAM, NEW_BODY, 'Outside').bodies.item(0).name = 'Bottom'
    slab(part, SEAM, lip_inset, LIP_HEIGHT, JOIN, 'Lip')
    slab(part, WALL, WALL, SEAM + LIP_HEIGHT, CUT, 'Inside', INSIDE_CORNER)

    vents = sketch_at(part, 0)
    for i in range(VENTS):
        x = (i - (VENTS - 1) / 2) * VENT_SPACING
        vents.sketchCurves.sketchLines.addTwoPointRectangle(
            point(x - VENT_WIDTH / 2, -VENT_LENGTH / 2), point(x + VENT_WIDTH / 2, VENT_LENGTH / 2))
    extrude(part, vents, WALL, CUT, 'Vents')
    side_openings(part, SEAM)
    return part


def build_top(root):
    part = new_part(root, 'Top', TOP_AT_X)
    height = OUTER_HEIGHT - SEAM
    relief = WALL - LIP_THICKNESS - LIP_GAP

    slab(part, 0, 0, height, NEW_BODY, 'Outside').bodies.item(0).name = 'Top'

    loop = sketch_at(part, 0)
    middle = point(0, OUTER_LENGTH / 2 + LOOP_OUTSIDE / 2 - LOOP_OVERLAP)
    loop.sketchCurves.sketchCircles.addByCenterRadius(middle, LOOP_OUTSIDE / 20.0)
    extrude(part, loop, LOOP_HEIGHT, JOIN, 'Loop')
    hole = sketch_at(part, 0)
    hole.sketchCurves.sketchCircles.addByCenterRadius(middle, LOOP_HOLE / 20.0)
    extrude(part, hole, LOOP_HEIGHT, CUT, 'Loop hole')

    slab(part, WALL, WALL, height, CUT, 'Inside', INSIDE_CORNER)
    slab(part, height - LIP_HEIGHT - LIP_GAP, relief, height, CUT, 'Room for the lip')

    window = sketch_at(part, 0)
    rounded_rectangle(window, WINDOW_WIDTH, WINDOW_LENGTH, WINDOW_CORNER)
    extrude(part, window, WALL, CUT, 'Window')
    side_openings(part, height)
    return part


def build(root):
    if LIP_THICKNESS + LIP_GAP >= WALL:
        raise ValueError('The lip and its gap must be thinner than the wall.')
    if CORNER <= WALL:
        raise ValueError('CORNER must be bigger than WALL.')
    if WINDOW_WIDTH >= BOARD_WIDTH or WINDOW_LENGTH >= BOARD_LENGTH:
        raise ValueError('The window is bigger than the board, so the board would fall out.')
    build_bottom(root)
    build_top(root)


def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        build(design.rootComponent)
        app.activeViewport.fit()
        ui.messageBox('Case built: {:.1f} x {:.1f} x {:.1f} mm when closed.'.format(
            OUTER_WIDTH, OUTER_LENGTH, OUTER_HEIGHT))
    except Exception:
        if ui:
            ui.messageBox('The case could not be built:\n\n' + traceback.format_exc())
