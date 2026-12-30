"""Fusion add-in that lets other programs on this computer draw in the open design.

Fusion's API may only be used on Fusion's own main thread, but a web server needs a thread of its own. So the server
thread puts each command in a queue, fires a custom event and waits. Fusion handles the event on the main thread, runs
the command and wakes the server thread up with the answer.

POST /command   {"action": "box", "args": {"width": 40, "depth": 30, "height": 12}}
GET  /health
"""

import json
import os
import tempfile
import threading
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import adsk.core
import adsk.fusion

HOST = '127.0.0.1'
PORT = 8765
EVENT_ID = 'LiveBridge.Command'
WAIT_SECONDS = 30
MAX_REQUEST_BYTES = 100_000

# Web pages can send plain requests to 127.0.0.1, but they can't add their own headers without permission from the
# server. Asking for this header keeps them out.
HEADER = 'X-Fusion-Bridge'

app = None
ui = None
event = None
event_handler = None      # Fusion does not keep a reference, so this has to stay alive here
server = None
jobs = {}


# ---------------------------------------------------------------- commands, all on Fusion's main thread


def open_design():
    design = adsk.fusion.Design.cast(app.activeProduct)
    if not design:
        raise ValueError('Open or create a design first.')
    return design


def sizes(args, *names):
    values = [float(args[name]) for name in names]
    if min(values) <= 0:
        raise ValueError('{} must be greater than zero.'.format(', '.join(names)))
    return values


def extrude(sketch, height, name):
    component = open_design().rootComponent
    feature = component.features.extrudeFeatures.addSimple(
        sketch.profiles.item(0),
        adsk.core.ValueInput.createByReal(height / 10.0),
        adsk.fusion.FeatureOperations.NewBodyFeatureOperation,
    )
    feature.name = name
    feature.bodies.item(0).name = name


def new_design(args):
    app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    return state({})


def state(args):
    design = open_design()

    def corner(p):
        return [round(v * 10, 3) for v in (p.x, p.y, p.z)]

    return {
        'document': app.activeDocument.name,
        'bodies': [
            {
                'name': body.name,
                'visible': body.isVisible,
                'volume_cm3': round(body.volume, 4),
                'min_mm': corner(body.boundingBox.minPoint),
                'max_mm': corner(body.boundingBox.maxPoint),
            }
            for body in design.rootComponent.bRepBodies
        ],
        'parameters': {p.name: p.expression for p in design.userParameters},
    }


def box(args):
    width, depth, height = sizes(args, 'width', 'depth', 'height')
    x, y = float(args.get('x', 0)), float(args.get('y', 0))
    root = open_design().rootComponent
    sketch = root.sketches.add(root.xYConstructionPlane)
    sketch.sketchCurves.sketchLines.addTwoPointRectangle(
        adsk.core.Point3D.create(x / 10.0, y / 10.0, 0),
        adsk.core.Point3D.create((x + width) / 10.0, (y + depth) / 10.0, 0),
    )
    extrude(sketch, height, str(args.get('name', 'Box')))
    return state({})


def cylinder(args):
    diameter, height = sizes(args, 'diameter', 'height')
    x, y = float(args.get('x', 0)), float(args.get('y', 0))
    root = open_design().rootComponent
    sketch = root.sketches.add(root.xYConstructionPlane)
    sketch.sketchCurves.sketchCircles.addByCenterRadius(
        adsk.core.Point3D.create(x / 10.0, y / 10.0, 0), diameter / 20.0)
    extrude(sketch, height, str(args.get('name', 'Cylinder')))
    return state({})


def set_parameter(args):
    parameter = open_design().allParameters.itemByName(str(args['name']))
    if not parameter:
        raise ValueError('There is no parameter called {}.'.format(args['name']))
    before = parameter.expression
    parameter.expression = str(args['value'])
    return {'name': parameter.name, 'before': before, 'now': parameter.expression}


def picture(args):
    width = min(max(int(args.get('width', 1600)), 320), 4096)
    height = min(max(int(args.get('height', 1000)), 240), 4096)
    folder = os.path.join(tempfile.gettempdir(), 'fusion-live-bridge')
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, 'view-{}.png'.format(int(time.time() * 1000)))
    view = app.activeViewport
    view.fit()
    view.refresh()
    if not view.saveAsImageFile(path, width, height):
        raise RuntimeError('Fusion could not save the picture.')
    return {'file': path}


ACTIONS = {
    'new_design': new_design,
    'state': state,
    'box': box,
    'cylinder': cylinder,
    'set_parameter': set_parameter,
    'picture': picture,
}


class CommandHandler(adsk.core.CustomEventHandler):
    def notify(self, args):
        job = jobs.get(adsk.core.CustomEventArgs.cast(args).additionalInfo)
        if not job:
            return      # the caller gave up waiting
        try:
            job['answer'] = {'ok': True, 'result': ACTIONS[job['action']](job['args'])}
        except KeyError as missing:
            job['answer'] = {'ok': False, 'error': 'Missing value: {}'.format(missing.args[0])}
        except Exception as problem:
            job['answer'] = {'ok': False, 'error': str(problem)}
        job['done'].set()


# ---------------------------------------------------------------- web server, on its own threads


def run_on_main_thread(action, args):
    job_id = uuid.uuid4().hex
    job = {'action': action, 'args': args, 'done': threading.Event(), 'answer': None}
    jobs[job_id] = job
    try:
        # The return value is not reliable. Fusion can answer False for an event it does handle, so only the wait counts.
        app.fireCustomEvent(EVENT_ID, job_id)
        if not job['done'].wait(WAIT_SECONDS):
            return 504, {'ok': False, 'error': 'Fusion did not answer. A dialog may be open.'}
        return (200 if job['answer']['ok'] else 400), job['answer']
    finally:
        jobs.pop(job_id, None)


class RequestHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def answer(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != '/health':
            return self.answer(404, {'ok': False, 'error': 'Not found'})
        self.answer(200, {'ok': True, 'actions': sorted(ACTIONS)})

    def do_POST(self):
        if self.path != '/command':
            return self.answer(404, {'ok': False, 'error': 'Not found'})
        if self.headers.get(HEADER) != '1':
            return self.answer(403, {'ok': False, 'error': 'The {} header is missing.'.format(HEADER)})
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length <= MAX_REQUEST_BYTES:
                raise ValueError('The request is empty or too big.')
            request = json.loads(self.rfile.read(length))
            action, args = request.get('action'), request.get('args') or {}
            if action not in ACTIONS:
                raise ValueError('Unknown action. Use one of: {}.'.format(', '.join(sorted(ACTIONS))))
            if not isinstance(args, dict):
                raise ValueError('args must be an object.')
        except (ValueError, AttributeError) as problem:
            return self.answer(400, {'ok': False, 'error': str(problem)})
        self.answer(*run_on_main_thread(action, args))


# ---------------------------------------------------------------- start and stop


def run(context):
    global app, ui, event, event_handler, server
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        event = app.registerCustomEvent(EVENT_ID)
        event_handler = CommandHandler()
        event.add(event_handler)
        server = ThreadingHTTPServer((HOST, PORT), RequestHandler)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, name='LiveBridge', daemon=True).start()
        app.log('LiveBridge is listening on http://{}:{}'.format(HOST, PORT))
    except Exception:
        if ui:
            ui.messageBox('LiveBridge could not start:\n\n' + traceback.format_exc())


def stop(context):
    global server, event_handler
    if server:
        server.shutdown()
        server.server_close()
        server = None
    if event_handler:
        event.remove(event_handler)
        app.unregisterCustomEvent(EVENT_ID)
        event_handler = None
