# Step Into the Screenshot

**Take a picture of a computer. Wreck the computer. Show the agent your picture, and you are back inside it.**

You get a real Linux desktop in your browser: a spreadsheet, a web page, notes, a terminal. An agent lives on it. Whenever the screen changes and then rests, the agent keeps that moment by itself. There is no list of saved versions to dig through. The only way back is a picture: a screenshot, a crop, or a tilted photo from your phone.

![A computer-made phone photo of the desk](seed/example/sample.jpg)

*This example is a computer-made phone photo (see [tests/phone.py](tests/phone.py)). It ships with the app, so you can press "Try the example" without taking a picture.*

**[Watch the demo (71 seconds)](demo.mp4).** It was recorded on a local copy, not on a Sprite. The phone photo in it is computer-made.

## Try it

1. Change something on the desk.
2. Take a picture with your phone or your screenshot key.
3. Press **Delete everything**. Every program closes and every file is deleted.
4. Show the picture. The agent finds the moment, marks anything that differs, and asks before it opens it.
5. About two to four seconds later the desk is back: files, windows, the web page, the half-typed line in the terminal. It is not a replay. You can go on typing.

You can also email the photo, even the next day. The agent answers with a link back in.

## How it works

| Step | What happens | Where |
|---|---|---|
| Keep | When the screen has been still for 2.5 seconds, programs save their own files, and the agent writes down windows, pages, form fields, terminal text and the line being typed | `app/server.py`, `app/desk.py`, `app/office.py` |
| Find | The photo is matched to every kept screen, then straightened with a camera model (tilt and lens bend) and its light is evened out | `app/match.py` |
| Check | The photo and the kept screen are compared in word-sized patches. The moment whose *worst* patch fits best is offered, and patches that differ are marked | `app/match.py` |
| Ask | Nothing opens until you say yes. The desk you are on now is kept first, so you can go back | `web/app.js` |
| Rebuild | A new desk starts from that moment's files, and every window goes back to its place | `app/desk.py` |
| Email | Photos arrive through the **AgentMail connector** on Sprites | `app/mail.py` |

No hidden mark goes into the picture, and no AI model is called. The agent is ordinary code that watches, decides what to keep, and answers.

Each visitor's desk has its own files, processes and network. It has no internet access and no extra rights, and cannot reach the server or other desks.

## Run it on your computer

You need Docker.

```sh
sh run-local.sh
```

Then open http://localhost:8080. Email stays off without a Sprite.

## Run it on a Sprite

> These steps follow the Sprites 2 documentation. They have not been run yet.

1. Push the image to a registry, for `linux/amd64`, with a version tag.
2. Create a Sprite from that image, with an `http` service on port 8080, and make its URL public.
3. In the Fly.io dashboard, set up the AgentMail connector and give this Sprite access to it.
4. Set `PUBLIC_URL` to the Sprite's address, so that links in emails and QR codes are right.

The key for the mailbox stays with Fly.io. The app only talks to the connector gateway, and never sees a key. It reads two things from an email: a desk code in the subject, and the first picture.

| Setting | Default | Meaning |
|---|---|---|
| `PUBLIC_URL` | the address in the browser | used in emails and QR codes |
| `AGENTMAIL_INBOX` | the first inbox | which inbox to use |
| `MAX_DESKS` | 4 | desks open at the same time |
| `KEEP` / `KEEP_ALL` | 40 / 800 | moments kept per visitor / in total |
| `SPARE` / `CLOSE` | 120 / 600 | seconds without a key or mouse before a desk may be given to someone else / is closed |
| `DESK_GB` | 2 | a desk using more memory than this is closed |

## What was tested, and what failed

The main test is a journey: use the desk at random, stop at three moments, delete everything, then show a picture of one of the three. It passes only if the right moment is offered, every window is back, at least 99% of the screen is identical, every typed word is back in its program, and the desk can still be edited. The mark (18 of 20, and never a wrong moment called "the same") was [written down first](tests/PASS_MARK.md) and never changed. Each counted run used new random journeys.

| Counted run | Result |
|---|---|
| 1 ([log](tests/JOURNEYS_seed7_failed.txt)) | **Failed, 8 of 20.** Closed desks were never really stopped, and filled the memory. One screen was judged before it had finished drawing. Both fixed |
| 2 ([log](tests/JOURNEYS_seed11.txt)) | Passed, 20 of 20, rebuilt in 1.8 to 4.4 seconds |
| 3, after more changes ([log](tests/JOURNEYS_seed12.txt)) | Passed, 20 of 20, rebuilt in 1.7 to 3.7 seconds |

An earlier, harder test of the matching alone used 96 computer-made phone photos of 12 kinds of screen. It **failed** its own mark. 91 were matched and accepted, but one never-kept drawing was accepted because the changed shape was out of view, and PDF pages managed only 4 of 8. The matcher was improved afterwards on those same photos, so it has no fresh result on all 12 kinds.

Other tests: one desk cannot reach another or the internet (`walls.py`), the email road against a stand-in mailbox (`letters.py`), the page in a real browser (`page.py`), the "Save a screenshot" button and the file picker (`save.py`), more visitors than desks (`crowd.py`), forgotten tabs (`idle.py`), memory (`memory.py`). Start a test server with `sh tests/up.sh`, then run one with `docker exec step python3 /tests/walls.py`.

**Not tested yet:** photos from a real phone, a real AgentMail inbox, and running on a real Sprite. Every phone photo in these tests was made by a program.

## What it cannot do

- It knows moments of **its own** desk only. A picture of your computer matches nothing.
- A program that was busy starts again from its files, not from the middle of its work.
- A shape that only changed colour, or a change that is out of sight in the picture, can go unnoticed. That is why it always asks.
- A crop or partial photo only proves the part it shows. The page says so.
- Anyone who has a moment's link can open a copy of it.

## Licence

MIT
