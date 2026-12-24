"""python3 test.py - checks uploads, the lesson store, and the board parsers (needs node)."""
import io, json, re, subprocess, sys, tempfile, threading, urllib.error, urllib.request, zipfile
from pathlib import Path
sys.dont_write_bytecode = True  # leaves no __pycache__ behind
import server

b = io.BytesIO()
with zipfile.ZipFile(b, "w") as z:
    for n, t in ((10, "ten"), (2, "a &amp; b")):
        z.writestr(f"ppt/slides/slide{n}.xml", f"<a:p><a:r><a:t>{t}</a:t></a:r></a:p>")
assert server.extract("s.pptx", b.getvalue())["pages"] == ["a & b", "ten"]
assert server.extract("n.txt", b"hello")["pages"] == ["hello"]
try: server.extract("x.exe", b""); assert False
except ValueError: pass

with tempfile.TemporaryDirectory() as d:
    server.DATA = Path(d)
    s = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    def call(method, path, body=None, **h):
        r = urllib.request.Request(f"http://127.0.0.1:{s.server_port}{path}", body, h, method=method)
        try:
            with urllib.request.urlopen(r) as x: return x.status, x.read()
        except urllib.error.HTTPError as e: return e.code, e.read()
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
            if b"broke" in sent: return self.reply(402, b'{"error":{"message":"Insufficient credits"}}')
            self.reply(200, (self.path + "|" + self.headers["Authorization"] + "|").encode() + sent)
        def reply(self, code, body): self.send_response(code); self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass
    fake = server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    server.OPENROUTER = f"http://127.0.0.1:{fake.server_port}"
    O = "/api/openrouter"
    assert call("POST", O + "/chat", b"{}")[0] == 401
    assert call("PUT", O, b'{"key":"bad-key-123"}')[0] == 401 and not (server.DATA / "openrouter.key").exists()
    assert call("PUT", O, b'{"key":"good-key-1"}')[0] == 200
    assert (server.DATA / "openrouter.key").stat().st_mode & 0o777 == 0o600
    assert call("GET", O) == (200, b'{"connected": true}')
    assert call("POST", O + "/chat", b"hi") == (200, b"/chat/completions|Bearer good-key-1|hi")
    assert call("POST", O + "/speech", b"hi")[1].startswith(b"/audio/speech|")
    assert call("POST", O + "/chat", b"broke") == (402, b'{"error": "Insufficient credits"}')
    assert call("POST", O + "/key", b"")[0] == 404
    assert call("GET", O, Origin="https://evil.example")[0] == 403
    assert call("DELETE", O)[0] == 200 and call("GET", O) == (200, b'{"connected": false}')
    fake.shutdown(); s.shutdown()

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
A.deepEqual(parseCard('F?\n---\nB'), { front: 'F?', back: 'B' }); A.equal(parseCard('no back'), null);
A.deepEqual([q.answer, q.options, q.why], [1, ['3', '4'], 'Count.']); A.equal(parseQuiz('Q\nA) 1\nB) 2'), null);
"""
subprocess.run(["node", "-e", js], check=True)
print("ok")
