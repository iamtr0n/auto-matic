# AutoMatic for Matic (Unofficial)

<img src="docs/images/built-with-ai.svg" width="100%" alt="Built 100% with AI. Code, tests, words and pictures. A human had the idea.">

**Your robot vacuum, on watch.** Your alarm goes off, or a door opens while you are away. Your Matic drives to the spots **you** chose, such as the front door and the stairs, and sends the photos to your phone.

<p>
  <img src="docs/images/on-its-way.png" width="32%" alt="The card while the robot is out: alarm on, photos coming in, a person in the kitchen">
  <img src="docs/images/person.png" width="32%" alt="One photo opened: a person in the kitchen, with buttons for real and false alarm">
  <img src="docs/images/pet.png" width="32%" alt="Find the pet: a photo of a dog asleep on the couch">
</p>

<sub>The rooms, the person and the dog in all pictures here are drawings.</sub>

An add-on for [Home Assistant](https://www.home-assistant.io), built on **[Matic (Unofficial)](https://github.com/ProspectOre/matic-home-assistant) by [ProspectOre](https://github.com/ProspectOre)**, which connects the robot, draws the map and takes the photos. AutoMatic would be nothing without it, and contains none of its code.

## What it does

- **Goes to your alarm spots first**, then looks round the other rooms.
- **Finds its own way** around furniture and whatever else it sees.
- **Pauses a clean** to go and look, then carries on cleaning.
- **Checks by itself**, if you like: at night, and while nobody is home. It tells you every time, or only when something is off.
- **Alerts you to a person**, with the photo and a button for a false alarm. Needs an AI Task.
- **Lets you drive it** from your phone or computer, on its live map in 3D.
- **Finds your dog or cat**, as a bonus.

<img src="docs/images/controls.png" width="100%" alt="The page: a floor plan with furniture, the robot and four spots, next to the robot in 3D seen from behind, a joystick and the buttons Photo, Keep taking photos and Look all around">

## What you need

| | |
| --- | --- |
| **Required** | A Matic robot, Home Assistant **2026.10** or newer, and [Matic (Unofficial)](https://github.com/ProspectOre/matic-home-assistant) **0.6** or newer (a beta on 31 December 2026: turn on pre-releases for it in HACS) |
| **Recommended** | The [Home Assistant app](https://companion.home-assistant.io) for alerts, and an [AI Task](https://www.home-assistant.io/integrations/ai_task/) that accepts pictures, to recognise people and pets. Cloud (Gemini, OpenAI) or your own (Ollama). Without one, you look at the photos yourself |
| **Optional** | Indoor cameras with person or animal sensors, and [Frigate](docs/GUIDE.md#optional-add-frigate) |

In the Matic app, sharing data and automatic clips can both stay off. [More about those settings](docs/GUIDE.md#settings-in-the-matic-app)

## Install (about ten minutes)

**1. Connect the robot.** Install [HACS](https://hacs.xyz/docs/use/) and [Matic (Unofficial)](https://github.com/ProspectOre/matic-home-assistant), and pair your robot.

**2. Get AutoMatic.** Press the button, then **Download**, and restart Home Assistant.

[![Open AutoMatic in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=iamtr0n&repository=auto-matic&category=integration)

<sub>Button does not work? HACS > three dots > **Custom repositories** > add `https://github.com/iamtr0n/auto-matic` as an **Integration**.</sub>

**3. Set it up.** Four short pages. Turn on **Let the robot drive around and take photos**: it is off until you say yes. Also turn on **Look all the way round in each room** and **Delete AutoMatic's own photos from the robot**.

[![Set up AutoMatic](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=auto_matic)

<img src="docs/images/setup.png" width="100%" alt="1 of 4: your robot and its rooms, filled in. 2 of 4: which alarm, if any. 3 of 4: checks at night or while nobody is home. 4 of 4: phones and the AI. Then: ready, with what to do next">

**4. Choose your alarm spots. This matters most.** Without them the robot picks its own place, and that can be under a table. Open **AutoMatic** in the sidebar and choose **Add a spot**. Press where it should stand, drag toward the door, save it and press **Try it**. Front door first, then the other doors and the stairs. [Tips for good spots](docs/GUIDE.md#choose-your-alarm-spots)

<img src="docs/images/spot.png" width="100%" alt="Adding a spot: three steps at the top, and on the map a spot with an arrow toward the front door">

**5. Try it while you are home.** As an administrator, press **Quick look**. The first round takes longer, because it learns a photo spot in each room.

Have a pet? [Show it the couch](docs/GUIDE.md#for-a-pet-show-it-the-couch) first.

## Good to know

- **It is not a certified alarm.** A robot can get stuck and an AI can miss a person. It never says your house is safe, only what it saw. Keep your smoke detectors and your real alarm.
- **One photo can start the siren.** That is only if you turn the alarm part on: you then have 30 seconds to press **False alarm**. Leave it off until you know how often your AI is wrong.
- **Photos stay in your Home Assistant**, unless you choose a cloud AI or pass them on. The alert's picture link works without a login for one day, so do not forward it.
- **Your Home Assistant login is the key to a camera on wheels.** Use a strong password and two-step login. Only administrators can drive.
- **It takes photos, not video.** The live part is the map. A bag or a pet on the floor may not be on it, so be careful with the joystick.
- **Tested on one real robot, in one house.** The checks at night and while nobody is home have only run on a pretend robot so far. [What was tested](docs/GUIDE.md#what-was-tested)
- **Not affiliated with Matic Robots.** An update of the robot could break it.

All the details: [Privacy and safety](docs/GUIDE.md#privacy-and-safety)

## Built 100% with AI

A human came up with the idea and tested it at home. **Claude**, an AI, did the rest: the code, the tests, this page and the drawings. The Matic integration underneath is ProspectOre's own work.

## Use it, change it, make it yours

Free and open source (MIT). **Please do** fork it and build on it. There is a [pretend robot](docs/DEVELOPMENT.md) in here, so you do not even need a Matic.

[Report a bug](https://github.com/iamtr0n/auto-matic/issues/new?template=bug.yml) · [Share an idea](https://github.com/iamtr0n/auto-matic/issues/new?template=idea.yml) · [Report a security problem in private](SECURITY.md)

Issues are public: please leave out photos and maps of your home.

## More

- [The full guide](docs/GUIDE.md): every feature, setting and action
- [The page, the card and your own dashboard](docs/DASHBOARD.md), also for your AI assistant
- [How it got here](docs/STORY.md) and [ideas for later](docs/IDEAS.md)

**Thank you** to [ProspectOre](https://github.com/ProspectOre) for [Matic (Unofficial)](https://github.com/ProspectOre/matic-home-assistant), to [Burgess-Software](https://github.com/Burgess-Software) for the [unofficial Matic SDK](https://github.com/Burgess-Software/unofficial-matic-sdk) under it, and to the people behind Home Assistant and Frigate.
