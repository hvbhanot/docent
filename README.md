<p align="center"><img src="docs/logo.svg" width="96" alt="Docent logo: a person standing beside a curve, together forming a D"></p>
<h1 align="center">Docent</h1>
<p align="center">A tutor that talks, writes and draws on a whiteboard, running on your own Ollama models.</p>

[![Docent in 25 seconds: a question is typed, the marker draws a curve and its tangent on the board, and a popup question is answered](docs/docent.gif)](docs/docent.mp4)

<p align="center"><a href="docs/docent.mp4">Watch it with sound</a> (25 seconds)</p>

Give Docent a topic, a problem or your notes. It plans a course, teaches it aloud one section at a time, and stops to check that you are following. You can interrupt with a question whenever you like.

![A lesson on derivatives: the transcript on the left, and the whiteboard with a hand-drawn graph on the right](docs/lesson.png)

## Set up

![Whiteboard: 1. Install Ollama. 2. Pull a teacher and a voice. 3. Run python3 server.py. 4. Open 127.0.0.1:8777](docs/setup.png)

Docent is built and tested on macOS, and also runs on Linux. It needs Python 3 and has no Python packages to install. On Linux it cannot read old `.doc` and `.rtf` files.

**1. Install [Ollama](https://ollama.com/download)** and open it. The voice below needs version 0.40.9 or newer.

**2. Pull a teacher and a voice.**

```sh
ollama signin                               # only for cloud models
ollama pull deepseek-v4.1-flash:cloud       # the teacher
ollama pull phonon                          # the voice, 112 MB, runs on your Mac
```

The teacher can be any Ollama chat model. Names ending in `cloud` run on Ollama's servers, and the rest run on your Mac. Small local models work, but they explain and draw less well.

**3. For PDFs, install poppler** (optional).

```sh
brew install poppler
```

**4. Download and start Docent.**

```sh
git clone https://github.com/hvbhanot/docent.git
cd docent
python3 server.py
```

The first time, it asks you to create the admin account. Lessons from an older version of Docent move into it.

**5. Open <http://127.0.0.1:8777>** and sign in. Press Ctrl+C in the terminal to stop. If that port is taken, pick another one with `python3 server.py 9000`.

## Accounts

Everyone who uses Docent signs in, and has their own lessons and settings.

- **To join**, choose **Ask for an account** on the sign-in screen. You can sign in once the admin allows you.
- **The admin** allows, blocks and deletes people in **Settings > People**. Settings shows how many are waiting. Blocking someone keeps their lessons. Deleting them does not.
- **Forgotten password:** in the folder with `server.py`, run `python3 server.py password NAME`. This works for the admin too.

After 10 wrong passwords in a row, a name can only be tried every 15 minutes. People who are already signed in are not affected.

## Share it from a Raspberry Pi

This runs Docent on a Raspberry Pi 5 with Ollama in Docker, and lets people reach it at your own address through a tunnel. The example uses a [Cloudflare Tunnel](https://developers.cloudflare.com/tunnel/setup/), which needs a domain on Cloudflare.

**1. Start Ollama.** `127.0.0.1` in the `-p` option matters: without it, anyone on your network can use Ollama without signing in.

```sh
docker run -d --restart unless-stopped -v ollama:/root/.ollama -p 127.0.0.1:11434:11434 --name ollama ollama/ollama
docker exec -it ollama ollama signin
docker exec ollama ollama pull deepseek-v4.1-flash:cloud
docker exec ollama ollama pull phonon
```

Use a cloud model as the teacher, because chat models that run on the Pi itself are slow. If the voice is slow too, choose "Your device's own voice" in **Settings > Voice**.

**2. Copy Docent to the Pi.** Run this on your Mac, in this folder, with your own user name and Pi address. To update the Pi later, run the second line again and restart Docent.

```sh
ssh pi@raspberrypi.local mkdir -p docent
scp server.py index.html pi@raspberrypi.local:docent/
```

Then create the admin account on the Pi. Press Ctrl+C once it is running.

```sh
sudo apt install poppler-utils
cd docent
python3 server.py
```

**3. Keep it running.** Save this as `/etc/systemd/system/docent.service`, with your own user name, folder and address:

```ini
[Unit]
Description=Docent
After=network-online.target docker.service

[Service]
User=pi
WorkingDirectory=/home/pi/docent
ExecStart=/usr/bin/python3 server.py docent.example.com
Restart=always

[Install]
WantedBy=multi-user.target
```

Then run `sudo systemctl enable --now docent`. Docent refuses visitors who come through any other address.

**4. Connect the tunnel.** In the Cloudflare dashboard, go to **Networking > Tunnels**, create a tunnel, and run the install command it shows on the Pi. Then add a published application with your address as the hostname and `http://127.0.0.1:8777` as the service URL. Point the tunnel only at Docent, never at Ollama's port 11434.

Good to know:

- Everyone you allow uses your Ollama and OpenRouter accounts, and there is no limit per person.
- Cloudflare's free plan stops uploads over 100 MB, and gives up on a reply that takes more than 125 seconds to start.
- Accounts and lessons are only in `data/`. Back that folder up.

## Start a lesson

![The home page: a greeting, a message box, and the six learning modes](docs/home.png)

1. Type what you want to learn. Use **+** to attach PDF, PowerPoint, Word, text or image files, or drop them on the page. Images and scanned PDFs need a model that can read images.
2. Pick a mode.
3. Press Enter. Docent designs the course, then starts by itself. Keep the tab open while it does.

| Mode | What happens |
| --- | --- |
| Lecture | Docent explains it in full at the board, one section at a time |
| Guided discovery | It asks the questions, and you reason your way to the answer |
| Problem coach | You work through a problem together, and you do the key steps |
| Practice test | Scored questions that adapt to what you miss |
| Flashcards | Quick recall. The cards you miss come back |
| Teach it back | You explain it, and Docent finds the gaps |

Lessons are saved as you go. The home page offers to carry on with your last unfinished course.

## During a lesson

![Whiteboard: a sketch of the lesson screen with five numbered parts](docs/tour.png)

1. **Title.** Opens the outline, where you can jump to any section.
2. **Transcript.** Click a line to go back to that spot. When Docent isn't teaching, it also says the line again.
3. **Message box.** Ask anything, even while Docent is talking. The buttons below it pause, skip ahead, quiz you or start the next section.
4. **Board.** Drag to move around it.
5. **Chat button.** Hides the transcript and gives the board the full width.

Questions pop up along the way, with an explanation after you answer.

![A popup question about a right triangle, answered correctly, with the explanation below](docs/quiz.png)

| Key | Action |
| --- | --- |
| Enter | Send |
| Shift+Enter | New line |
| Arrow keys, `+`, `-` | Move and zoom the board, once you have clicked it |
| Cmd or Ctrl + scroll, or pinch | Zoom |
| Esc | Close a question |

## Settings

- **Models:** the teacher, a separate model for drawings (a fast one shortens the wait), and thinking before answering.
- **Voice:** voice model, voice, speed and captions. If you have no voice model, choose "Your device's own voice".
- **Teaching:** your level, how detailed the explanations are, and instructions used in every lesson.
- **Appearance:** dark or light theme, whiteboard or blackboard, and handwriting size.

### OpenRouter (optional)

To use OpenRouter models as the teacher or the voice, create a key at [openrouter.ai/keys](https://openrouter.ai/keys) and paste it into **Settings > Models**. Only the admin can add or remove the key. Everyone the admin allows can use it, and all usage is billed to that OpenRouter account.

## How it works

```mermaid
flowchart LR
  browser <--> server.py
  server.py <-- teaches, speaks --> Ollama
  server.py <-. only if you connect it .-> OpenRouter
  server.py --> data/
```

| File | Purpose |
| --- | --- |
| `index.html` | The whole app: chat, whiteboard, voice and settings |
| `server.py` | Serves the page, handles accounts, reads uploads, saves lessons, and passes requests to Ollama and OpenRouter |
| `data/` | Accounts, each person's lessons, and the OpenRouter key if there is one. Docent creates it on first run and keeps it out of git |
| `test.py` | Checks. Run `python3 test.py` (needs Node.js) |

**Privacy.** The server only accepts connections from the computer it runs on, which includes a tunnel you set up there. Passwords are stored hashed. Lessons and the OpenRouter key are not encrypted, so anyone who can open the `data/` folder can read them. With local models, lessons and files stay on that computer. With a cloud or OpenRouter model, they are sent to that service. The page also loads its handwriting font and math display from the jsDelivr CDN, so it needs an internet connection.

## If something goes wrong

| Problem | Fix |
| --- | --- |
| "Docent could not reach Ollama" | Open the Ollama app, or run `ollama serve`. In Docker, check that port 11434 is published |
| "Forbidden" through a tunnel | Start Docent with the exact address people use: `python3 server.py docent.example.com` |
| "pdftotext is missing" | Run `brew install poppler`, or `sudo apt install poppler-utils` on Linux |
| No sound | Check **Settings > Voice** and press **Play sample** |
| Forgotten password | Run `python3 server.py password NAME` |
| Drawings take too long | Choose a faster model under **Settings > Models > Drawings** |
| A drawing or a fact looks wrong | Models make mistakes. Ask Docent to check it, or try a stronger model |

## License

[MIT](LICENSE)
