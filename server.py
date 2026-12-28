#!/usr/bin/env python3
"""Docent: serves index.html, keeps accounts and lessons in data/, turns uploads into text,
and passes requests to Ollama and OpenRouter. Run: python3 server.py [port] [public hostname]
Forgotten password: python3 server.py password NAME"""
import base64, hashlib, hmac, html, json, os, re, secrets, shutil, sqlite3, subprocess, sys, tempfile, threading, time, zipfile
from contextlib import closing
from getpass import getpass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SECRET = Path.home() / ".docent-secret"  # unlocks data/openrouter.key. Kept out of data/, so a copy of that folder does not give the key away
PORT = 8777
PUBLIC = ""  # the hostname people use when a tunnel leads here, such as docent.example.com
OLLAMA = "http://127.0.0.1:11434"
OLLAMA_PATHS = {"/api/tags": "GET", "/api/show": "POST", "/api/chat": "POST", "/v1/audio/speech": "POST"}  # the others can delete models
OPENROUTER = "https://openrouter.ai/api/v1"
MAX_BODY = 200 * 1024 * 1024
SCAN_PAGES = 12  # scanned PDFs: pages sent to a vision model as pictures
IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
TEXT = {".txt", ".md", ".csv", ".tex", ".py", ".json"}
ADMIN = 1  # ponytail: the first account is the only admin, add a column if there should be more
SESSION = 30 * 86400  # seconds a sign-in lasts
HASHING = threading.Semaphore(2)  # password checks are slow on purpose: leave the other cores free
# ponytail: a stranger can keep a name locked by guessing at it. Limit by address at the tunnel if that happens
WRONG = {}  # user id -> (wrong passwords in a row, time of the last one)
TRIES, LOCKED = 10, 900  # after 10 wrong passwords, one try every 15 minutes
WAITING = 50  # requests for an account the admin has not answered


def db(sql, *args):
    """Runs one statement on data/accounts.db -> rows. users.allowed: NULL waiting, 1 allowed, 0 blocked."""
    with closing(sqlite3.connect(DATA / "accounts.db")) as con, con:
        con.execute("CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, "
                    "name TEXT NOT NULL UNIQUE COLLATE NOCASE, hash TEXT NOT NULL, allowed INTEGER)")
        con.execute("CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user INTEGER NOT NULL, expires REAL NOT NULL)")
        return con.execute(sql, args).fetchall()


def hashed(password, salt=None):
    """-> "salt:hash" in hex. PBKDF2, because the Python that comes with macOS has no scrypt."""
    salt = salt or secrets.token_hex(16)
    with HASHING:
        return salt + ":" + hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000).hex()


def named(name):
    if not re.fullmatch(r"\w[\w .'-]{0,39}", name):
        raise ValueError("Use up to 40 letters, numbers or spaces for the name.")
    return name


def strong(password):
    if len(password) < 8:
        raise ValueError("Use at least 8 characters for the password.")
    return password


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()  # a copy of the database cannot be used to sign in


def folder(uid):
    return DATA / f"user{uid}"


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, check=True, timeout=180).stdout


def extract(name, body):
    """-> {name, pages: [str], images: [base64], note}"""
    ext = Path(name).suffix.lower()
    out = {"name": name, "pages": [], "images": [], "note": ""}
    if ext in IMAGES:
        out["images"] = [base64.b64encode(body).decode()]
        return out
    if ext in TEXT:
        text = body.decode("utf-8", "replace")
        out["pages"] = [text[i:i + 4000] for i in range(0, len(text), 4000)]
        return out
    if ext not in {".pdf", ".pptx", ".docx", ".doc", ".rtf"}:
        raise ValueError(f"{ext or 'This file type'} is not supported. Use PDF, PPTX, DOCX, text or an image.")
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / ("upload" + ext)
        f.write_bytes(body)
        if ext == ".pdf":
            pages = run("pdftotext", "-layout", str(f), "-").decode("utf-8", "replace").split("\f")[:-1]
            out["pages"] = [re.sub(r" {3,}", "  ", p).strip() for p in pages]
            if sum(map(len, out["pages"])) < 50 * max(1, len(pages)):
                run("pdftoppm", "-r", "90", "-jpeg", "-l", str(SCAN_PAGES), str(f), d + "/pg")
                out["images"] = [base64.b64encode(p.read_bytes()).decode() for p in sorted(Path(d).glob("pg*.jpg"))]
                out["note"] = f"Scanned PDF: first {len(out['images'])} of {len(pages)} pages attached as pictures."
        elif ext == ".pptx":
            with zipfile.ZipFile(f) as z:
                slides = [n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
                for n in sorted(slides, key=lambda n: int(re.search(r"\d+", n)[0])):
                    xml = z.read(n).decode("utf-8", "replace")
                    paras = ("".join(re.findall(r"<a:t>([^<]*)</a:t>", p)) for p in xml.split("</a:p>"))
                    out["pages"].append(html.unescape("\n".join(p for p in paras if p.strip())))
        elif ext == ".docx":
            with zipfile.ZipFile(f) as z:
                xml = re.sub(r"<w:(tab|br)/>", "<w:t> </w:t>", z.read("word/document.xml").decode("utf-8", "replace"))
            paras = ("".join(re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>", p)) for p in xml.split("</w:p>"))
            text = html.unescape("\n".join(p for p in paras if p.strip()))
            out["pages"] = [text[i:i + 4000] for i in range(0, len(text), 4000)]
        elif not shutil.which("textutil"):
            raise ValueError("DOC and RTF files can only be read on macOS. Save it as DOCX or PDF first.")
        else:
            text = run("textutil", "-convert", "txt", "-stdout", str(f)).decode("utf-8", "replace")
            out["pages"] = [text[i:i + 4000] for i in range(0, len(text), 4000)]
    if not out["images"] and not any(p.strip() for p in out["pages"]):
        raise ValueError("No readable text found in that file.")
    return out


def fault(e):
    """-> the reason in an error reply from Ollama or OpenRouter"""
    try:
        err = json.loads(e.read())["error"]
        return (err if isinstance(err, str) else str((err.get("metadata") or {}).get("raw") or err["message"]))[:400]  # raw: the provider's own words
    except (ValueError, KeyError, TypeError, AttributeError):
        return f"error {e.code}"


def scrambled(data, secret, nonce):
    """Encrypts, and decrypts what it encrypted."""
    return bytes(a ^ b for a, b in zip(data, hashlib.shake_256(secret + b"encrypt" + nonce).digest(len(data))))


def signature(data, secret):
    return hmac.new(secret, b"sign" + data, "sha256").digest()


def save_key(key):
    """Encrypts the OpenRouter key into data/openrouter.key: "v1:" and base64 of nonce, signature, ciphertext."""
    # ponytail: Python has no AES built in, so this is SHAKE-256 as a stream cipher, then HMAC. Use Fernet if Docent ever takes packages
    try:
        with os.fdopen(os.open(SECRET, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            out.write(secrets.token_bytes(32))
    except FileExistsError:
        pass
    secret, nonce = SECRET.read_bytes(), secrets.token_bytes(16)
    if len(secret) != 32:
        raise ValueError(f"{SECRET} is damaged. Delete it, then add the OpenRouter key again.")
    code = scrambled(key.encode(), secret, nonce)
    new = DATA / "openrouter.new"
    new.unlink(missing_ok=True)
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        out.write("v1:" + base64.b64encode(nonce + signature(nonce + code, secret) + code).decode())
    new.replace(DATA / "openrouter.key")


def saved_key():
    """-> the OpenRouter key, or None if there is none or this computer cannot unlock it."""
    try:
        text = (DATA / "openrouter.key").read_text()
        if not text.startswith("v1:"):
            return text.strip()  # from an older version. encrypt_old_key() takes care of it
        raw, secret = base64.b64decode(text[3:]), SECRET.read_bytes()
        good = hmac.compare_digest(raw[16:48], signature(raw[:16] + raw[48:], secret))
        return scrambled(raw[48:], secret, raw[:16]).decode() if good else None
    except (OSError, ValueError):
        return None


def encrypt_old_key():
    f = DATA / "openrouter.key"
    if f.exists() and not f.read_text().startswith("v1:"):
        save_key(saved_key())
        print("The saved OpenRouter key is now encrypted.")


def openrouter(path, key, body=None):
    head = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    return urlopen(Request(OPENROUTER + path, body, head), timeout=300)


class Handler(BaseHTTPRequestHandler):
    timeout = 120  # seconds a silent connection is kept

    def send(self, code, body, ctype="application/json", cookie=None):
        if ctype == "application/json":
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if cookie:
            secure = "; Secure" if self.headers.get("Host") == PUBLIC else ""  # tunnels use HTTPS
            self.send_header("Set-Cookie", cookie + "; Path=/; HttpOnly; SameSite=Strict" + secure)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def trusted(self):
        """Block other websites (CSRF / DNS rebinding) from reaching the lesson store."""
        hosts = {f"{h}:{self.server.server_port}" for h in ("127.0.0.1", "localhost")} | ({PUBLIC} if PUBLIC else set())
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (origin is None or urlparse(origin).netloc in hosts)

    def token(self):
        m = re.search(r"(?:^|;\s*)docent=([\w-]+)", self.headers.get("Cookie") or "")
        return digest(m[1]) if m else ""

    def user(self):
        """-> (id, name) of whoever is signed in and still allowed, or None"""
        rows = db("SELECT users.id, name FROM sessions JOIN users ON users.id = user "
                  "WHERE token = ? AND expires > ? AND allowed = 1", self.token(), time.time())
        return rows[0] if rows else None

    def account(self, path, body):
        """/api/session signs in and out. /api/account asks for an account."""
        if path == "/api/session" and self.command == "GET":
            uid, name = self.user() or (None, None)
            return self.send(200, {"name": name, "admin": uid == ADMIN})
        if path == "/api/session" and self.command == "DELETE":
            db("DELETE FROM sessions WHERE token = ?", self.token())
            return self.send(200, {}, cookie="docent=; Max-Age=0")
        if self.command != "POST":
            return self.send(404, {"error": "Not found"})
        d = json.loads(body)
        name, password = str(d["name"]).strip(), str(d["password"])
        if path == "/api/account":
            named(name), strong(password)
            if db("SELECT COUNT(*) FROM users WHERE allowed IS NULL")[0][0] >= WAITING:
                return self.send(429, {"error": "Too many people are waiting for the admin already. Try again later."})
            try:
                db("INSERT INTO users(name, hash) VALUES (?, ?)", name, hashed(password))
            except sqlite3.IntegrityError:
                return self.send(409, {"error": "That name is taken."})
            return self.send(202, {"waiting": True})
        rows = db("SELECT id, name, hash, allowed FROM users WHERE name = ?", name)
        uid, name, stored, allowed = rows[0] if rows else (0, "", "00" * 16 + ":", 0)  # an unknown name takes as long
        tries, last = WRONG.get(uid, (0, 0))
        if tries >= TRIES and time.time() - last < LOCKED:
            return self.send(429, {"error": "Too many wrong passwords. Try again in 15 minutes."})
        if not hmac.compare_digest(hashed(password, stored[:32]), stored):
            if uid:
                WRONG[uid] = (WRONG.get(uid, (0, 0))[0] + 1, time.time())
            return self.send(401, {"error": "Wrong name or password."})
        WRONG.pop(uid, None)
        if allowed != 1:
            return self.send(403, {"error": "The admin has not allowed this account yet." if allowed is None else "The admin has blocked this account."})
        folder(uid).mkdir(mode=0o700, exist_ok=True)
        if uid == ADMIN:  # lessons from before there were accounts
            for f in DATA.glob("*.json"):
                f.replace(folder(uid) / f.name)
        token, now = secrets.token_urlsafe(32), time.time()
        db("DELETE FROM sessions WHERE expires < ?", now)
        db("INSERT INTO sessions VALUES (?, ?, ?)", digest(token), uid, now + SESSION)
        self.send(200, {"name": name}, cookie=f"docent={token}; Max-Age={SESSION}")

    def people(self, path, body):
        """Admin only: who has asked for an account, and who may use it"""
        if not path and self.command == "GET":
            rows = db("SELECT id, name, allowed FROM users WHERE id != ? ORDER BY allowed IS NOT NULL, name", ADMIN)
            return self.send(200, [{"id": i, "name": n, "allowed": a} for i, n, a in rows])
        m = re.fullmatch(r"/(\d{1,9})", path)
        rows = m and int(m[1]) != ADMIN and db("SELECT id, allowed FROM users WHERE id = ?", int(m[1]))
        if not rows or self.command not in ("PUT", "DELETE"):
            return self.send(404, {"error": "Not found"})
        uid, allowed = rows[0]
        if self.command == "PUT":
            db("UPDATE users SET allowed = ? WHERE id = ?", int(json.loads(body)["allowed"] is True), uid)
        elif allowed == 1:
            return self.send(409, {"error": "Block this person before deleting them."})
        else:
            if folder(uid).exists():
                shutil.rmtree(folder(uid))
            db("DELETE FROM sessions WHERE user = ?", uid)
            db("DELETE FROM users WHERE id = ?", uid)
        self.send(200, {})

    def relay(self, r):
        """Passes a reply on as it arrives. It has no Content-Length, which also tells cloudflared not to hold it back."""
        self.send_response(200)
        self.send_header("Content-Type", r.headers.get("Content-Type", "application/octet-stream"))
        self.send_header("Cache-Control", "no-store, no-transform")
        self.end_headers()
        try:
            while chunk := r.read1(65536):
                self.wfile.write(chunk)
                self.wfile.flush()
        except OSError:
            self.close_connection = True  # the page stopped listening, or the upstream broke off

    def ollama(self, path, body):
        if OLLAMA_PATHS.get(path) != self.command:
            return self.send(404, {"error": "Not found"})
        try:
            with urlopen(Request(OLLAMA + path, body or None, {"Content-Type": "application/json"}), timeout=600) as r:
                self.relay(r)
        except HTTPError as e:
            self.send(e.code, {"error": fault(e)})
        except (URLError, TimeoutError):
            self.send(502, {"error": "Docent could not reach Ollama. Is it running?"})

    def openrouter(self, path, body, admin):
        """The key stays in data/openrouter.key, encrypted: it is added here and never sent to the page.
        Everyone signed in shares it, and only the admin can change it."""
        f = DATA / "openrouter.key"
        if not path and self.command != "GET" and not admin:
            return self.send(403, {"error": "Only the admin can change the OpenRouter key."})
        if not path and self.command == "GET":
            return self.send(200, {"connected": bool(saved_key())})
        if not path and self.command == "DELETE":
            f.unlink(missing_ok=True)
            return self.send(200, {})
        try:
            if not path and self.command == "PUT":
                key = str(json.loads(body)["key"]).strip()
                if not re.fullmatch(r"[\x21-\x7e]{8,300}", key):
                    raise ValueError("That does not look like an API key.")
                openrouter("/key", key).close()
                save_key(key)
                return self.send(200, {})
            upstream = {"/chat": "/chat/completions", "/speech": "/audio/speech"}.get(path)
            if not upstream or self.command != "POST":
                return self.send(404, {"error": "Not found"})
            key = saved_key()
            if not key:
                return self.send(401, {"error": "There is no OpenRouter key. The admin can add one in Settings."})
            with openrouter(upstream, key, body) as r:
                self.relay(r)
        except HTTPError as e:
            self.send(e.code, {"error": "OpenRouter did not accept that key." if e.code == 401 and not path else fault(e)})
        except (URLError, TimeoutError):
            self.send(502, {"error": "OpenRouter could not be reached."})

    def handle_any(self):
        if not self.trusted():
            return self.send(403, {"error": "Forbidden"})
        url = urlparse(self.path)
        try:
            if self.command == "GET" and url.path == "/":
                return self.send(200, (ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
            door = url.path in ("/api/session", "/api/account")  # the only calls that work without signing in
            n = int(self.headers.get("Content-Length") or 0) if self.command in ("PUT", "POST") else 0
            if not 0 <= n <= (4096 if door else MAX_BODY):
                self.close_connection = True
                return self.send(413, {"error": "File is larger than 200 MB."})
            user = None if door else self.user()
            if not user and not door:
                while n > 0 and (got := len(self.rfile.read(min(n, 65536)))):  # hear it out, or the page misses the answer
                    n -= got
                return self.send(401, {"error": "Sign in to continue.", "login": True})
            body = self.rfile.read(n)
            if door:
                return self.account(url.path, body)
            admin, mine = user[0] == ADMIN, folder(user[0])
            if url.path.startswith("/api/people"):
                return self.people(url.path[len("/api/people"):], body) if admin else self.send(403, {"error": "Only the admin can do that."})
            if url.path.startswith("/api/ollama/"):
                return self.ollama(url.path[len("/api/ollama"):], body)
            if url.path.startswith("/api/openrouter"):
                return self.openrouter(url.path[len("/api/openrouter"):], body, admin)
            m = re.fullmatch(r"/api/lessons/([a-z0-9-]{8,40})", url.path)
            f = mine / f"{m[1]}.json" if m else None
            if self.command == "GET" and url.path == "/api/lessons":
                # ponytail: parses every lesson per listing, add an index file past a few hundred
                out = []
                for p in mine.glob("*.json"):
                    d = json.loads(p.read_bytes())
                    out.append({"id": d["id"], "title": d.get("title", ""), "updated": d.get("updated", 0), "mode": d.get("mode"),
                                "section": d.get("section") or 0, "sections": len(d.get("plan") or []),
                                "files": [x["name"] for x in d.get("materials", [])]})
                return self.send(200, sorted(out, key=lambda x: -x["updated"]))
            if f and self.command == "GET" and f.exists():
                return self.send(200, json.loads(f.read_bytes()))
            if f and self.command == "PUT":
                d = json.loads(body)
                if d.get("id") != m[1]:
                    raise ValueError("Lesson id mismatch")
                tmp = f.with_suffix(".tmp")
                tmp.write_bytes(body)
                tmp.replace(f)
                return self.send(200, {})
            if f and self.command == "DELETE":
                f.unlink(missing_ok=True)
                return self.send(200, {})
            if self.command == "POST" and url.path == "/api/extract":
                return self.send(200, extract(parse_qs(url.query).get("name", [""])[0], body))
            self.send(404, {"error": "Not found"})
        except FileNotFoundError as e:
            fix = "brew install poppler" if sys.platform == "darwin" else "sudo apt install poppler-utils"
            self.send(500, {"error": f"{e.filename} is missing. For PDFs run: {fix}"})
        except (subprocess.SubprocessError, zipfile.BadZipFile):
            self.send(400, {"error": "Could not read that file. It may be damaged or password protected."})
        except (ValueError, KeyError) as e:
            self.send(400, {"error": str(e)})

    do_GET = do_PUT = do_POST = do_DELETE = handle_any

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    DATA.mkdir(mode=0o700, exist_ok=True)
    (DATA / ".gitignore").write_text("*\n")  # git never uploads accounts, lessons or the key
    try:
        if not db("SELECT 1 FROM users"):  # made here and not on the page, so a stranger cannot claim it
            if not sys.stdin.isatty():
                sys.exit("Run python3 server.py in a terminal first, to create the admin account.")
            print("Welcome to Docent. Create the admin account, which decides who else can use it.")
            db("INSERT INTO users(name, hash, allowed) VALUES (?, ?, 1)", named(input("Name: ").strip()), hashed(strong(getpass("Password: "))))
        elif sys.argv[1:2] == ["password"]:
            name = " ".join(sys.argv[2:])
            if not db("SELECT 1 FROM users WHERE name = ?", name):
                sys.exit(f"There is no account called {name!r}.")
            db("UPDATE users SET hash = ? WHERE name = ?", hashed(strong(getpass("New password: "))), name)
            db("DELETE FROM sessions WHERE user = (SELECT id FROM users WHERE name = ?)", name)  # signs them out everywhere
            print("Password changed.")
            sys.exit()
    except ValueError as e:
        sys.exit(str(e))
    try:
        encrypt_old_key()
    except (OSError, ValueError) as e:
        print(f"The saved OpenRouter key could not be encrypted: {e}")
    port = next((int(a) for a in sys.argv[1:] if a.isdigit()), PORT)
    PUBLIC = next((re.sub(r"^https?://|/.*", "", a).lower() for a in sys.argv[1:] if not a.isdigit()), "")
    print(f"Docent: http://127.0.0.1:{port}" + (f" and https://{PUBLIC}" if PUBLIC else ""))
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
