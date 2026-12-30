"""Saves every visible body in the open design as its own STL file.

Files are named after the component and the body. A component that is used several times is saved once.
"""

import os
import re
import traceback

import adsk.core
import adsk.fusion


def file_name(component, body, is_root, used):
    name = body.name if is_root else '{} - {}'.format(component.name, body.name)
    name = re.sub(r'[<>:"/\\|?*]', '_', name).strip(' .') or 'Body'
    number = used.get(name.lower(), 0) + 1
    used[name.lower()] = number
    return '{}.stl'.format(name if number == 1 else '{} ({})'.format(name, number))


def export_all(design, folder):
    """Returns the saved file names and how many hidden or empty bodies were skipped."""
    manager = design.exportManager
    saved, skipped, used = [], 0, {}
    for component in design.allComponents:
        for body in component.bRepBodies:
            if not body.isVisible or body.volume <= 0:
                skipped += 1
                continue
            name = file_name(component, body, component == design.rootComponent, used)
            options = manager.createSTLExportOptions(body, os.path.join(folder, name))
            options.meshRefinement = adsk.fusion.MeshRefinementSettings.MeshRefinementHigh
            if manager.execute(options):
                saved.append(name)
            else:
                raise RuntimeError('Fusion could not save {}.'.format(name))
    return saved, skipped


def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        design = adsk.fusion.Design.cast(app.activeProduct)
        if not design:
            ui.messageBox('Open a design first.')
            return
        dialog = ui.createFolderDialog()
        dialog.title = 'Where should the STL files go?'
        if dialog.showDialog() != adsk.core.DialogResults.DialogOK:
            return
        saved, skipped = export_all(design, dialog.folder)
        ui.messageBox('Saved {} STL files to\n{}\n\nSkipped {} hidden or empty bodies.'.format(
            len(saved), dialog.folder, skipped))
    except Exception:
        if ui:
            ui.messageBox('The export failed:\n\n' + traceback.format_exc())
