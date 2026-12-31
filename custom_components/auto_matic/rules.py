"""Decisions without Home Assistant, so each one can be tested by itself."""

from __future__ import annotations

from .const import MAX_PHOTOS, TURNS

NOT_CHECKED = "Not checked"


def _key(name: str | None) -> str:
    return "".join(c for c in (name or "").casefold() if c.isalnum())


def order(spots: list[str], rooms: list[str], first: str | None) -> list[dict[str, str]]:
    """Every stop once, the one that belongs to the trigger in front. A saved spot wins over a room of the same name."""
    seen: set[str] = set()
    stops: list[dict[str, str]] = []
    for kind, names in (("viewpoint", spots), ("room", rooms)):
        for name in names:
            if _key(name) and _key(name) not in seen:
                seen.add(_key(name))
                stops.append({kind: name.strip()})
    stops.sort(key=lambda stop: _key(name_of(stop)) != _key(first))  # stable: the rest keeps its order
    return stops[:MAX_PHOTOS]


def closer(stops: list[dict[str, str]]) -> list[dict]:
    """The second trip: a full turn at the first saved spot, half turns at the others while photos are left."""
    left = MAX_PHOTOS - len(stops)
    plan: list[dict] = []
    for number, stop in enumerate(stops):
        extra = min(left, 3 if number == 0 else 1) if "viewpoint" in stop else 0
        plan.append({**stop, "look_around": extra + 1} if extra else dict(stop))
        left -= extra
    return plan


def search(pet_spots: list[str], spots: list[str], rooms: list[str], last: str | None) -> list[list[dict]]:
    """Trips to find a pet. Pet spots are aimed at a couch or a corner: one photo. Saved spots: all the way round. Rooms: the robot picks the place.

    Where a camera saw it last comes first: every stop whose name has that area in it, so "Living room couch" belongs to "Living room".
    """
    seen: set[str] = set()
    stops: list[dict] = []
    for kind, names, photos in (("viewpoint", pet_spots, 1), ("viewpoint", spots, TURNS), ("room", rooms, 1)):
        for name in names:
            if _key(name) and _key(name) not in seen:
                seen.add(_key(name))
                stops.append({kind: name.strip()} | ({"look_around": photos} if photos > 1 else {}))
    if _key(last):
        stops.sort(key=lambda stop: _key(last) not in _key(name_of(stop)))
    trips: list[list[dict]] = []
    left = 0
    for stop in stops:
        photos = stop.get("look_around", 1)
        if photos > left:
            trips.append([])
            left = MAX_PHOTOS
        trips[-1].append(stop)
        left -= photos
    return trips


def pet_summary(found: str | None, last: str | None, photos: int, *, looked: bool) -> str:
    """Never says that the pet is not at home: only that no photo shows it."""
    if found:
        return found
    text = f"No photo shows your pet. {photos} photos." if looked else f"Look at the {photos} photos yourself: without an AI Task AutoMatic cannot recognise a pet."
    return f"{text} {last or 'No camera has seen it since Home Assistant started.'}"


def name_of(stop: dict) -> str:
    return str(stop.get("viewpoint") or stop.get("room") or "Somewhere")


def reaction(alarm: str | None, *, siren: bool, sent: bool) -> str | None:
    """A person was seen: "count" down to the alarm, only "tell" the phones, or None when that is someone at home.

    alarm: panel state, or None when there is no alarm. sent: the robot is out for a trigger, not for a person's button.
    """
    if alarm in ("armed_away", "armed_vacation"):
        return "count" if siren else "tell"
    if alarm in ("triggered", "pending"):
        return "tell"
    return "tell" if sent else None


def presence(alarm: str, anyone_home: bool, *, auto_armed: bool) -> str | None:
    """What the built-in alarm does when the last person left or the first one came back."""
    if not anyone_home:
        return "arm" if alarm == "disarmed" else None
    # A ringing alarm is never silenced by a phone that reconnects.
    return "disarm" if auto_armed and alarm in ("arming", "armed_away", "pending") else None


def summary(photos: list[dict], missed: int, error: str | None, *, looked: bool = True) -> str:
    """Never says that the house is safe. looked: an AI Task was asked about the photos."""
    people = [p for p in photos if p["person"]]
    moved = [p for p in photos if p["moved"]]
    areas = len({p["stop"] for p in photos})
    if people:
        text = f"Person seen: {people[0]['stop']}."
    elif moved:
        text = f"Something changed between two photos: {moved[0]['stop']}."
    elif photos and not looked:
        text = "Look at the photos yourself: AutoMatic did not check them for people."
    elif photos:
        text = "Nobody recognised. That does not mean the house is clear."
    else:
        text = "No photos."
    blind = sum(p.get("note") == NOT_CHECKED for p in photos)
    return " ".join(filter(None, (text, f"{blind} photos were not checked." if blind else None, f"{areas} areas, {len(photos)} photos." if photos else None, f"{missed} missed." if missed else None, error)))
