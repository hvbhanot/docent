#!/usr/bin/env python3
"""Docent: serves index.html, stores lessons in data/, turns uploads into text.
The browser talks to Ollama directly. Run: python3 server.py [port]"""
import base64, html, json, os, re, subprocess, sys, tempfile, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
PORT = 8777
OPENROUTER = "https://openrouter.ai/api/v1"
MAX_BODY = 200 * 1024 * 1024
SCAN_PAGES = 12  # scanned PDFs: pages sent to a vision model as pictures
IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
TEXT = {".txt", ".md", ".csv", ".tex", ".py", ".json"}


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
        else:
            text = run("textutil", "-convert", "txt", "-stdout", str(f)).decode("utf-8", "replace")
            out["pages"] = [text[i:i + 4000] for i in range(0, len(text), 4000)]
    if not out["images"] and not any(p.strip() for p in out["pages"]):
        raise ValueError("No readable text found in that file.")
    return out


def openrouter(path, key, body=None):
    head = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    return urlopen(Request(OPENROUTER + path, body, head), timeout=300)


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body, ctype="application/json"):
        if ctype == "application/json":
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def trusted(self):
        """Block other websites (CSRF / DNS rebinding) from reaching the lesson store."""
        hosts = {f"{h}:{self.server.server_port}" for h in ("127.0.0.1", "localhost")}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (origin is None or urlparse(origin).netloc in hosts)

    def openrouter(self, path, body):
        """The key stays in data/openrouter.key: it is added here and never sent to the page."""
        f = DATA / "openrouter.key"
        if not path and self.command == "GET":
            return self.send(200, {"connected": f.exists()})
        if not path and self.command == "DELETE":
            f.unlink(missing_ok=True)
            return self.send(200, {})
        try:
            if not path and self.command == "PUT":
                key = str(json.loads(body)["key"]).strip()
                if not re.fullmatch(r"[\x21-\x7e]{8,300}", key):
                    raise ValueError("That does not look like an API key.")
                openrouter("/key", key).close()
                f.unlink(missing_ok=True)
                with os.fdopen(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
                    out.write(key)
                return self.send(200, {})
            upstream = {"/chat": "/chat/completions", "/speech": "/audio/speech"}.get(path)
            if not upstream or self.command != "POST":
                return self.send(404, {"error": "Not found"})
            if not f.exists():
                return self.send(401, {"error": "Add your OpenRouter key in Settings."})
            with openrouter(upstream, f.read_text(), body) as r:
                self.send_response(200)
                self.send_header("Content-Type", r.headers.get("Content-Type", "application/octet-stream"))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                try:
                    while chunk := r.read1(65536):
                        self.wfile.write(chunk)
                        self.wfile.flush()
                except OSError:
                    self.close_connection = True  # the page stopped listening, or the upstream broke off
        except HTTPError as e:
            try:
                err = json.loads(e.read())["error"]
                msg = str((err.get("metadata") or {}).get("raw") or err["message"])[:400]  # raw: the provider's own words
            except (ValueError, KeyError, TypeError, AttributeError):
                msg = f"error {e.code}"
            self.send(e.code, {"error": "OpenRouter did not accept that key." if e.code == 401 and not path else msg})
        except (URLError, TimeoutError):
            self.send(502, {"error": "OpenRouter could not be reached."})

    def handle_any(self):
        if not self.trusted():
            return self.send(403, {"error": "Forbidden"})
        url = urlparse(self.path)
        m = re.fullmatch(r"/api/lessons/([a-z0-9-]{8,40})", url.path)
        f = DATA / f"{m[1]}.json" if m else None
        try:
            body = b""
            if self.command in ("PUT", "POST"):
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_BODY:
                    self.close_connection = True
                    return self.send(413, {"error": "File is larger than 200 MB."})
                body = self.rfile.read(n)
            if url.path.startswith("/api/openrouter"):
                return self.openrouter(url.path[len("/api/openrouter"):], body)
            if self.command == "GET" and url.path == "/":
                return self.send(200, (ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
            if self.command == "GET" and url.path == "/api/lessons":
                # ponytail: parses every lesson per listing, add an index file past a few hundred
                out = []
                for p in DATA.glob("*.json"):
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
            self.send(500, {"error": f"{e.filename} is missing. For PDFs run: brew install poppler"})
        except (subprocess.SubprocessError, zipfile.BadZipFile):
            self.send(400, {"error": "Could not read that file. It may be damaged or password protected."})
        except (ValueError, KeyError) as e:
            self.send(400, {"error": str(e)})

    do_GET = do_PUT = do_POST = do_DELETE = handle_any

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    DATA.mkdir(mode=0o700, exist_ok=True)
    (DATA / ".gitignore").write_text("*\n")  # git never uploads lessons or the key
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    print(f"Docent: http://127.0.0.1:{port}")
    try:
        ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
