import json
import threading
import unittest
import urllib.error
import urllib.request

import fake_adsk
from test_parts import ROOT, load


class ExportBodiesTest(unittest.TestCase):
    def test_names_and_skips(self):
        tool, _ = load(ROOT / 'tools' / 'ExportBodies' / 'ExportBodies.py')
        design = fake_adsk.Design()
        root = design.rootComponent
        lid = fake_adsk.Component('Lid')
        root.children.append(lid)

        def add(component, name, visible=True, volume=1):
            component.bRepBodies.append(
                fake_adsk.types.SimpleNamespace(name=name, isVisible=visible, volume=volume))

        add(root, 'Body1')
        add(root, 'body1')
        add(root, 'Hidden', visible=False)
        add(root, 'Empty', volume=0)
        add(lid, 'A/B')

        saved, skipped = tool.export_all(design, 'out')
        self.assertEqual(saved, ['Body1.stl', 'body1 (2).stl', 'Lid - A_B.stl'])
        self.assertEqual(skipped, 2)


class LiveBridgeTest(unittest.TestCase):
    def setUp(self):
        self.bridge, self.app = load(ROOT / 'tools' / 'LiveBridge' / 'LiveBridge.py')
        self.client, _ = load_client(self.app)
        self.bridge.PORT = 0
        self.bridge.WAIT_SECONDS = 5
        self.bridge.run(None)
        self.url = 'http://127.0.0.1:{}/command'.format(self.bridge.server.server_address[1])

    def tearDown(self):
        self.bridge.stop(None)

    def send(self, action, **args):
        """The client waits on its own thread while this thread plays Fusion's main thread."""
        outcome = {}

        def call():
            try:
                outcome['result'] = self.client.send(action, url=self.url, **args)
            except RuntimeError as problem:
                outcome['error'] = str(problem)

        caller = threading.Thread(target=call)
        caller.start()
        while caller.is_alive():
            self.app.handle_events()
            caller.join(0.01)
        return outcome

    def test_draws_a_box(self):
        self.send('new_design')
        body = self.send('box', width=40, depth=30, height=12, name='Base')['result']['bodies'][0]
        self.assertEqual(body['name'], 'Base')
        self.assertAlmostEqual(body['volume_cm3'], 14.4)
        self.assertEqual(body['max_mm'], [40, 30, 12])

    def test_errors_come_back_as_text(self):
        self.assertIn('Open or create a design', self.send('state')['error'])
        self.send('new_design')
        self.assertIn('greater than zero', self.send('box', width=0, depth=1, height=1)['error'])
        self.assertIn('Missing value: height', self.send('cylinder', diameter=5)['error'])
        self.assertIn('Unknown action', self.send('delete_everything')['error'])

    def test_web_pages_are_kept_out(self):
        request = urllib.request.Request(self.url, data=json.dumps({'action': 'new_design'}).encode())
        with self.assertRaises(urllib.error.HTTPError) as refused:
            urllib.request.urlopen(request)
        self.assertEqual(refused.exception.code, 403)
        refused.exception.close()


def load_client(app):
    """The client does not use Fusion, so the running application has to stay in place."""
    module, _ = load(ROOT / 'tools' / 'LiveBridge' / 'client.py')
    fake_adsk.Application.current = app
    return module, app


if __name__ == '__main__':
    unittest.main()
