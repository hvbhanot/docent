"""python3 test.py - checks uploads, accounts, the lesson store, and the board parsers (needs node)."""
import io, json, re, subprocess, sys, tempfile, threading, urllib.error, urllib.request, zipfile
from pathlib import Path
sys.dont_write_bytecode = True  # leaves no __pycache__ behind
import server

b = io.BytesIO()
with zipfile.ZipFile(b, "w") as z:
    for n, t in ((10, "ten"), (2, "a &amp; b")):
        z.writestr(f"ppt/slides/slide{n}.xml", f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>")
assert server.extract("s.pptx", b.getvalue())["pages"] == ["a & b", "ten"]
b = io.BytesIO()
with zipfile.ZipFile(b, "w") as z:
    z.writestr("word/document.xml", '<w:p><w:r><w:t xml:space="preserve">a &amp; </w:t><w:tab/><w:t>b</w:t></w:r></w:p><w:p/><w:p><w:tbl/><w:t>c</w:t></w:p>')
assert server.extract("d.docx", b.getvalue())["pages"] == ["a &  b\nc"]
assert server.extract("n.txt", b"hello")["pages"] == ["hello"]
try: server.extract("x.exe", b""); assert False
except ValueError: pass

with tempfile.TemporaryDirectory() as d:
    server.DATA = Path(d); server.SECRET = Path(d) / "secret"
    s = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    def browser():  # each one keeps its own cookies
        web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())
        def call(method, path, body=None, **h):
            r = urllib.request.Request(f"http://127.0.0.1:{s.server_port}{path}", body, h, method=method)
            try:
                with web.open(r) as x: return x.status, x.read()
            except urllib.error.HTTPError as e: return e.code, e.read()
        return call
    call, sam, thief = browser(), browser(), browser()
    who = lambda name, password="correct horse": json.dumps({"name": name, "password": password}).encode()

    # Nothing works before signing in, and lessons from before accounts go to the admin
    (server.DATA / "old-lesson.json").write_text('{"id": "old-lesson", "title": "Old"}')
    for method, path in (("GET", "/api/lessons"), ("GET", "/api/lessons/old-lesson"), ("PUT", "/api/lessons/old-lesson"), ("GET", "/api/people"),
                         ("GET", "/api/openrouter"), ("POST", "/api/openrouter/chat"), ("GET", "/api/ollama/api/tags"), ("POST", "/api/ollama/api/chat"), ("POST", "/api/extract?name=a.txt")):
        assert call(method, path, b"{}" if method != "GET" else None)[0] == 401, path
    assert call("PUT", "/api/lessons/old-lesson", b"x" * 3_000_000)[0] == 401 and call("POST", "/api/session", b"x" * 5000)[0] == 413
    assert call("GET", "/")[0] == 200 and json.loads(call("GET", "/api/session")[1]) == {"name": None, "admin": False}
    server.db("INSERT INTO users(name, hash, allowed) VALUES (?, ?, 1)", "Ada", server.hashed("correct horse"))  # server.py asks for this in the terminal
    assert call("POST", "/api/session", who("Ada"), Origin="https://evil.example")[0] == 403
    assert call("POST", "/api/session", who("Ada"))[0] == 200
    assert json.loads(call("GET", "/api/session")[1]) == {"name": "Ada", "admin": True}
    assert json.loads(call("GET", "/api/lessons")[1])[0]["title"] == "Old" and call("DELETE", "/api/lessons/old-lesson")[0] == 200

    # Everyone else waits for the admin
    assert sam("POST", "/api/account", who("Sam", "short"))[0] == 400 and sam("POST", "/api/account", who("../x"))[0] == 400
    assert sam("POST", "/api/account", who("Sam")) == (202, b'{"waiting": true}') and sam("POST", "/api/account", who("sam"))[0] == 409
    assert sam("POST", "/api/session", who("Sam"))[0] == 403 and sam("GET", "/api/lessons")[0] == 401
    assert json.loads(call("GET", "/api/people")[1]) == [{"id": 2, "name": "Sam", "allowed": None}]
    assert call("PUT", "/api/people/2", b'{"allowed": true}')[0] == 200 and sam("POST", "/api/session", who("sam"))[0] == 200
    assert thief("POST", "/api/session", who("Sam", "wrong horse"))[0] == 401 and thief("POST", "/api/session", who("Nobody"))[0] == 401
    assert thief("GET", "/api/lessons", Cookie="docent=made-up")[0] == 401
    for method, path in (("GET", "/api/people"), ("PUT", "/api/people/2"), ("DELETE", "/api/people/2"), ("PUT", "/api/openrouter"), ("DELETE", "/api/openrouter")):
        assert sam(method, path, b"{}" if method == "PUT" else None)[0] == 403, path
    assert call("PUT", "/api/people/1", b'{"allowed": false}')[0] == 404  # the admin cannot be locked out

    # Lessons are private to each person, and blocking works at once
    S = json.dumps({"id": "sams-1234", "title": "S"}).encode()
    assert sam("PUT", "/api/lessons/sams-1234", S)[0] == 200 and call("GET", "/api/lessons/sams-1234")[0] == 404
    assert json.loads(call("GET", "/api/lessons")[1]) == [] and call("DELETE", "/api/people/2")[0] == 409
    assert call("PUT", "/api/people/2", b'{"allowed": false}')[0] == 200 and sam("GET", "/api/lessons")[0] == 401
    assert sam("POST", "/api/session", who("Sam"))[0] == 403 and server.folder(2).exists()
    assert call("DELETE", "/api/people/2")[0] == 200 and not server.folder(2).exists()
    server.WAITING = 0
    assert sam("POST", "/api/account", who("Max"))[0] == 429
    server.WAITING = 50
    raw = (server.DATA / "accounts.db").read_bytes()
    assert b"correct horse" not in raw
    assert call("DELETE", "/api/session")[0] == 200 and call("GET", "/api/lessons")[0] == 401
    assert call("POST", "/api/session", who("ada"))[0] == 200

    # Guessing locks the name for a while, but not whoever is signed in already
    server.TRIES = 2
    assert [thief("POST", "/api/session", who("Ada", p))[0] for p in ("wrong 111", "wrong 222", "correct horse")] == [401, 401, 429]
    assert call("GET", "/api/lessons")[0] == 200
    server.LOCKED = 0
    assert thief("POST", "/api/session", who("Ada"))[0] == 200 and server.WRONG == {}

    # A tunnel's hostname works only when it is the one given at the start, and its cookies need HTTPS
    T = {"Host": "docent.example.com", "Origin": "https://docent.example.com"}
    assert call("GET", "/api/session", **T)[0] == 403
    server.PUBLIC = "docent.example.com"
    r = urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{s.server_port}/api/session", who("Ada"), T))
    assert r.headers["Set-Cookie"].endswith("; HttpOnly; SameSite=Strict; Secure") and r.headers["X-Frame-Options"] == "DENY"
    assert call("GET", "/api/session", Host="docent.example.com", Origin="https://evil.example")[0] == 403

    L = json.dumps({"id": "abcd-1234", "title": "T"}).encode()
    assert call("PUT", "/api/lessons/abcd-1234", L)[0] == 200
    assert json.loads(call("GET", "/api/lessons")[1])[0]["title"] == "T"
    assert call("PUT", "/api/lessons/other-1234", L)[0] == 400
    assert call("GET", "/api/lessons/..%2Fserver")[0] == 404
    assert call("GET", "/api/lessons", Origin="https://evil.example")[0] == 403
    assert call("GET", "/api/lessons", Host="evil.example")[0] == 403
    assert call("DELETE", "/api/lessons/abcd-1234")[0] == 200
    assert json.loads(call("GET", "/api/lessons")[1]) == []

    # OpenRouter, against a stand-in
    class Fake(server.BaseHTTPRequestHandler):
        def do_GET(self): self.reply(200 if self.headers["Authorization"] == "Bearer good-key-1" else 401, b'{"error":{"message":"no"}}')
        def do_POST(self):
            sent = self.rfile.read(int(self.headers["Content-Length"]))
            if b"no model" in sent: return self.reply(404, b'{"error":"model not found"}')
            if b"broke" in sent: return self.reply(402, b'{"error":{"message":"Insufficient credits"}}')
            self.reply(200, f"{self.path}|{self.headers['Authorization']}|".encode() + sent)
        def reply(self, code, body): self.send_response(code); self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass
    fake = server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    server.OPENROUTER = f"http://127.0.0.1:{fake.server_port}"
    O = "/api/openrouter"
    assert call("POST", O + "/chat", b"{}")[0] == 401
    assert call("PUT", O, b'{"key":"bad-key-123"}')[0] == 401 and not (server.DATA / "openrouter.key").exists()
    assert call("PUT", O, b'{"key":"good-key-1"}')[0] == 200
    f = server.DATA / "openrouter.key"; locked, secret = f.read_text(), server.SECRET.read_bytes()
    assert f.stat().st_mode & 0o777 == server.SECRET.stat().st_mode & 0o777 == 0o600
    assert b"good-key-1" not in f.read_bytes() + server.base64.b64decode(locked[3:]) and server.saved_key() == "good-key-1"
    server.save_key("good-key-1"); assert f.read_text() != locked and server.saved_key() == "good-key-1"  # never the same twice
    for i in (5, 30, len(locked) - 6):  # nonce, signature, ciphertext: any change is noticed
        f.write_text(locked[:i] + ("A" if locked[i] != "A" else "B") + locked[i + 1:]); assert server.saved_key() is None, i
    f.write_text(locked); server.SECRET.write_bytes(b"x" * 32)  # data/ copied to another computer
    assert call("GET", O) == (200, b'{"connected": false}') and call("POST", O + "/chat", b"hi")[0] == 401
    server.SECRET.unlink(); assert server.saved_key() is None and not server.SECRET.exists()
    server.SECRET.write_bytes(secret); f.write_text("good-key-1\n"); assert server.saved_key() == "good-key-1"  # saved by an older version
    server.encrypt_old_key(); assert f.read_text().startswith("v1:") and f.stat().st_mode & 0o777 == 0o600 and server.saved_key() == "good-key-1"
    assert not (server.DATA / "openrouter.new").exists()
    assert call("GET", O) == (200, b'{"connected": true}')
    assert call("POST", O + "/chat", b"hi") == (200, b"/chat/completions|Bearer good-key-1|hi")
    assert call("POST", O + "/speech", b"hi")[1].startswith(b"/audio/speech|")
    kim = browser(); kim("POST", "/api/account", who("Kim")); call("PUT", "/api/people/3", b'{"allowed": true}'); kim("POST", "/api/session", who("Kim"))
    assert kim("POST", O + "/chat", b"hi")[1] == b"/chat/completions|Bearer good-key-1|hi"  # shared, but only the admin changes it
    assert kim("DELETE", O)[0] == 403 and (server.DATA / "openrouter.key").exists()
    assert call("POST", O + "/chat", b"broke") == (402, b'{"error": "Insufficient credits"}')
    assert call("POST", O + "/key", b"")[0] == 404
    assert call("GET", O, Origin="https://evil.example")[0] == 403
    assert call("DELETE", O)[0] == 200 and call("GET", O) == (200, b'{"connected": false}')

    # Ollama, against the same stand-in: only what the page needs gets through
    server.OLLAMA = server.OPENROUTER
    assert call("POST", "/api/ollama/api/chat", b"hi") == (200, b"/api/chat|None|hi")
    assert call("POST", "/api/ollama/api/chat", b"no model") == (404, b'{"error": "model not found"}')
    for method, path in (("DELETE", "/api/delete"), ("POST", "/api/pull"), ("POST", "/api/create"), ("GET", "/api/chat"), ("POST", "/api/../api/delete")):
        assert call(method, "/api/ollama" + path, b"{}" if method == "POST" else None)[0] == 404, path
    fake.shutdown(); fake.server_close()
    assert call("GET", "/api/ollama/api/tags")[0] == 502
    s.shutdown()

js = re.search(r"/\* -+ parsing -+ \*/(.*?)/\* -+ rendering", (server.ROOT / "index.html").read_text(), re.S)[1]
js += r"""
const A = require('assert'), at = (s, x) => compile(s)(x);
A.equal(at('-x^2', 3), -9); A.equal(at('2x(x+1)', 2), 12); A.equal(at('2^3^2', 0), 512); A.equal(at('y = 6/2*3', 0), 9);
A.ok(Math.abs(at('2 sin(pi/2) + e^0', 0) - 3) < 1e-9);
A.throws(() => compile('alert(1)')); A.throws(() => compile('constructor(x)')); A.throws(() => compile('x +'));
const src = '@title Hi\n@math \\frac{1}{2}\n@say half wr';
A.deepEqual(parse(src, false).map(b => b.type), ['title', 'math']);
A.equal(parse(src, true)[1].body, '\\frac{1}{2}'); A.equal(parse('plain', true)[0].type, 'text');
const q = parseQuiz('What is 2+2?\nA) 3\n*B) 4\n? Count.');
A.equal(fixTex('\\\\frac{1}{2} \\\\, \\mu'), '\\frac{1}{2} \\, \\mu'); A.equal(fixTex('\\begin{aligned}a\\\\b\\end{aligned}'), '\\begin{aligned}a\\\\b\\end{aligned}');
A.deepEqual(parsePlan('1. Limits: why they matter\n- **Rates** - change\nReview'), [{ name: 'Limits', about: 'why they matter' }, { name: 'Rates', about: 'change' }, { name: 'Review', about: '' }]);
A.equal(lastSvg('<svg a><g/></svg> hmm, better: <svg b><path/></svg> done'), '<svg b><path/></svg>'); A.equal(lastSvg('no drawing'), null); A.equal(lastSvg('<svg cut off'), null);
A.deepEqual(['a bell curve', 'the graph of f', 'a curved arrow and a wavy line'].map(isGraph), [true, true, false]);
A.deepEqual(['a block on a ramp', 'a ray at 30° to the wall', 'a house with five devices'].map(needsAngles), [true, true, false]);
A.deepEqual(parseCard('F?\n---\nB'), { front: 'F?', back: 'B' }); A.equal(parseCard('no back'), null);
A.deepEqual([q.answer, q.options, q.why], [1, ['3', '4'], 'Count.']); A.equal(parseQuiz('Q\nA) 1\nB) 2'), null);
"""
subprocess.run(["node", "-e", js], check=True)
print("ok")
