"""Decisions without Home Assistant, so each one can be tested by itself."""

from __future__ import annotations

from .const import ASIDE, MAX_PHOTOS, MINE, TURNS

NOT_CHECKED = "Not checked"


def key(name: str | None) -> str:
    return "".join(c for c in (name or "").casefold() if c.isalnum())


def order(spots: list[str], rooms: list[str], first: str | None) -> list[dict[str, str]]:
    """Every stop once, the one that belongs to the trigger in front. A saved spot wins over a room of the same name."""
    seen: set[str] = set()
    stops: list[dict[str, str]] = []
    for kind, names in (("viewpoint", spots), ("room", rooms)):
        for name in names:
            if key(name) and key(name) not in seen:
                seen.add(key(name))
                stops.append({kind: name.strip()})
    stops.sort(key=lambda stop: key(name_of(stop)) != key(first))  # stable: the rest keeps its order
    return stops[:MAX_PHOTOS]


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
    hint = "" if taught else " It may not have seen the seat of your couch: show it under Configure > Teach it a place."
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
