# How it got here

**Built 100% with AI.** A human had the ideas, tried them at home and complained. Claude wrote all of the code, the tests and the words, this page too.

It started with a simple thought: the house already has a robot that knows every room, drives by itself and has a camera. Why does it only look at the floor?

**First, drive and look.** A dashboard with a map, a way to send the robot somewhere and the photo it took there. Fun, but you had to be the guard.

**Then, a guard.** The alarm goes off, the robot goes. The first version went straight to one spot and stayed there. That was wrong: in the first minute you want to know about the *whole* house. So now there is a quick look first, one photo per area, and the closer look after that.

**Then, a camera system.** Photos in a folder do not wake anyone up. Showing the newest photo to Frigate as if it came from a camera did. From then on Home Assistant could treat the robot like any other camera.

**Then, the misses.** These taught us the most:

- *Legs under a table.* A detector trained on whole people does not always see half of one. A second look by a small vision model, running at home, does.
- *A photo from under the furniture.* The robot had chosen the middle of a room by itself. Now it goes to spots a person picked.
- *Too many messages.* "Video saved" is not news. A person is. There is one alert with the photo in it, and it is replaced, not repeated.
- *A sure tone.* "All clear" is a promise no camera can make. It says "Nobody recognised. That does not mean the house is clear."
- *Pictures that stutter.* Photos taken seconds apart look like a slide show. The gallery blends them, but it never invents a picture.

**Then, everyday life.** A robot vacuum also has to vacuum:

- *The alarm goes off during a clean.* The private version now pauses the clean, looks around and drives back. In its first real test it returned to within about a centimetre and finished the room.
- *The couch that looked like a person.* It learned how each spot usually looks, so the same couch in the same light does not raise the alarm. In live use this is still unproven.
- *Stops for nothing.* It sometimes stops for "something new in its way" when nobody can say what. Not solved yet.

**And then, for everyone.** The first version was built around one house. This one was written again from nothing, using only what the Matic integration offers to everybody, with an optional alarm for people who have none.
