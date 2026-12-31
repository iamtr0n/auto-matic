"""Decisions without Home Assistant, so each one can be tested by itself."""

from __future__ import annotations

from .const import ASIDE, MAX_PHOTOS, MINE, TURNS

NOT_CHECKED = "Not checked"


def key(name: str | None) -> str:
    return "".join(c for c in (name or "").casefold() if c.isalnum())


def order(spots: list[str], rooms: list[str], first: str | None, what: str = "", homes: dict[str, str] | None = None) -> list[dict[str, str]]:
    """Every stop once, the one that belongs to the trigger in front: "Front door" when the front door opened, then the spots in its room.

    A saved spot wins over the room it is in (homes: spot -> room). There somebody chose the place and the direction. In a room the robot parks where it likes, also under a table.
    """
    homes = homes or {}
    seen: set[str] = {key(homes.get(key(spot))) for spot in spots}
    stops: list[dict[str, str]] = []
    for name in spots:
        if key(name) and key(name) not in {key(stop["viewpoint"]) for stop in stops}:
            stops.append({"viewpoint": name.strip()})
    seen |= {key(stop["viewpoint"]) for stop in stops}
    for name in rooms:
        if key(name) and key(name) not in seen:
            seen.add(key(name))
            stops.append({"room": name.strip()})

    def far(stop: dict[str, str]) -> int:
        name = key(name_of(stop))
        if name == key(first) or name in key(what):
            return 0
        return 1 if first and key(homes.get(name)) == key(first) else 2

    return sorted(stops, key=far)[:MAX_PHOTOS]  # stable: the rest keeps its order


def left(stops: list[dict], photos: dict[str, int]) -> tuple[dict, list[dict]]:
    """The robot stands still at a stop: which one that is, and the stops after it. photos: how many each stop of this trip has."""
    names = [str(stop.get("viewpoint") or stop.get("room")) for stop in stops]
    last = max((n for n, name in enumerate(names) if photos.get(name)), default=-1)
    at = last if last >= 0 and photos[names[last]] < stops[last].get("look_around", 1) else min(last + 1, len(stops) - 1)
    return stops[at], stops[at + 1:]


def around(stops: list[dict], looks: dict[str, str], sides: int) -> list[dict]:
    """The same stops, looking all round. In a room that takes a saved spot: looks has the ones it saved itself."""
    plan = []
    for stop in stops:
        look = looks.get(key(stop.get("room")))
        if "viewpoint" in stop:
            plan.append({"look_around": sides, **stop})
        else:
            plan.append({"viewpoint": look, "look_around": sides} if look else dict(stop))
    return plan


def split(stops: list[dict]) -> list[list[dict]]:
    """As many official trips as it takes, each with no more photos than one trip may have."""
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


def search(pet_spots: list[str], spots: list[str], rooms: list[str], last: str | None, looks: dict[str, str] | None = None) -> list[list[dict]]:
    """Trips to find a pet. Places the pet likes come first, seen only the way they were taught: at the couch, not at the wall behind the robot. Then all the way round everywhere else.

    Where a camera saw it last comes before that: every stop whose name has that area in it, so "Living room couch" belongs to "Living room".
    """
    seen: set[str] = set()
    stops: list[dict] = []
    for kind, names in (("viewpoint", pet_spots), ("viewpoint", spots), ("room", rooms)):
        for name in names:
            if key(name) and key(name) not in seen:
                seen.add(key(name))
                stops.append({kind: name.strip()})
    if key(last):
        stops.sort(key=lambda stop: key(last) not in key(name_of(stop)))
    liked = {key(name) for name in pet_spots}
    return split([stop if key(stop.get("viewpoint")) in liked else around([stop], looks or {}, TURNS)[0] for stop in stops])


def pet_summary(found: str | None, last: str | None, photos: int, *, looked: bool, taught: bool) -> str:
    """Never says that the pet is not at home: only that no photo shows it. taught: someone showed it a place, such as the couch."""
    if found:
        return found
    text = f"No photo shows your pet. {photos} photos." if looked else f"Look at the {photos} photos yourself: without an AI Task AutoMatic cannot recognise a pet."
    hint = "" if taught else " It may not have seen the seat of your couch: add a spot for it on the AutoMatic page."
    return f"{text} {last or 'No camera has seen it since Home Assistant started.'}{hint}"


def name_of(stop: dict) -> str:
    name = str(stop.get("viewpoint") or stop.get("room") or "Somewhere").removeprefix(MINE)
    return next((name.removesuffix(end) for end in ASIDE if name.endswith(end)), name)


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


def odd(photos: list[dict], missed: int, *, looked: bool) -> bool:
    """Whether a check is worth a message for someone who wants to hear only about that. Without an AI Task nobody looked yet, so always."""
    return not looked or not photos or bool(missed) or any(p["person"] or p["moved"] or p.get("note") == NOT_CHECKED for p in photos)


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
