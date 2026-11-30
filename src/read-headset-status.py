"""Read headset status or set its microphone noise suppression mode."""
import json
import sys
from pathlib import Path

backend_dir = Path(sys.argv[1]).resolve().parent
sys.path.insert(0, str(backend_dir))

try:
    from maxwell2.client import MaxwellClient
    from maxwell2.transport import Transport

    with Transport() as transport:
        client = MaxwellClient(transport)
        if len(sys.argv) == 3:
            mode = int(sys.argv[2])
            if mode not in (0, 1, 2):
                raise ValueError('Noise suppression mode must be Off, Low, or High.')
            client.set_noise_reduction_fast(mode)
        else:
            print(json.dumps(client.get_status(recover=False)))
except Exception as exc:
    print(str(exc), file=sys.stderr)
    sys.exit(1)
