"""Sends commands to the LiveBridge add-in. Needs only Python itself.

python client.py new_design
python client.py box width=40 depth=30 height=12 name=Base
python client.py set_parameter name=Wall "value=2.4 mm"
python client.py picture
"""

import json
import sys
import urllib.error
import urllib.request

URL = 'http://127.0.0.1:8765/command'


def send(action, url=URL, **args):
    request = urllib.request.Request(
        url,
        data=json.dumps({'action': action, 'args': args}).encode(),
        headers={'Content-Type': 'application/json', 'X-Fusion-Bridge': '1'},
    )
    try:
        with urllib.request.urlopen(request, timeout=40) as response:
            return json.load(response)['result']
    except urllib.error.HTTPError as problem:
        with problem:
            raise RuntimeError(json.load(problem)['error']) from None


def main():
    if len(sys.argv) < 2 or any('=' not in word for word in sys.argv[2:]):
        sys.exit(__doc__)
    try:
        print(json.dumps(send(sys.argv[1], **dict(word.split('=', 1) for word in sys.argv[2:])), indent=2))
    except urllib.error.URLError:
        sys.exit('No answer. Is the LiveBridge add-in running in Fusion?')
    except RuntimeError as problem:
        sys.exit(str(problem))


if __name__ == '__main__':
    main()
