import json
import os

import pytest

from custom_components.auto_matic import rules, store

from .conftest import picture


def test_the_place_of_the_trigger_comes_first_and_nothing_twice():
    stops = rules.order(["Front door", "Kitchen"], ["Living room", "kitchen "], "KITCHEN")
    assert stops == [{"viewpoint": "Kitchen"}, {"viewpoint": "Front door"}, {"room": "Living room"}]
    assert rules.order(["A"], [], "somewhere else") == [{"viewpoint": "A"}]


def test_a_door_that_opens_sends_it_to_its_own_spot_and_never_to_a_place_the_robot_picks():
    homes = {"stairs": "Hall", "frontdoor": "Hall", "backdoor": "Kitchen"}
    spots, rooms = ["Stairs", "Back door", "Front door"], ["Kitchen", "Hall", "Den"]
    names = [rules.name_of(s) for s in rules.order(spots, rooms, "Hall", "Front door lock opened", homes)]
    assert names == ["Front door", "Stairs", "Back door", "Den"]  # Kitchen and Hall have a spot, so not as a room
    assert rules.name_of(rules.order(spots, rooms, "Kitchen", "Window opened", homes)[0]) == "Back door"
    assert rules.order(["Kitchen"], ["Kitchen"], None, "", {"kitchen": "Kitchen"}) == [{"viewpoint": "Kitchen"}]


def test_where_it_is_stuck():
    stops = [{"viewpoint": "A", "look_around": 3}, {"viewpoint": "B"}, {"room": "C"}]
    assert rules.left(stops, {}) == (stops[0], stops[1:])
    assert rules.left(stops, {"A": 2}) == (stops[0], stops[1:])
    assert rules.left(stops, {"A": 3}) == (stops[1], stops[2:])
    assert rules.left(stops, {"A": 3, "B": 1, "C": 1}) == (stops[2], [])


@pytest.mark.parametrize("spots", [1, 3, 5, 11, 12, 20])
def test_no_trip_asks_for_more_than_twelve_photos_and_no_stop_is_lost(spots):
    stops = rules.order([f"Spot {n}" for n in range(spots)], [], None)
    trips = rules.split(rules.around(stops, {}, 3))
    assert all(sum(s["look_around"] for s in trip) <= 12 for trip in trips)
    assert [s["viewpoint"] for trip in trips for s in trip] == [s["viewpoint"] for s in stops]


def test_a_room_is_looked_around_in_once_a_spot_is_saved_there():
    look = "AutoMatic Hall"
    assert rules.name_of({"viewpoint": look}) == "Hall"
    assert rules.around([{"room": "hall"}, {"room": "Den"}], {"hall": look}, 3) == [{"viewpoint": look, "look_around": 3}, {"room": "Den"}]
    assert rules.search([], [], ["Hall", "Den"], None, {"hall": look}) == [[{"viewpoint": look, "look_around": 4}, {"room": "Den"}]]


@pytest.mark.parametrize(("alarm", "siren", "sent", "wanted"), [
    ("armed_away", True, False, "count"), ("armed_away", False, True, "tell"), ("armed_vacation", True, False, "count"),
    ("armed_home", True, False, None), ("armed_home", True, True, "tell"), ("armed_night", True, False, None),
    ("disarmed", True, False, None), (None, False, True, "tell"), (None, False, False, None),
    ("triggered", True, True, "tell"), ("unavailable", True, False, None),
])
def test_reaction(alarm, siren, sent, wanted):
    assert rules.reaction(alarm, siren=siren, sent=sent) == wanted


def test_a_phone_that_comes_back_never_silences_a_ringing_alarm():
    assert rules.presence("triggered", True, auto_armed=True) is None
    assert rules.presence("pending", True, auto_armed=True) == "disarm"
    assert rules.presence("armed_away", True, auto_armed=False) is None  # armed by hand stays armed
    assert rules.presence("disarmed", False, auto_armed=False) == "arm"


def test_the_summary_never_says_safe():
    photo = {"stop": "Hall", "person": False, "moved": False}
    assert "does not mean the house is clear" in rules.summary([photo], 0, None)
    assert rules.summary([photo | {"person": True}], 1, None).startswith("Person seen: Hall.")
    assert "1 photos were not checked" in rules.summary([photo | {"note": rules.NOT_CHECKED}], 0, None)
    assert "did not check them for people" in rules.summary([photo], 0, None, looked=False)
    assert "changed" in rules.summary([photo | {"moved": True}], 0, None, looked=False)
    assert rules.summary([], 0, "Low battery") == "No photos. Low battery"


def test_photos_are_kept_as_they_came_and_found_only_by_name(tmp_path):
    run, data = tmp_path / "20260102-101500", picture()
    assert store.keep(run, 1, data) == "01.webp"
    assert (run / "full" / "01.webp").read_bytes() == data
    assert store.path(tmp_path, run.name, "mid", "01.webp").suffix == ".jpg"
    (tmp_path / "secret.txt").write_text("x")
    for bad in (("..", "full", "secret.txt"), (run.name, "full", "../run.json"), (run.name, "..", "01.webp"), (run.name, "full", "run.json"), (run.name, "mid", "99.webp")):
        assert store.path(tmp_path, *bad) is None


def test_a_long_patrol_passes_a_hundred_photos(tmp_path):
    run = tmp_path / "20260102-101500"
    assert [store.keep(run, n, picture(light=n / 10)) for n in (10, 100)] == ["10.webp", "100.webp"]
    assert store.path(tmp_path, run.name, "thumb", "100.webp").name == "100.jpg"
    assert store.path(tmp_path, run.name, "full", "100.webp").is_file()


def test_a_person_changes_the_picture_and_brightness_does_not(tmp_path):
    for number, data in ((1, picture()), (2, picture(light=1.3)), (3, picture(person=True))):
        store.keep(tmp_path, number, data)
    same, person = (store.changed(tmp_path / "mid" / "01.jpg", tmp_path / "mid" / f"0{n}.jpg") for n in (2, 3))
    assert same <= store.CHANGED < person


def test_old_runs_go_and_foreign_folders_stay(tmp_path):
    for name in ("20260101-000000", "20260102-000000", "holiday"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "run.json").write_text(json.dumps({"photos": [1]}))
    os.utime(tmp_path / "20260101-000000", (1, 1))
    os.utime(tmp_path / "holiday", (1, 1))
    assert store.prune(tmp_path, 14, 500) == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == ["20260102-000000", "holiday"]
    assert store.prune(tmp_path, 14, 0) == 1  # too big: the oldest goes


def test_a_damaged_run_does_not_hide_the_others(tmp_path):
    for name, text in (("20260101-000000", '{"photos": [1]}'), ("20260102-000000", "{broken")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "run.json").write_text(text)
    assert len(store.runs(tmp_path)) == 1
