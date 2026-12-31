# AutoMatic for Matic (Unofficial)

<img src="docs/images/built-with-ai.svg" width="100%" alt="Built 100% with AI. Code, tests, words and pictures. A human had the idea.">

**Your robot vacuum, on watch.** Your alarm goes off, or a door opens while you are away. Your Matic drives to the spots **you** chose, such as the front door and the stairs, takes photos and sends you what it finds.

- **You choose where it looks in an alarm.** Those spots always come first.
- **It finds its own way.** It knows its map, sees what stands there and drives around it.
- **It drops the cleaning for it.** If something happens during a clean, it pauses, looks, and goes on cleaning afterwards.
- **It checks by itself**, if you like: at night while you sleep, and while nobody is home. It tells you every time, or only when something is off.

AutoMatic is an add-on for [Home Assistant](https://www.home-assistant.io). It can also [find your dog or cat](#find-the-pet-dogs-and-cats).

> **Credit where it is due.** AutoMatic is built on **[Matic (Unofficial)](https://github.com/ProspectOre/matic-home-assistant) by [ProspectOre](https://github.com/ProspectOre)**. That project is what connects a Matic to Home Assistant, draws the map and takes the photos. You install it first, and AutoMatic would be nothing without it. AutoMatic is not a fork: it contains none of its code and changes nothing in it.

<p>
  <img src="docs/images/on-its-way.png" width="32%" alt="The card while the robot is out: alarm on, photos coming in, a person in the kitchen">
  <img src="docs/images/person.png" width="32%" alt="One photo opened: a person in the kitchen, with buttons for real and false alarm">
  <img src="docs/images/pet.png" width="32%" alt="Find the pet: a photo of a dog asleep on the couch">
</p>

<sub>The rooms, the person and the dog in all pictures here are drawings.</sub>

## Built 100% with AI

Yes, all of it. Every line of code, every test, this page and the drawings were made by an AI: **Claude**, working in Claude Code. A human had the idea, decided what it should do, tried the first version at home and said what was wrong.

- **What that covers:** everything in this repository. The Matic integration underneath is ProspectOre's own work.
- **What you should know:** most tests ran on a pretend robot. On one real Matic, in one house, we also tried:
  - **An alarm in the middle of a clean** (set off by us): it paused within two seconds, stood at the front door about 15 seconds after the alarm, and had looked at all four alarm spots after about a minute, each time facing the door or the stairs. After a second, longer round it drove back and went on cleaning: 16 photos, no spot missed.
  - **Quick looks and driving by hand**, from the map and with the joystick.
  - **Finding one dog**, several times. It found him, and it also missed him: behind a coffee table, with only his back end in view, and against a sunny window. [Show it the couch](#for-a-pet-show-it-the-couch) first.
  - **Not tried yet on a real one:** the [checks by itself](#checks-by-itself) at night and while nobody is home. They make the same kind of round as a quick look.
  - **Not tried at all:** a real intruder, another house, another robot. Read the code, try it while you are at home, and [report what breaks](https://github.com/iamtr0n/auto-matic/issues).

## Where it comes from

AutoMatic began as a private setup in one house. It was written again from nothing for everyone. [What the first version taught us](docs/STORY.md) is in here; its photos and its floor plan are not.

## What it is for

- **Something happened and nobody is home.** A door sensor says "open". Is it the wind, the dog walker or a stranger? The robot goes and looks, so you know before you call anyone.
- **You have no indoor cameras, or do not want them.** The robot's camera is on its dock until you need it.
- **You have cameras, but not everywhere.** The robot covers the rooms they do not.
- **Where is the dog?** Or the cat. Your cameras are asked first, then the robot looks behind and beside the furniture. See [Find the pet](#find-the-pet-dogs-and-cats).
- **You want to know that all is well.** At night, or while you are away, it makes a round [by itself](#checks-by-itself).
- **You only want a quick check.** Did I leave the back door open? The **Quick look** button looks all round in every room.

## What happens

1. **Something starts it**: your alarm, a door, an automation or a button.
2. **If it is cleaning, it pauses.** The clean goes on when it is done.
3. **Quick look.** It goes to your [alarm spots](#choose-your-alarm-spots) first, starting with the one where it happened, and then to the rooms that have none. One fast photo each, sent to your phone as one picture. You have the lay of the land.
4. **Closer look.** It goes round again and looks all round in every room.
5. **Every photo is checked**, if you choose an AI Task in Home Assistant. That can be a model in your own house. Without one, AutoMatic tells you what changed between two photos of the same place.
6. **A person is seen**: you get one alert with their photo in it. If you turned it on and the house is armed away, the alarm sounds 30 seconds later, unless you press **False alarm**.
7. **It goes home**, or back to its clean, and the run is in the gallery: play it like a film, or mark it real or false.

## Choose your alarm spots

**This is the most important thing you tell it.** Without spots the robot picks its own place in each room, and that can be under a table or with its back to the door.

1. Open **AutoMatic** in the sidebar and choose **Add a spot**.
2. **Press where the robot should stand**, 1 to 2 metres (3 to 6 feet) from the door with nothing in between, and **drag toward the door**.
3. Name it like the sensor or its area, for example "Front door". Then that sensor sends the robot there first.
4. Leave it on **In an alarm and on every round**, save it, and press **Try it** to see the photo.

Start with the front door, then the other doors, the stairs and the hallway. In every round these spots come first, in the direction you chose; on the closer look the robot also turns to see the rest of the room. Change their order under **Configure > Rooms and order**.

**How it gets there.** You only choose the place, not the way. The robot plans its own route on its map and uses its own cameras to go around furniture and whatever else it sees in its way. If it cannot reach a spot, it goes on with the next one and tells you which one it missed.

Rather stand there than use the map? Drive the robot to the place and open **Configure > Alarm spots and other places**. When the robot makes a new map, set the spots again.

## Checks by itself

Under **Configure > Checks by itself** (also a page in the setup). Off until you choose it.

- **At night**, at the time you set, while you sleep.
- **While nobody is home**, every few hours, counted from when the last person left. If someone comes back, it stops and goes home.

It goes to your alarm spots, then looks in the other rooms. You choose when you hear about it: **after every check**, or **only when something is off**: a person, a spot it could not reach, or a photo that was not checked.

- It needs an AI Task to know whether something is off. Without one you get the photos every time and look yourself.
- A person it sees is always reported at once, also when that is one of you getting a glass of water.
- It does not start while the robot cleans or while an alarm is going on.
- You can hear it drive. In a dark room its photos are black and white: on our robot, on a winter evening, doors and stairs were still clear to see.
- **Motion sensors can notice the robot.** The built-in alarm does not count them while the robot is on a round; doors still count. Another alarm does not know that, so try it once while you are home.

## Map and controls

After the setup, **AutoMatic** is in your sidebar. No dashboard to build.

<img src="docs/images/controls.png" width="100%" alt="The page: a floor plan with furniture, the robot and four spots, next to the robot in 3D seen from behind, a joystick and the buttons Photo, Keep taking photos and Look all around">

- **Follow it from behind.** While you drive you see the robot in 3D on its own map, with walls, furniture, no-go zones and stairs around it. The map is live: when the robot sees something new, it appears. Switch to eye level or look from above, drag to look around it, zoom in, or use the full screen on a phone.
- **It stops, and you see what it sees.** Let go of the joystick or let it arrive, and it takes a photo and shows it. Go back through the photos of this visit with the arrows.
- **See where it is**, on the robot's own map, from above.
- **Put your spots on the map.** Press where it should stand, drag to where it should look, and press **Try it** to see the photo.
- **Drive it.** Tap a room and it finds its own way, or use the joystick.
- **Keep taking photos** takes a new one each time it can, about every ten seconds at best.
- **Look all around** takes eight photos while it turns, and joins them into a view you can drag around in.

<img src="docs/images/spot.png" width="100%" alt="Adding a spot: three steps at the top, and on the map a spot with an arrow toward the front door">

Good to know:

- **The live part is the map, the pictures are photos.** The robot sends no video and takes no photo while it moves.
- **With the joystick you are the driver.** Sent to a place, the robot finds its own way around things. The joystick knows only what is on its map. It slows down near walls and furniture and stops in front of them, and before no-go zones, stairs and the edge of the map. A bag, a pet or a chair that was moved a moment ago may not be there, and it does not look behind it. Tapping the map is the careful way: then the robot steers itself. Try the joystick first while you are in the room.
- **From anywhere** you can open Home Assistant: phone, tablet or computer. On a slow connection what you see is a little behind, so tick **Drive slowly**.
- Let go of the joystick, close the page or lose the connection, and it stops within about a second. A place you tapped it still drives to. Left alone, it drives home after ten minutes.
- You cannot drive it by hand while it cleans or below 15% battery. An alarm always goes first and takes the robot over.
- Only administrators can see the map and drive. Everyone else sees the buttons and photos of the watchdog.

Want it on your own dashboard, or have an AI fit it in for you? See [The page, the card and your own dashboard](docs/DASHBOARD.md).

## Find the pet (dogs and cats)

Press **Find pet** on the card, or run the action `auto_matic.find_pet`.

1. **Your cameras first.** Under **Configure > Find the pet**, choose the animal sensors of your indoor cameras. Any make will do, as long as Home Assistant shows a sensor that turns on for an animal. If one sees your pet, you are told where and the robot stays on its dock.
2. **Where it was last.** Otherwise the robot starts in the area where a camera saw it last.
3. **More than one side.** It starts at the places your pet likes and looks straight at the couch or bed there, then all round everywhere else. **[Show it your couch](#for-a-pet-show-it-the-couch) first**, or it can drive past a sleeping dog.
4. **It stops when the pet is found**, by the robot or by a camera that sees it in the meantime. You get the photo. If not, you get the place where it was last seen.

**What you need.** The robot takes photos; something has to recognise the animal in them. You do **not** need Frigate.

| You have | What *Find pet* does |
| --- | --- |
| Only the robot | It drives round and takes the photos. **You** look for your pet in them. |
| **+ an AI Task** (enough by itself) | Each photo is checked for a dog or cat, and the robot stops at the one that shows it. Any AI Task that accepts pictures works, for example Google Gemini or OpenAI in the cloud, or Ollama with a vision model on your own computer. |
| **+ cameras with an animal sensor** | They are asked first, and tell the robot where to begin. UniFi Protect, Reolink, Frigate and others have such sensors. |

**Cats:** the robot looks from the floor. It sees under and beside furniture and the edge of a couch, but not the top of a cupboard, a window sill or another floor of the house.

With **Look all the way round in each room** on, every room gets three or four photos; without it, one. Places you taught it for **every time** are seen from all sides. Places taught only for your pet get three photos toward the couch or bed, and an alarm or patrol never goes there. The first run on a new map takes longer: the robot learns where it can stand in each room. The last place is forgotten when Home Assistant restarts. For your own automations there is the event `auto_matic_pet`.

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

For the last one there is a blueprint, "Start when something happens" ([import it](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fiamtr0n%2Fauto-matic%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fauto_matic%2Fstart_on_trigger.yaml)): pick your sensors and, if you like, "only while everyone is away".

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
| **Required** | [Matic (Unofficial)](https://github.com/ProspectOre/matic-home-assistant) by ProspectOre, **0.6** or newer. On 31 December 2026 that is still a beta: in HACS, turn on pre-releases for it | The connection to the robot. After pairing you do not need its pages: AutoMatic's own setup does the rest |
| Recommended | [Your alarm spots](#choose-your-alarm-spots), set once on the map | It is where the robot looks first when something happens |
| Recommended | The [Home Assistant app](https://companion.home-assistant.io) on your phone | Alerts with the photo |
| Recommended | An [AI Task](https://www.home-assistant.io/integrations/ai_task/) that accepts pictures: cloud (Google Gemini, OpenAI) or your own (Ollama with a vision model) | Recognises people, dogs and cats |
| Optional | Indoor cameras with person or animal sensors, any make | Extra alerts; where your pet was last seen |
| Optional | [Frigate](https://frigate.video) | Another pair of eyes. **Not needed**, also not for pets |
| Optional | [HACS](https://hacs.xyz) | Easier install and updates |

It installs no extra Python packages. When the connection to the robot is missing, too old or not paired, the setup says which and links to the fix. If it goes missing later, you see it under Settings > Repairs, and the alarm and the gallery keep working. The other project and the AI are not bundled: they stay separate, so you get their updates and choose your own AI.

### Settings in the Matic app

| In the Matic app | Set it to | Why |
| --- | --- | --- |
| **Settings > Connectivity > Add another user > Pairing mode** | On, only while you pair | This is how Home Assistant gets access to the robot. It goes over Bluetooth, once |
| **Share robot debugging data** | **Off is fine** | This sends data about the robot to Matic. AutoMatic does not need it: photos were tested with it off |
| **Automatic clips** when the robot runs into trouble | **Off is fine** | See below. If you want them, also choose to be **asked for each clip** before it is shared |

There is no photo switch to look for in the Matic app. The one that matters is in AutoMatic's own setup: **Let the robot drive around and take photos**.

**Does the robot make videos by itself?** It can, if you turn that on in the Matic app: a short clip when it gets into trouble, for example when it is stuck or tipped over. Turning it on also turns on *Share robot debugging data*. AutoMatic does not use it, does not turn it on and never asks for video: it takes single photos and plays them after each other.

After pairing, Home Assistant talks to the robot over your own network, not through Matic. What the Matic app and robot send to Matic is between you and them: see [their privacy policy](https://maticrobots.com/privacy-policy). Names in the app can change with an update.

### Steps (about ten minutes)

**1. The robot in Home Assistant.** Skip this if you already have it. Install [HACS](https://hacs.xyz/docs/use/), then [Matic (Unofficial)](https://github.com/ProspectOre/matic-home-assistant) as its page explains, and pair your robot.

**2. Get AutoMatic.** Press the button, then **Download**, and restart Home Assistant.

[![Open AutoMatic in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iamtr0n&repository=auto-matic&category=integration)

Button does not work? In HACS, open the three dots > **Custom repositories**, add `https://github.com/iamtr0n/auto-matic` as an **Integration** and download it. Without HACS: copy the folder `custom_components/auto_matic` into `custom_components` in your configuration folder.

**3. Set it up.** Press the button and answer four short pages: robot, alarm, checks by itself, alerts. Your robot and its rooms are already filled in. Turn on **Let the robot drive around and take photos**: it is off until you say yes. Two more boxes are off as well and worth turning on: **Look all the way round in each room** and **Delete AutoMatic's own photos from the robot**. You never need to have used the robot's photos before. Not sure about the alarm? Choose **None, I start it myself**; you can change it later.

[![Set up AutoMatic](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=auto_matic)

<img src="docs/images/setup.gif" width="300" alt="The whole setup: robot, alarm, checks by itself, alerts, ready">

What you see, page by page:

<img src="docs/images/setup.png" width="100%" alt="1 of 4: your robot and its rooms, filled in. 2 of 4: which alarm, if any. 3 of 4: checks at night or while nobody is home. 4 of 4: phones and the AI. Then: ready, with what to do next">

**4. Choose your alarm spots.** Open **AutoMatic** in the sidebar and choose **Add a spot**: your front door first, then other doors and the stairs. Press **Try it** for each. [More about spots](#choose-your-alarm-spots). The card for your own dashboard is under **Edit > Add card > AutoMatic**.

**5. Try it while you are at home.** Press **Quick look**, then run the action `auto_matic.test_alert`. Do this as an administrator. With **Look all the way round in each room** on, this first round takes longer, because it saves one photo spot per room, named like "AutoMatic Kitchen". An alarm cannot save spots, only use them; without them it takes one photo per room. For pets, open **Configure > Find the pet**, then press **Find pet**.

### For a pet: show it the couch

Only if you want it to find a dog or cat. The robot looks from the floor, and from the middle of a room a coffee table can hide the seat. In our own living room that happened: sixteen photos, and none showed the seat of the big couch.

1. Choose **Add a spot** and press where nothing stands between the robot and the seat, about 1 to 2 metres (3 to 6 feet) away. Right in front it only sees the edge.
2. **Drag toward the seat**, not toward a bright window: against the sun a pet disappears in the photo.
3. Choose **Only to find a pet**, save it and press **Try it**. Can you see the seat? If not, move the spot.

Two spots for one couch, left and right, see the most. Do the same for beds and big chairs. An alarm never goes to these spots.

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

- **No connection of its own.** Rounds, spots and "go to this room" use the public actions of the Matic integration and its own checks. The page needs more than those offer: for the joystick, a single photo and the map it uses the Matic integration from the inside, over the connection that is already there. An update of that integration can break those parts until AutoMatic follows. AutoMatic does not change the robot's software and holds no key or password of it.
- **No login, no robot.** Everything goes through Home Assistant: starting the robot, stopping it and seeing its photos all need a Home Assistant login with the right to do so. AutoMatic opens no port and cannot pair a robot. So your Home Assistant login is the key to a camera on wheels: use a strong password and two-step login.
- **Only administrators drive.** The map, the joystick and the spots need an administrator, checked by Home Assistant and not only hidden on the page. Your no-photo rooms count here too.
- **Photos are off until you say yes.** The setup asks once and passes your yes to the privacy page of the Matic integration. Your other choices there, such as no-photo rooms, are not touched. Turn it off there and AutoMatic takes no more photos.
- **Photos stay in Home Assistant**, in the folder `auto_matic`, behind your login. The robot itself holds only about ten photos and then silently takes no more, so with **Delete AutoMatic's own photos from the robot** on, AutoMatic deletes the ones it took as soon as Home Assistant has them. Those do not stay in the Matic app. It is on from the start and you can switch it off; photos you took yourself are left alone (only one you take in the Matic app in the same few seconds as a photo from the page could be mistaken for ours). If the robot is full of your own photos AutoMatic tells you. AutoMatic's copies in Home Assistant are deleted after 14 days or as you set. Until then they are also in your Home Assistant backups, and the folder stays when you remove the integration: delete it yourself. Three things can carry them further, and all are your choice: the notification to your phone (its picture link works without a login for one day, so do not forward it), an AI Task that runs in the cloud, and Frigate, which keeps its own copies.
- **It is not an alarm company.** A robot can be stuck, empty, closed in or offline. A model can miss a person: in our own photos a small local one missed someone on a couch in front of a bright window about one time in five. So every "no" is asked twice and every room is seen from several sides, and it can still be wrong. AutoMatic never tells you the house is safe, only what it saw. Do not use it in place of smoke detectors, a certified alarm or emergency services.
- **During a clean** only an alarm, a trigger or **Start watchdog** interrupts it. The robot pauses, looks and goes on where it stopped; if that fails it goes to its dock and tells you. **Stop and go home** ends the clean too. A quick look, a patrol or a search for your pet waits until you stop the clean yourself. Below 15% battery it does not go. Otherwise the robot drives to its dock after every round, and a new one waits until it is there.
- **One answer can start the countdown.** With an AI Task and the alarm turned on, a single photo judged "person" starts the 30 seconds. Leave the alarm part off until you have seen how often your model is wrong.
- **It keeps its distance from trouble.** It does not start a trip while a smoke, gas or leak sensor you chose is on (one that starts during a trip is seen before the next trip), and it never follows anyone.
- **Tell the people you live with.** A camera that drives around is something everyone in the house should know about.

Found a security problem? Please report it in private, see [SECURITY.md](SECURITY.md).

**Not affiliated with Matic Robots.** Matic is their trademark. The Matic integration is a community project that uses the robot's local connection; an update of the robot may change or end that, and then AutoMatic stops too. Read Matic's terms and decide for yourself whether this is for you.

## Use it, change it, make it yours

AutoMatic is free and open source (MIT). **Please do** install it, fork it, take it apart and build something of your own from it. You do not have to ask.

- **Something broken?** [Report it](https://github.com/iamtr0n/auto-matic/issues/new?template=bug.yml). It has been tried on one robot in one house, so your report helps everyone.
- **An idea?** [Tell us](https://github.com/iamtr0n/auto-matic/issues/new?template=idea.yml), or take one from [Ideas for later](docs/IDEAS.md).
- **Built something?** Open a pull request. [For developers](docs/DEVELOPMENT.md) shows how to try everything with a pretend robot, so you do not even need a Matic.

Issues are public: please leave out photos and maps of your home.

## Thank you

- **[ProspectOre](https://github.com/ProspectOre)**, who made [Matic (Unofficial)](https://github.com/ProspectOre/matic-home-assistant). The map, the photo spots, the photo trips and the care for privacy are all theirs. Without that work there would be nothing here. If any of this is useful in the integration itself, please take it: that is what the license is for.
- **[Burgess-Software](https://github.com/Burgess-Software)**, for the [unofficial Matic SDK](https://github.com/Burgess-Software/unofficial-matic-sdk) under it, and for working out how the robot is steered: the joystick is built on that.
- The people behind **Home Assistant** and **Frigate**.
- **Matic**, for a robot good enough to make you want this.

## More

- [The page, the card and your own dashboard](docs/DASHBOARD.md)
- [How it got here](docs/STORY.md)
- [Ideas for later](docs/IDEAS.md)
- [For developers](docs/DEVELOPMENT.md)

MIT license.
