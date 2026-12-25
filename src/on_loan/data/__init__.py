from importlib.resources import files

import yaml


def load(name: str):
    return yaml.safe_load(files(__name__).joinpath(name).read_text(encoding="utf-8"))
