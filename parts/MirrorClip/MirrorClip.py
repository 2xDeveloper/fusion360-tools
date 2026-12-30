"""C-shaped clip that holds a sheet of mirror against a thin monitor.

The gap follows the measured thickness of mirror plus monitor. Both arms lean in a little at the mouth, so the clip
grips by itself. Print it lying on its flat C side, no supports. PETG bends without cracking.

All sizes are in millimeters.
"""

import traceback

import adsk.core
import adsk.fusion

STACK = 7.00            # measured thickness of mirror + monitor
FIT_GAP = 0.05          # added to the stack for the inside gap; raise it for a looser fit
PINCH_PER_ARM = 0.225   # how far each arm leans in at the mouth; raise it for a tighter grip
LEAD_IN = 3.50          # length of that lean

ARM = 1.60              # four 0.4 mm lines
BACK = 1.80
REACH = 14.00           # how far the arms reach over the edge
WIDTH = 14.00           # size along the edge

CORNER = 0.60           # 45 degree brace in the two inside corners
TIP_CHAMFER = 0.35      # takes the sharp edge off the visible tips


def check_sizes():
    gap = STACK + FIT_GAP
    if min(STACK, FIT_GAP, ARM, BACK, REACH, WIDTH, LEAD_IN, CORNER, TIP_CHAMFER) <= 0:
        raise ValueError('Every size must be greater than zero.')
    if gap - 2 * PINCH_PER_ARM <= 0:
        raise ValueError('The arms would touch at the mouth. Lower PINCH_PER_ARM.')
    if BACK + CORNER >= REACH - LEAD_IN:
        raise ValueError('REACH is too short for the back wall, the brace and the lead-in.')
    if CORNER * 2 >= gap:
        raise ValueError('CORNER is too big for this stack.')
    if TIP_CHAMFER >= ARM:
        raise ValueError('TIP_CHAMFER must be smaller than ARM.')


def side_profile():
    """The C shape as one closed outline. The mouth points to +X."""
    gap = STACK + FIT_GAP
    height = gap + 2 * ARM
    return [
        (0, 0),
        # bottom arm, out to the tip and back along the inside
        (REACH - TIP_CHAMFER, 0),
        (REACH, TIP_CHAMFER),
        (REACH, ARM + PINCH_PER_ARM),
        (REACH - LEAD_IN, ARM),
        # inside of the back wall with its two braces
        (BACK + CORNER, ARM),
        (BACK, ARM + CORNER),
        (BACK, ARM + gap - CORNER),
        (BACK + CORNER, ARM + gap),
        # top arm
        (REACH - LEAD_IN, ARM + gap),
        (REACH, ARM + gap - PINCH_PER_ARM),
        (REACH, height - TIP_CHAMFER),
        (REACH - TIP_CHAMFER, height),
        (0, height),
    ]


def build(component):
    check_sizes()
    sketch = component.sketches.add(component.xZConstructionPlane)
    sketch.name = 'C profile'
    points = [adsk.core.Point3D.create(x / 10.0, y / 10.0, 0) for x, y in side_profile()]
    lines = sketch.sketchCurves.sketchLines
    for i, start in enumerate(points):
        lines.addByTwoPoints(start, points[(i + 1) % len(points)])
    if sketch.profiles.count != 1:
        raise RuntimeError('The outline did not close.')

    feature = component.features.extrudeFeatures.addSimple(
        sketch.profiles.item(0),
        adsk.core.ValueInput.createByReal(WIDTH / 10.0),
        adsk.fusion.FeatureOperations.NewBodyFeatureOperation,
    )
    feature.name = 'Clip width'
    feature.bodies.item(0).name = 'Mirror clip {:g} mm'.format(STACK)
    sketch.isVisible = False


def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        build(design.rootComponent)
        app.activeViewport.fit()
        gap = STACK + FIT_GAP
        ui.messageBox('Clip for a {:.2f} mm stack.\nInside gap {:.2f} mm, mouth {:.2f} mm.'.format(
            STACK, gap, gap - 2 * PINCH_PER_ARM))
    except Exception:
        if ui:
            ui.messageBox('The clip could not be built:\n\n' + traceback.format_exc())
