# Accounts and sharing

[Back to the README](../README.md)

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

**2. Copy Docent to the Pi.** Run this on your Mac, in the `docent` folder, with your own user name and Pi address. To update the Pi later, run the second line again and restart Docent.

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
- Accounts and lessons are only in `data/`. Back that folder up. If you restore it on another computer, add the OpenRouter key again there.
