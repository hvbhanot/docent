<p align="center"><img src="docs/logo.svg" width="96" alt="Docent logo: a person standing beside a curve, together forming a D"></p>
<h1 align="center">Docent</h1>
<p align="center">A tutor that talks, writes and draws on a whiteboard, running on your own Ollama models.</p>
<p align="center"><a href="#set-up">Set up</a> &nbsp;·&nbsp; <a href="docs/guide.md">Using Docent</a> &nbsp;·&nbsp; <a href="docs/sharing.md">Accounts and sharing</a></p>

https://github.com/user-attachments/assets/a4dfecb4-2bc0-47f4-b68d-16c6e3bebf82

Give Docent a topic, a problem or your notes. It plans a course, teaches it aloud one section at a time, and stops to check that you are following. You can interrupt with a question whenever you like.

| Mode | What happens |
| --- | --- |
| Lecture | Docent explains it in full at the board, one section at a time |
| Guided discovery | It asks the questions, and you reason your way to the answer |
| Problem coach | You work through a problem together, and you do the key steps |
| Practice test | Scored questions that adapt to what you miss |
| Flashcards | Quick recall. The cards you miss come back |
| Teach it back | You explain it, and Docent finds the gaps |

## Set up

https://github.com/user-attachments/assets/b50f6a98-e3be-4799-bbb4-866abee29dac

You need macOS or Linux with Python 3. There are no Python packages to install.

**1. Install [Ollama](https://ollama.com/download)** and open it. The voice needs version 0.40.9 or newer.

**2. Pull a teacher and a voice.**

```sh
ollama signin                               # only for cloud models
ollama pull deepseek-v4.1-flash:cloud       # the teacher
ollama pull phonon                          # the voice, 112 MB, runs on your Mac
```

**3. Download and start Docent.** The first time, it asks you to create the admin account.

```sh
git clone https://github.com/hvbhanot/docent.git
cd docent
python3 server.py
```

**4. Open <http://127.0.0.1:8777>** and sign in.

### Or use OpenRouter

Skip steps 1 and 2. Once you have signed in, paste a key from [openrouter.ai/keys](https://openrouter.ai/keys) into **Settings > Models**, then choose an OpenRouter teacher there and a voice under **Settings > Voice**. Usage is billed to your OpenRouter account.

<details>
<summary><b>PDFs, other models, ports and Linux</b></summary>

- **PDFs** need poppler: `brew install poppler`, or `sudo apt install poppler-utils` on Linux.
- **Other teachers:** any Ollama chat model works. Names ending in `cloud` run on Ollama's servers, and the rest run on your Mac. Small local models work, but they explain and draw less well.
- **Another port:** run `python3 server.py 9000`. Press Ctrl+C in the terminal to stop Docent.
- **Linux** works, but Docent is built and tested on macOS. On Linux it cannot read old `.doc` and `.rtf` files.
- **Updating from an older version:** your lessons move into the admin account.

</details>

Something not working? See [If something goes wrong](docs/guide.md#if-something-goes-wrong).

## Privacy

- With local models, your lessons and files stay on your computer. With a cloud or OpenRouter model, they are sent to that service.
- The server only accepts connections from the computer it runs on, which includes a tunnel you set up there.
- Passwords are stored hashed. Lessons are not encrypted, so anyone who can open the `data/` folder can read them.
- The OpenRouter key is encrypted. What unlocks it is in `~/.docent-secret`, outside `data/`, so a copy or backup of `data/` does not reveal the key. Someone who can use your account on that computer still could.
- The page loads its handwriting font and math display from the jsDelivr CDN, so it needs an internet connection.

## License

[MIT](LICENSE)

Music by Sascha Ende, shortened, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): [Happy Beats & Business Moves Vol. 12](https://ende.app/en/song/12881-happy-beats-business-moves-vol-12) in the first video, and [Vol. 9](https://ende.app/de/song/12874-happy-beats-business-moves-vol-9), slightly sped up, in the setup video.
