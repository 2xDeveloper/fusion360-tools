"""Round case for a small round display board with a magnet ring on the back.

The board drops into a pocket on the top. A MagSafe-size magnet ring presses into a pocket on the back, with a thin
floor between the two. Everything is a circle, so it prints without supports.

Fusion works in centimeters. All sizes below are in millimeters.
"""

import traceback

import adsk.core
import adsk.fusion

# Board
BOARD_DIAMETER = 50.0
BOARD_HEIGHT = 18.0
BOARD_RADIAL_GAP = 0.60
BOARD_DEPTH_GAP = 0.80

# Magnet ring. The pocket is only 0.1 mm bigger per side, so the ring stays in without glue.
MAGNET_DIAMETER = 63.5
MAGNET_THICKNESS = 7.1
MAGNET_DIAMETER_GAP = 0.20
MAGNET_DEPTH_GAP = 0.20

# Case
WALL = 2.0
FLOOR_BETWEEN = 1.5
TOP_RIM = 1.0


def mm(value):
    return adsk.core.ValueInput.createByReal(value / 10.0)


def cylinder(component, z, diameter, height, operation, name):
    """A round boss or pocket that starts at height z."""
    plane = component.xYConstructionPlane
    if z > 0:
        plane_input = component.constructionPlanes.createInput()
        plane_input.setByOffset(plane, mm(z))
        plane = component.constructionPlanes.add(plane_input)
    sketch = component.sketches.add(plane)
    sketch.sketchCurves.sketchCircles.addByCenterRadius(adsk.core.Point3D.create(0, 0, 0), diameter / 20.0)
    feature = component.features.extrudeFeatures.addSimple(sketch.profiles.item(0), mm(height), operation)
    feature.name = name
    return feature


def build(component):
    new_body = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
    cut = adsk.fusion.FeatureOperations.CutFeatureOperation

    board_pocket = BOARD_DIAMETER + 2 * BOARD_RADIAL_GAP
    board_depth = BOARD_HEIGHT + BOARD_DEPTH_GAP
    magnet_pocket = MAGNET_DIAMETER + MAGNET_DIAMETER_GAP
    magnet_depth = MAGNET_THICKNESS + MAGNET_DEPTH_GAP

    board_floor = magnet_depth + FLOOR_BETWEEN
    case_diameter = max(board_pocket, magnet_pocket) + 2 * WALL
    case_height = board_floor + board_depth + TOP_RIM

    outside = cylinder(component, 0, case_diameter, case_height, new_body, 'Outside')
    outside.bodies.item(0).name = 'Round case'
    cylinder(component, 0, magnet_pocket, magnet_depth, cut, 'Magnet pocket')
    # Runs a little past the top so no thin skin is left behind.
    cylinder(component, board_floor, board_pocket, board_depth + TOP_RIM + 0.2, cut, 'Board pocket')
    return case_diameter, case_height


def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        diameter, height = build(design.rootComponent)
        app.activeViewport.fit()
        ui.messageBox('Round case: {:.1f} mm wide, {:.1f} mm tall.'.format(diameter, height))
    except Exception:
        if ui:
            ui.messageBox('The case could not be built:\n\n' + traceback.format_exc())
