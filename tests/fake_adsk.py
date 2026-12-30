"""A small stand-in for the parts of Fusion's API that these scripts use.

Fusion can't run inside a test. This module gives the scripts the same class and method names and builds the shapes for
real: shapely finds the closed outlines of a sketch, manifold3d extrudes and joins the solids. The tests can then
measure the finished parts.

Lengths are in centimeters, like in Fusion.
"""

import math
import sys
import types

import manifold3d
import numpy as np
from shapely.geometry import LineString
from shapely.geometry.polygon import orient
from shapely.ops import polygonize, unary_union

ARC_STEPS = 24


class Items(list):
    """Fusion's collections have count and item() on top of normal looping."""

    @property
    def count(self):
        return len(self)

    def item(self, index):
        return self[index]

    def itemByName(self, name):
        return next((entry for entry in self if entry.name == name), None)


class Point3D:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z

    @classmethod
    def create(cls, x, y, z):
        return cls(x, y, z)


class ObjectCollection(Items):
    @classmethod
    def create(cls):
        return cls()

    def add(self, item):
        self.append(item)


class Matrix3D:
    def __init__(self):
        self.translation = Point3D(0, 0, 0)

    @classmethod
    def create(cls):
        return cls()


class ValueInput:
    def __init__(self, value):
        self.value = value

    @classmethod
    def createByReal(cls, value):
        return cls(value)


# ---------------------------------------------------------------- sketches


class Plane:
    def __init__(self, origin, x, y):
        self.origin, self.x, self.y = (np.array(v, float) for v in (origin, x, y))
        self.normal = np.cross(self.x, self.y)


class PlaneInput:
    def setByOffset(self, plane, offset):
        self.plane = Plane(plane.origin + plane.normal * offset.value, plane.x, plane.y)
        return True


class Planes(Items):
    def createInput(self):
        return PlaneInput()

    def add(self, plane_input):
        self.append(plane_input.plane)
        return plane_input.plane


class Profile:
    def __init__(self, shape, plane):
        self.shape, self.plane = shape, plane


class Curves:
    """Lines, circles and arcs all end up as chains of short lines."""

    def __init__(self):
        self.sketchLines = self.sketchCircles = self.sketchArcs = self
        self.chains = []

    def addByTwoPoints(self, a, b):
        self.chains.append(LineString([(a.x, a.y), (b.x, b.y)]))

    def addTwoPointRectangle(self, a, b):
        self.chains.append(LineString([(a.x, a.y), (b.x, a.y), (b.x, b.y), (a.x, b.y), (a.x, a.y)]))

    def addByCenterRadius(self, center, radius):
        steps = np.linspace(0, 2 * math.pi, ARC_STEPS * 6, endpoint=False)
        ring = [(center.x + radius * math.cos(a), center.y + radius * math.sin(a)) for a in steps]
        self.chains.append(LineString(ring + ring[:1]))

    def addByCenterStartEnd(self, center, start, end):
        first = math.atan2(start.y - center.y, start.x - center.x)
        turn = (math.atan2(end.y - center.y, end.x - center.x) - first) % (2 * math.pi)
        radius = math.hypot(start.x - center.x, start.y - center.y)
        middle = [first + turn * i / ARC_STEPS for i in range(1, ARC_STEPS)]
        points = [(center.x + radius * math.cos(a), center.y + radius * math.sin(a)) for a in middle]
        self.chains.append(LineString([(start.x, start.y)] + points + [(end.x, end.y)]))


class Sketch:
    def __init__(self, plane):
        self.plane, self.name, self.isVisible = plane, '', True
        self.sketchCurves = Curves()

    @property
    def profiles(self):
        chains = unary_union(self.sketchCurves.chains)
        return Items(Profile(shape, self.plane) for shape in polygonize(chains))


class Sketches(Items):
    def add(self, plane):
        self.append(Sketch(plane))
        return self[-1]


# ---------------------------------------------------------------- solids


class Body:
    def __init__(self, solid):
        self.solid, self.name, self.isVisible = solid, 'Body', True

    @property
    def volume(self):
        return self.solid.volume()

    @property
    def boundingBox(self):
        low, high = np.split(np.array(self.solid.bounding_box()), 2)
        return types.SimpleNamespace(minPoint=Point3D(*low), maxPoint=Point3D(*high))


def extrude_profile(profile, height):
    shape = orient(profile.shape)       # outside counter-clockwise, holes clockwise
    rings = [shape.exterior, *shape.interiors]
    section = manifold3d.CrossSection([np.array(ring.coords[:-1]) for ring in rings])
    solid = manifold3d.Manifold.extrude(section, abs(height))
    plane = profile.plane
    start = plane.origin + plane.normal * min(height, 0)
    return solid.transform(np.column_stack([plane.x, plane.y, plane.normal, start]))


class Extrudes:
    def __init__(self, component):
        self.component = component

    def addSimple(self, profiles, height, operation):
        if isinstance(profiles, Profile):
            profiles = [profiles]
        if not profiles:
            raise RuntimeError('There is no closed outline to extrude.')
        tool = manifold3d.Manifold.batch_boolean(
            [extrude_profile(profile, height.value) for profile in profiles], manifold3d.OpType.Add)

        bodies = self.component.bRepBodies
        if operation == 'new':
            bodies.append(Body(tool))
        else:
            touched = [body for body in bodies if operation == 'join' or (body.solid ^ tool).volume() > 1e-9]
            if not touched:
                raise RuntimeError('No target body found to cut.')      # Fusion stops with this error too
            for body in touched:
                body.solid = body.solid + tool if operation == 'join' else body.solid - tool
        return types.SimpleNamespace(name='', bodies=bodies)


class Component:
    def __init__(self, name='Root'):
        self.name, self.offset = name, Point3D(0, 0, 0)
        self.xYConstructionPlane = Plane((0, 0, 0), (1, 0, 0), (0, 1, 0))
        self.xZConstructionPlane = Plane((0, 0, 0), (1, 0, 0), (0, 0, -1))
        self.constructionPlanes, self.sketches, self.bRepBodies = Planes(), Sketches(), Items()
        self.features = types.SimpleNamespace(extrudeFeatures=Extrudes(self))
        self.children = []
        self.occurrences = self

    def addNewComponent(self, transform):
        child = Component()
        child.offset = transform.translation
        self.children.append(child)
        return types.SimpleNamespace(component=child)


# ---------------------------------------------------------------- application


class ExportManager:
    def __init__(self):
        self.saved = []

    def createSTLExportOptions(self, body, path):
        return types.SimpleNamespace(body=body, path=path, meshRefinement=None)

    def execute(self, options):
        self.saved.append(options)
        return True


class Design:
    def __init__(self):
        self.rootComponent = Component()
        self.exportManager = ExportManager()
        self.userParameters = self.allParameters = Items()

    @classmethod
    def cast(cls, product):
        return product if isinstance(product, cls) else None

    @property
    def allComponents(self):
        return Items([self.rootComponent, *self.rootComponent.children])


class UserInterface:
    def __init__(self):
        self.messages = []

    def messageBox(self, text, title=''):
        self.messages.append(text)


class Event(list):
    def add(self, handler):
        self.append(handler)


class Application:
    current = None

    def __init__(self):
        self.userInterface = UserInterface()
        self.activeProduct = None
        self.activeDocument = types.SimpleNamespace(name='Untitled')
        self.activeViewport = types.SimpleNamespace(fit=lambda: None, refresh=lambda: None)
        self.documents = self
        self.events, self.waiting = {}, []

    @classmethod
    def get(cls):
        return cls.current

    def add(self, document_type):
        self.activeProduct = Design()

    def log(self, text):
        pass

    def registerCustomEvent(self, name):
        self.events[name] = Event()
        return self.events[name]

    def unregisterCustomEvent(self, name):
        del self.events[name]

    def fireCustomEvent(self, name, info):
        self.waiting.append((name, info))
        return False      # like Fusion does

    def handle_events(self):
        """What Fusion does on its main thread between two frames."""
        while self.waiting:
            name, info = self.waiting.pop(0)
            for handler in self.events[name]:
                handler.notify(types.SimpleNamespace(additionalInfo=info))


def install():
    """Makes `import adsk.core` and `import adsk.fusion` find this module. Returns a fresh application."""
    core, fusion = types.ModuleType('adsk.core'), types.ModuleType('adsk.fusion')
    core.Application, core.Point3D, core.Vector3D, core.Matrix3D = Application, Point3D, Point3D, Matrix3D
    core.ObjectCollection, core.ValueInput = ObjectCollection, ValueInput
    core.DocumentTypes = types.SimpleNamespace(FusionDesignDocumentType=0)
    core.DialogResults = types.SimpleNamespace(DialogOK=0)
    core.CustomEventHandler = object
    core.CustomEventArgs = types.SimpleNamespace(cast=lambda args: args)
    fusion.Design = Design
    fusion.FeatureOperations = types.SimpleNamespace(
        NewBodyFeatureOperation='new', JoinFeatureOperation='join', CutFeatureOperation='cut')
    fusion.MeshRefinementSettings = types.SimpleNamespace(MeshRefinementHigh='high')

    package = types.ModuleType('adsk')
    package.core, package.fusion = core, fusion
    sys.modules.update({'adsk': package, 'adsk.core': core, 'adsk.fusion': fusion})
    Application.current = Application()
    return Application.current
