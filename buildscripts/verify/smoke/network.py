"""Loopback HTTP/DASH fixtures. Host ffmpeg generates media only."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import ssl
import subprocess
import sys
import threading

probe = Path(sys.argv[1]).resolve()
video = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=480x270:rate=20",
         "-t", "10", "-c:v", "mpeg4", "-g", "20", "-q:v", "3", "-threads", "1"]
subprocess.run(video + ["-movflags", "+faststart", "media.mp4"], check=True)
subprocess.run(video + ["-f", "dash", "-seg_duration", "5", "parts.mpd"], check=True)
media = Path("media.mp4").read_bytes()
end = media.index(b"mdat") - 4
data = bytes(range(251)) * 4000
encoded = {name: subprocess.check_output([tool, "-c"], input=data)
           for name, tool in [("br", "brotli"), ("zstd", "zstd")]}
errors = []
requests = []


def mpd(path):
    if path == "/parts.mpd":
        return Path("parts.mpd").read_bytes()
    live = path == "/live.mpd"
    kind = "dynamic" if live else "static"
    reps = ""
    for i in range(1 if live or path == "/linear.mpd" else 2):
        url = root + ("/linear.mp4" if path == "/linear.mpd" else f"/v{i}.mp4")
        node = f"<BaseURL>{url}</BaseURL>"
        if path == "/split.mpd":
            node = (f'<SegmentList timescale="1" duration="10"><Initialization sourceURL="{url}" '
                    f'range="0-{end-1}"/><SegmentURL media="{url}" mediaRange="{end}-{len(media)-1}"/></SegmentList>')
        reps += (f'<Representation id="{i}" mimeType="video/mp4" bandwidth="{1000000+i}" '
                 f'codecs="mp4v.20.9">{node}</Representation>')
    return (f'<MPD xmlns="urn:mpeg:dash:schema:mpd:2011" profiles="urn:mpeg:dash:profile:isoff-on-demand:2011" '
            f'type="{kind}" mediaPresentationDuration="PT10S" minBufferTime="PT1S"><Period duration="PT10S">'
            f'<AdaptationSet contentType="video">{reps}</AdaptationSet></Period></MPD>').encode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.path
        coding = self.headers.get_all("Accept-Encoding")
        r = self.headers.get("Range")
        print(path, r, coding, flush=True)
        requests.append((path, r))
        if r and coding != ["identity"]:
            errors.append(path)
        if path == "/redirect":
            self.send_response(302)
            self.send_header("Location", root + "/range")
            self.end_headers()
            return
        body = data
        if path.endswith(".mp4"):
            body = media
        elif path.endswith(".mpd"):
            body = mpd(path)
        elif path.endswith(".m4s"):
            body = Path(Path(path).name).read_bytes()
        elif path in ("/index.m3u8", "/key.bin", "/clip.ts"):
            body = Path(path[1:]).read_bytes()
        if r and path != "/linear.mp4":
            a, b = r.split("=")[1].split("-")
            a, b = int(a), int(b or len(body)-1)
            if path == "/wrong":
                a += 1
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {a}-{b}/{len(body)}")
            body = body[a:b+1]
            if path == "/bad":
                self.send_header("Content-Encoding", "br")
        else:
            self.send_response(200)
            key = path.split("/")[-1]
            if key in encoded:
                self.send_header("Content-Encoding", key)
                body = encoded[key]
                if "trunc" in path:
                    body = body[:-3]
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass


srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
root = f"http://127.0.0.1:{srv.server_port}"
threading.Thread(target=srv.serve_forever, daemon=True).start()
subprocess.run([probe, "cancel", root + "/cancel"], check=True, timeout=5)
print("cancel exit 0")
for mode, path in [("mp4", "v0.mp4"), ("range", "redirect"), ("range", "explicit"), ("bad", "wrong"), ("bad", "bad"),
                   ("read", "br"), ("read", "zstd"), ("trunc", "trunc/br"), ("trunc", "trunc/zstd"),
                   ("dash", "vod.mpd"), ("dash", "split.mpd"), ("linear", "linear.mpd"),
                   ("multi", "parts.mpd"), ("live", "live.mpd")]:
    requests.clear()
    result = subprocess.run([probe, mode, root + "/" + path], timeout=15)
    print(path, "exit", result.returncode, flush=True)
    if result.returncode or not requests:
        errors.append(path)
    if mode in ("dash", "mp4") and not any(p == "/v0.mp4" and r and int(r[6:].split("-")[0]) > end
                                  for p, r in requests):
        errors.append("no D1 range seek")
    if path == "explicit" and requests != [("/explicit", "bytes=0-")]:
        errors.append("lost explicit Range")
    if mode == "multi" and len({p for p, r in requests if p.startswith("/chunk-")}) < 2:
        errors.append("missing segments")
# Use an ephemeral trust anchor and a second, unrelated one for the negative case.
for name in ("server", "other"):
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                    "-keyout", name + ".key", "-out", name + ".crt"], check=True, stderr=subprocess.DEVNULL)
Path("key.bin").write_bytes(bytes(range(16)))
Path("keyinfo").write_text("key.bin\nkey.bin\n")
subprocess.run(["ffmpeg", "-v", "error", "-i", "media.mp4", "-c", "copy", "-f", "hls",
                "-hls_key_info_file", "keyinfo", "-hls_time", "12", "-hls_segment_filename",
                "clip%d.ts", "index.m3u8"], check=True)
Path("clip0.ts").rename("clip.ts")
playlist = Path("index.m3u8")
playlist.write_text(playlist.read_text().replace("clip0.ts", "clip.ts"))
tls = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain("server.crt", "server.key")
tls.socket = context.wrap_socket(tls.socket, server_side=True)
threading.Thread(target=tls.serve_forever, daemon=True).start()
for mode in ("untrusted", "tls"):
    requests.clear()
    subprocess.run([probe, mode, f"https://localhost:{tls.server_port}/index.m3u8"], check=True, timeout=15)
    if mode == "tls" and not {"/index.m3u8", "/key.bin", "/clip.ts"} <= {p for p, r in requests}:
        errors.append("nested HLS")
    if mode == "untrusted" and requests:
        errors.append("untrusted server received HTTP")
    print(mode, "exit 0")
tls.shutdown()
srv.shutdown()
if errors:
    sys.exit(f"fixture failures: {errors}")
