"""Utilidades chicas."""
import json


def read_json(path):
    with open(path, encoding="utf8") as f:
        return json.load(f)


def write_json(path, obj):
    with open(path, "w", encoding="utf8") as f:
        json.dump(obj, f)


def fmt(t):
    t = int(max(0, t))
    return "%d:%02d" % (t // 60, t % 60)
