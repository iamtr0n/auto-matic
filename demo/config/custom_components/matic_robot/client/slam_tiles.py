from types import SimpleNamespace as Bag

from ..sim import MISSION, full


def decode_slam_structure_tile(entry):
    px, py = entry.value
    return Bag(page_x=px, page_y=py, mission_id=MISSION, occupancy=bytes(3 if full((px * 32 + i % 32 + 0.5) * 0.015, (py * 32 + i // 32 + 0.5) * 0.015) else 0 for i in range(1024)))
