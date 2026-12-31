# AutoMatic for Matic (Unofficial)

<img src="docs/images/built-with-ai.svg" width="100%" alt="Built 100% with AI. Code, tests, words and pictures. A human had the idea.">

**Your robot vacuum, on watch.** When your alarm goes off, a door opens while you are away, or you press a button, your Matic drives from room to room, takes a photo in each one and sends you what it finds.

AutoMatic is an add-on for [Home Assistant](https://www.home-assistant.io), and it can also **find your dog or cat**.

> **Credit where it is due.** AutoMatic is built on **[Matic (Unofficial)](https://github.com/ProspectOre/matic-home-assistant) by [ProspectOre](https://github.com/ProspectOre)**. That project is what connects a Matic to Home Assistant, draws the map and takes the photos. You install it first, and AutoMatic would be nothing without it. AutoMatic is not a fork: it contains none of its code and changes nothing in it.

<p>
  <img src="docs/images/on-its-way.png" width="32%" alt="The card while the robot is out: alarm on, photos coming in, a person in the kitchen">
  <img src="docs/images/person.png" width="32%" alt="One photo opened: a person in the kitchen, with buttons for real and false alarm">
  <img src="docs/images/pet.png" width="32%" alt="Find the pet: a photo of a dog asleep on the couch">
</p>

<sub>The rooms, the person and the dog in these three pictures are drawings.</sub>

## Built 100% with AI

Yes, all of it. Every line of code, every test, this page and the drawings were made by an AI: **Claude**, working in Claude Code. A human had the idea, decided what it should do, tried the first version at home and said what was wrong.

- **What that covers:** everything in this repository. The Matic integration underneath is ProspectOre's own work.
- **What you should know:** this public version has been tested mostly against a pretend robot, and on one real Matic: a quick look round four places and one search that found the dog. The alarm part has not been tried in a real house. Read the code, try it while you are at home, and [report what breaks](https://github.com/iamtr0n/auto-matic/issues).

## Where it comes from

AutoMatic began as a private setup in one house. It was written again from nothing for everyone. [What the first version taught us](docs/STORY.md) is in here; its photos and its floor plan are not.

## What it is for

- **Something happened and nobody is home.** A door sensor says "open". Is it the wind, the dog walker or a stranger? The robot goes and looks, so you know before you call anyone.
- **You have no indoor cameras, or do not want them.** The robot's camera is on its dock until you need it.
- **You have cameras, but not everywhere.** The robot covers the rooms they do not.
- **Where is the dog?** Or the cat. Your cameras are asked first, then the robot looks behind and beside the furniture. See [Find the pet](#find-the-pet-dogs-and-cats).
- **You only want a quick check.** Did I leave the back door open? One photo per area.

## What happens

1. **Something starts it**: your alarm, a door, an automation or a button.
2. **Quick look.** One photo per area, starting where it happened, sent to your phone as one picture. You have the lay of the land.
3. **Closer look.** It goes round again and also turns around at your saved spots.
4. **Every photo is checked**, if you choose an AI Task in Home Assistant. That can be a model in your own house. Without one, AutoMatic tells you what changed between two photos of the same place.
5. **A person is seen**: you get one alert with their photo in it. If you turned it on and the house is armed away, the alarm sounds 30 seconds later, unless you press **False alarm**.
6. **It goes home**, and the run is in the gallery: play it like a film, or mark it real or false.

## Find the pet (dogs and cats)

Press **Find pet** on the card, or run the action `auto_matic.find_pet`.

1. **Your cameras first.** Under **Configure > Find the pet**, choose the animal sensors of your indoor cameras. Any make will do, as long as Home Assistant shows a sensor that turns on for an animal. If one sees your pet, you are told where and the robot stays on its dock.
2. **Where it was last.** Otherwise the robot starts in the area where a camera saw it last.
3. **More than one side.** It turns all the way round at your saved spots and takes one photo at each *place it likes*. Save two of those for a couch, one from each side: a pet in front of a bright window cannot be seen from the front.
4. **It stops when the pet is found**, by the robot or by a camera that sees it in the meantime. You get the photo. If not, you get the place where it was last seen.

**What you need.** The robot takes photos; something has to recognise the animal in them. You do **not** need Frigate.

| You have | What *Find pet* does |
| --- | --- |
| Only the robot | It drives round and takes the photos. **You** look for your pet in them. |
| **+ an AI Task** (enough by itself) | Each photo is checked for a dog or cat, and the robot stops at the one that shows it. Any AI Task that accepts pictures works, for example Google Gemini or OpenAI in the cloud, or Ollama with a vision model on your own computer. |
| **+ cameras with an animal sensor** | They are asked first, and tell the robot where to begin. UniFi Protect, Reolink, Frigate and others have such sensors. |

**Cats:** the robot looks from the floor. It sees under and beside furniture and the edge of a couch, but not the top of a cupboard, a window sill or another floor of the house.

Rooms get one photo each, saved spots four; that is what the Matic integration allows. The last place is forgotten when Home Assistant restarts. For your own automations there is the event `auto_matic_pet`.

## Works on its own, better with eyes

**You do not need Frigate, an AI or any other camera.** Start with the basic setup and add eyes when you want them. Nothing has to be installed again: both are a field in the options.

| Setup | What you need | What you get |
| --- | --- | --- |
| **Basic** | The robot | It drives, takes the photos, sends them to your phone and tells you what changed between two photos of the same place. The alarm, the gallery and the card all work. **You** look for people. |
| **+ AI Task** | Any AI Task in Home Assistant, local or cloud | Each photo is checked for a person. You get an alert with that photo, and the alarm can sound. |
| **+ Frigate** | A Frigate server | Frigate watches the robot's photos, and your other indoor cameras can raise the alert too. [How to add it](#optional-add-frigate). |

You can use both.

## Three ways to start it

| You have | Choose | What starts the robot |
| --- | --- | --- |
| Nothing yet | **Built-in alarm** | Your door, window and motion sensors. It can arm when everyone has left and disarm when someone is back. |
| An alarm in Home Assistant | **Your existing alarm** | That alarm going off. |
| Your own automations | **No alarm** | The buttons, or the action `auto_matic.start`. |

For the last one there is a blueprint, "Start when something happens" ([import it](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fiamtr0n%2Fauto-matic%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fautomatic%2Fstart_on_trigger.yaml)): pick your sensors and, if you like, "only while everyone is away".

```yaml
action: auto_matic.start
data:
  reason: Kitchen window opened
  first: Kitchen
```

Other actions: `quick_look`, `patrol` (keeps going for the minutes you set), `find_pet`, `stop`, `person_seen` (another camera saw someone), `judge` and `test_alert`. Three events are there for your own automations: `auto_matic_person`, `auto_matic_pet` and `auto_matic_finished`.

## Install

### Everything it depends on

| | What | For |
| --- | --- | --- |
| **Required** | A **Matic** robot vacuum, paired | The camera on wheels |
| **Required** | [Home Assistant](https://www.home-assistant.io) **2026.10** or newer | Runs everything |
| **Required** | [Matic (Unofficial)](https://github.com/ProspectOre/matic-home-assistant) by ProspectOre, **0.6** or newer. On 31 December 2026 that is still a beta: in HACS, turn on pre-releases for it | Talks to the robot. Turn on **Allow photo trips** in it |
| Recommended | Saved photo spots in Matic Map | Better views; needed for photos from several sides |
| Recommended | The [Home Assistant app](https://companion.home-assistant.io) on your phone | Alerts with the photo |
| Recommended | An [AI Task](https://www.home-assistant.io/integrations/ai_task/) that accepts pictures: cloud (Google Gemini, OpenAI) or your own (Ollama with a vision model) | Recognises people, dogs and cats |
| Optional | Indoor cameras with person or animal sensors, any make | Extra alerts; where your pet was last seen |
| Optional | [Frigate](https://frigate.video) | Another pair of eyes. **Not needed**, also not for pets |
| Optional | [HACS](https://hacs.xyz) | Easier install and updates |

It installs no extra Python packages. The setup stops and tells you when the Matic integration is missing. The other project and the AI are not bundled: they stay separate, so you get their updates and choose your own AI.

### Steps (about ten minutes)

**1. The robot in Home Assistant.** Skip this if you already have it. Install [HACS](https://hacs.xyz/docs/use/), then [Matic (Unofficial)](https://github.com/ProspectOre/matic-home-assistant) as its page explains, and pair your robot.

**2. Allow photos.** In **Matic Map > Robot settings > Photo privacy**, turn on **Allow photo trips**. Under **Photos**, save a few spots with a good view.

**3. Get AutoMatic.** Press the button, then **Download**, and restart Home Assistant.

[![Open AutoMatic in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iamtr0n&repository=auto-matic&category=integration)

Button does not work? In HACS, open the three dots > **Custom repositories**, add `https://github.com/iamtr0n/auto-matic` as an **Integration** and download it. Without HACS: copy the folder `custom_components/auto_matic` into `custom_components` in your configuration folder.

**4. Set it up.** Press the button and answer three short pages: robot, alarm, alerts. Your robot and its rooms are already filled in. Not sure about the alarm? Choose **None, I start it myself**; you can change it later.

[![Set up AutoMatic](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=auto_matic)

<img src="docs/images/setup.gif" width="300" alt="The whole setup: robot, alarm, alerts, ready">

What you see, page by page:

<img src="docs/images/setup.png" width="100%" alt="1 of 3: your robot and its rooms, filled in. 2 of 3: which alarm, if any. 3 of 3: phones and the AI. Then: ready, with three things to do">

**5. Add the card.** On a dashboard: **Edit > Add card > AutoMatic**.

**6. Try it while you are at home.** Press **Quick look**, then run the action `auto_matic.test_alert`. For pets, open **Configure > Find the pet**, then press **Find pet**.

To remove it, delete the integration. The Matic integration stays as it was.

## Optional: add Frigate

Skip this part if you do not run Frigate. With it, the robot becomes a camera in your camera system.

A security camera is three things: something that takes pictures, something that looks at them, and something that acts. Here those are three separate parts:

| Part | Who does it |
| --- | --- |
| Takes the picture, from a place it drives to | The Matic, through its integration |
| Looks at it | [Frigate](https://frigate.video), an AI Task, or both |
| Acts: alert, siren, lights, next stop | Home Assistant with AutoMatic |

Frigate expects a video stream, and the robot has none. But it is happy to watch **one picture file that keeps changing**. So the robot becomes one more camera in Frigate, one that can drive.

**1. Write each new photo to a file** (a Home Assistant automation):

```yaml
alias: Robot photo to Frigate
triggers:
  - trigger: state
    entity_id: image.automatic_latest_photo
conditions:
  - "{{ trigger.to_state.state not in ['unknown', 'unavailable'] }}"
actions:
  - action: image.snapshot
    target:
      entity_id: image.automatic_latest_photo
    data:
      filename: /media/automatic-latest.jpg
```

**2. Give Frigate that file as a camera.** Frigate must see the same `/media` folder, and the file must exist, so do one quick look first.

```yaml
cameras:
  rover:
    ffmpeg:
      hwaccel_args: []
      inputs:
        - path: /media/automatic-latest.jpg
          input_args: -re -loop 1 -framerate 2 -f image2
          roles: [detect]
    detect:
      width: 960   # the size of your own photo file
      height: 790
      fps: 2
    objects:
      track: [person, dog, cat]
```

**3. Tell AutoMatic.** In its options, under **Person sensors**, choose Frigate's person sensor of this camera, and those of your other indoor cameras if you have them.

Good to know:

- Frigate finds whole people well. Legs under a table or someone half out of the picture are easier for an AI Task, so using both is best.
- A person sensor only alerts while your alarm is armed away or ringing, or while the robot is out for a trigger. At other times it is probably you. Without an alarm, your own automation can call `auto_matic.person_seen`, which always alerts.
- An alert that comes from a person sensor has no photo in it. An alert from the AI Task does.
- **Close Frigate's open door.** Its port 5000 has no login: anyone who can reach it sees these photos. Limit that port, use 8971 for people, and never open either to the internet without protection.
- Leave outside cameras out. A person on the pavement is not a reason to sound an alarm.

## Privacy and safety

- **Only the front door.** AutoMatic talks to the robot through public actions of the Matic integration: `run_photo_tour`, the event `matic_robot_photo_taken`, and Home Assistant's own "return to dock". It does not open a connection to the robot, does not read or change its software, and holds no key or password of it.
- **No login, no robot.** Everything goes through Home Assistant: starting the robot, stopping it and seeing its photos all need a Home Assistant login with the right to do so. AutoMatic opens no port and cannot pair a robot. So your Home Assistant login is the key to a camera on wheels: use a strong password and two-step login.
- **Your consent stays where it was.** Photos only work after you allow photo trips in the Matic integration, and stop when you turn that off.
- **Photos stay in Home Assistant**, in the folder `auto_matic`, behind your login. They are deleted after 14 days or as you set. Until then they are also in your Home Assistant backups, and the folder stays when you remove the integration: delete it yourself. Three things can carry them further, and all are your choice: the notification to your phone (its picture link works without a login for one day, so do not forward it), an AI Task that runs in the cloud, and Frigate, which keeps its own copies.
- **It is not an alarm company.** A robot can be stuck, empty, closed in or offline. A model can miss a person. AutoMatic never tells you the house is safe, only what it saw. Do not use it in place of smoke detectors, a certified alarm or emergency services.
- **It cannot interrupt a clean.** The Matic integration refuses a photo trip while the robot is cleaning or paused. If something happens then, you get a message that the robot could not look. Plan cleaning for when you are at home.
- **One answer can start the countdown.** With an AI Task and the alarm turned on, a single photo judged "person" starts the 30 seconds. Leave the alarm part off until you have seen how often your model is wrong.
- **It keeps its distance from trouble.** It does not start a trip while a smoke, gas or leak sensor you chose is on (one that starts during a trip is seen before the next trip), and it never follows anyone.
- **Tell the people you live with.** A camera that drives around is something everyone in the house should know about.

Found a security problem? Please report it in private, see [SECURITY.md](SECURITY.md).

**Not affiliated with Matic Robots.** Matic is their trademark. The Matic integration is a community project that uses the robot's local connection; an update of the robot may change or end that, and then AutoMatic stops too. Read Matic's terms and decide for yourself whether this is for you.

## Thank you

- **[ProspectOre](https://github.com/ProspectOre)**, who made [Matic (Unofficial)](https://github.com/ProspectOre/matic-home-assistant). The map, the saved spots, the photo trips and the care for privacy are all theirs. Without that work there would be nothing here. If any of this is useful in the integration itself, please take it: that is what the license is for.
- **[Burgess-Software](https://github.com/Burgess-Software)**, for the [unofficial Matic SDK](https://github.com/Burgess-Software/unofficial-matic-sdk) under it.
- The people behind **Home Assistant** and **Frigate**.
- **Matic**, for a robot good enough to make you want this.

## More

- [How it got here](docs/STORY.md)
- [Ideas for later](docs/IDEAS.md)
- [For developers](docs/DEVELOPMENT.md)

MIT license.
