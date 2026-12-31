from ..sim import contains


def room_at(floor, point):
    return next((r for r in floor.rooms if contains(list(r.boundary), *point)), None)
