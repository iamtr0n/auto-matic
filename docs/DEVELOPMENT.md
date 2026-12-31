# For developers

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r tests/requirements.txt
ruff check . && pytest
```

| File | What it does |
| --- | --- |
| `rover.py` | One run: quick look, closer look, home. |
| `clean.py` | Something happens during a clean: pause it, visit the stops one by one, go on with it. |
| `checks.py` | Rounds by itself, at night and while nobody is home. |
| `drive.py` | Driving by hand: joystick, a tap on the map, photos, all around, spots. Administrators only. |
| `matic.py` | The public actions of the Matic integration. |
| `link.py` | The only file that looks inside the Matic integration: map, position, joystick, single photo. If an update of it breaks something, look here first. |
| `rules.py` | Every decision, without Home Assistant, so it is easy to test. |
| `alert.py` | The person alert, its buttons and the countdown. |
| `alarm_control_panel.py` | The built-in alarm. |
| `store.py` | Photos and runs on disk. |
| `http.py`, `media_source.py` | The gallery and the commands of the page, behind the login. |
| `www/auto-matic-card.js` | The card. No build step. |
| `www/page/` | The page in the sidebar: `map.js` from above, `chase.js` in 3D, `around.js` all around. No build step either. |

## The demo home

`demo/` is a Home Assistant with a pretend robot. It takes drawn photos, so nothing in it comes from a real home. `demo/shots.js` runs the whole story in a browser (arm, open a door, find a person, play the gallery, find the dog) and makes the pictures for the README. `demo/page.js` does the same for the page with the map: it adds spots, drives, follows and looks around. The rooms are drawn in 3D by `demo/scenes.py` (Blender) and finished by `demo/finish.py`. The moving pictures of the setup pages come from `demo/setup_pictures.py`.

## Rules for changes

- Use the public actions of the Matic integration where they exist. What they cannot do goes through `link.py` and nowhere else. Never open a connection to the robot, and never go around its privacy settings, no-photo rooms or administrator checks.
- Anything that makes the robot move must also stop it when the page, the network or the task goes away.
- Never write "safe" or "clear". Say what was seen.
- No real photos, maps, addresses or names in issues, tests or pictures.
