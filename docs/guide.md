# Using Docent

[Back to the README](../README.md)

## Start a lesson

![The home page: a greeting, a message box, and the six learning modes](home.png)

1. Type what you want to learn. Use **+** to attach PDF, PowerPoint, Word, text or image files, or drop them on the page. Images and scanned PDFs need a model that can read images.
2. Pick one of the [six modes](../README.md#docent).
3. Press Enter. Docent designs the course, then starts by itself. Keep the tab open while it does.

Lessons are saved as you go. The home page offers to carry on with your last unfinished course.

## During a lesson

![Whiteboard: a sketch of the lesson screen with five numbered parts](tour.png)

1. **Title.** Opens the outline, where you can jump to any section.
2. **Transcript.** Click a line to go back to that spot. When Docent isn't teaching, it also says the line again.
3. **Message box.** Ask anything, even while Docent is talking. The buttons below it pause, skip ahead, quiz you or start the next section.
4. **Board.** Drag to move around it.
5. **Chat button.** Hides the transcript and gives the board the full width.

Questions pop up along the way, with an explanation after you answer.

![A popup question about a right triangle, answered correctly, with the explanation below](quiz.png)

| Key | Action |
| --- | --- |
| Enter | Send |
| Shift+Enter | New line |
| Arrow keys, `+`, `-` | Move and zoom the board, once you have clicked it |
| Cmd or Ctrl + scroll, or pinch | Zoom |
| Esc | Close a question |

### Save a lesson as a video

Press the record button at the top right, then allow the browser to share this tab. Press it again to stop, and the MP4 lands in your downloads. To get the whole lesson, press it on the home page before you start. Leaving the lesson also stops and saves the video.

Recording needs a computer and a browser that can write MP4, such as current Chrome or Edge. The button is hidden when the browser cannot do it. "Your device's own voice" cannot be recorded, so choose another voice first.

## Settings

- **Models:** the teacher, a separate model for drawings (a fast one shortens the wait), and thinking before answering.
- **Voice:** voice model, voice, speed and captions. If you have no voice model, choose "Your device's own voice".
- **Teaching:** your level, how detailed the explanations are, and instructions used in every lesson.
- **Appearance:** dark or light theme, whiteboard or blackboard, and handwriting size.

### OpenRouter (optional)

To use OpenRouter models as the teacher or the voice, create a key at [openrouter.ai/keys](https://openrouter.ai/keys) and paste it into **Settings > Models**. Only the admin can add or remove the key. Everyone the admin allows can use it, and all usage is billed to that OpenRouter account.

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
| `data/` | Accounts, each person's lessons, and the OpenRouter key, encrypted, if there is one. Docent creates it on first run and keeps it out of git |
| `test.py` | Checks. Run `python3 test.py` (needs Node.js) |
