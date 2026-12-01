"""The bundled battery: the public-1 prompts shipped inside the package."""

import importlib.resources

BATTERY_NAME = "public-1"
DATA_PATH = ("data", "public-1.json")


def bundled_battery_bytes():
    """The exact bytes of the bundled battery file."""
    resource = importlib.resources.files("sieve_probe")
    for part in DATA_PATH:
        resource = resource / part
    return resource.read_bytes()
