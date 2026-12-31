# For developers

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r tests/requirements.txt
ruff check . && pytest
```

| File | What it does |
| --- | --- |
| `rover.py` | One run: quick look, closer look, home. The only file that talks to the robot. |
| `rules.py` | Every decision, without Home Assistant, so it is easy to test. |
| `alert.py` | The person alert, its buttons and the countdown. |
| `alarm_control_panel.py` | The built-in alarm. |
| `store.py` | Photos and runs on disk. |
| `http.py`, `media_source.py` | The gallery, behind the login. |
| `www/auto-matic-card.js` | The card. No build step. |

## The demo home

`demo/` is a Home Assistant with a pretend robot. It takes drawn photos, so nothing in it comes from a real home. `demo/shots.js` runs the whole story in a browser (arm, open a door, find a person, play the gallery, find the dog) and makes the pictures for the README. The rooms are drawn in 3D by `demo/scenes.py` (Blender) and finished by `demo/finish.py`. The moving pictures of the setup pages come from `demo/setup_pictures.py`.

## Rules for changes

- Only public actions and events of the Matic integration. Nothing that opens its own connection to the robot.
- Never write "safe" or "clear". Say what was seen.
- No real photos, maps, addresses or names in issues, tests or pictures.
