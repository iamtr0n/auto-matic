from .sim import contains


def readable_zones(entry):
    return entry.runtime_data.zones


def near_no_go_zone(zones, _mission, point):
    return any(contains(list(z.outline), point[0] + dx, point[1] + dy) for z in zones for dx in (-0.25, 0, 0.25) for dy in (-0.25, 0, 0.25))
