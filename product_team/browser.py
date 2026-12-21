"""Drives a real browser the way a person would: open a page, click, type, read, take a picture.

It starts the browser without a window and speaks its remote-control protocol over a
local connection. Standard library only. Only files of the project and pages served on
this machine can be opened, and the browser is told to resolve no other host.

One walk is one browser session: a list of steps, each answered with what happened.
"""
import base64
import json
import os
import pathlib
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request

BINARIES = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser",
            "C:/Program Files/Google/Chrome/Application/chrome.exe")
LOCAL = re.compile(r"^http://(localhost|127\.0\.0\.1)(:\d+)?(/|$)")

FIND = """(function(target, forTyping) {
  function visible(e) { var r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; }
  function label(e) { return (e.innerText || e.value || e.getAttribute('aria-label') || e.getAttribute('placeholder') ||
    e.getAttribute('name') || '').trim().toLowerCase(); }
  var el = null, want = target.trim().toLowerCase();
  try { el = document.querySelector(target); } catch (err) {}
  if (!el || !visible(el)) {
    var kinds = forTyping ? 'input, textarea, select, [contenteditable], label'
                          : 'button, a, input, select, textarea, label, summary, [role=button], [onclick]';
    var all = Array.prototype.filter.call(document.querySelectorAll(kinds), visible);
    el = all.find(function(e) { return label(e) === want; }) || all.find(function(e) { return label(e).indexOf(want) !== -1; }) || null;
    if (!el && !forTyping) {
      var leaves = Array.prototype.filter.call(document.querySelectorAll('body *'), function(e) {
        return visible(e) && e.children.length === 0 && (e.innerText || '').trim().toLowerCase() === want; });
      el = leaves[0] || null;
    }
  }
  if (el && el.tagName === 'LABEL' && el.control) { el = el.control; }
  if (!el) { return null; }
  el.scrollIntoView({block: 'center', inline: 'center'});
  if (forTyping) { el.focus(); if (el.select) { el.select(); } }
  var r = el.getBoundingClientRect();
  return {x: r.left + r.width / 2, y: r.top + r.height / 2, tag: el.tagName.toLowerCase(),
          text: (el.innerText || el.value || el.getAttribute('placeholder') || '').trim().slice(0, 80),
          width: Math.round(r.width), height: Math.round(r.height)};
})(%s, %s)"""


def find():
    """The browser on this machine, or an empty string."""
    return next((b for b in BINARIES if pathlib.Path(b).is_file()), "") or shutil.which("chromium") or shutil.which("google-chrome") or ""


class _Socket:
    """The few parts of the WebSocket protocol this needs."""

    def __init__(self, url):
        u = urllib.parse.urlparse(url)
        self.sock = socket.create_connection((u.hostname, u.port), timeout=60)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET {u.path} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        answer = b""
        while b"\r\n\r\n" not in answer:
            answer += self.sock.recv(1)
        if b" 101 " not in answer.split(b"\r\n")[0]:
            raise ConnectionError("The browser refused the connection.")

    def _read(self, n):
        data = b""
        while len(data) < n:
            chunk = self.sock.recv(n - len(data))
            if not chunk:
                raise ConnectionError("The browser closed the connection.")
            data += chunk
        return data

    def _frame(self, opcode, payload):
        head = bytearray([0x80 | opcode])
        n = len(payload)
        if n < 126:
            head.append(0x80 | n)
        elif n < 65536:
            head.append(0x80 | 126)
            head += struct.pack(">H", n)
        else:
            head.append(0x80 | 127)
            head += struct.pack(">Q", n)
        mask = os.urandom(4)
        self.sock.sendall(bytes(head) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def send(self, text):
        self._frame(0x1, text.encode())

    def receive(self):
        message = b""
        while True:
            first, second = self._read(2)
            opcode, n = first & 0x0F, second & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            payload = self._read(n)
            if opcode == 0x9:
                self._frame(0xA, payload)
                continue
            if opcode == 0x8:
                raise ConnectionError("The browser closed the connection.")
            message += payload
            if first & 0x80:
                return message.decode("utf-8", errors="replace")

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


class Page:
    """One browser tab without a window."""

    def __init__(self, binary, width=390, height=844, profile=None):
        self.keep = bool(profile)  # a profile that was handed in outlives this page
        self.profile = str(profile) if profile else tempfile.mkdtemp(prefix="team-browser-")
        pathlib.Path(self.profile).mkdir(parents=True, exist_ok=True)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.proc = subprocess.Popen(
            [binary, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", "--no-default-browser-check",
             f"--remote-debugging-port={port}", f"--user-data-dir={self.profile}",
             "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1",
             f"--window-size={width},{height}", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        target, deadline = None, time.time() + 20
        while time.time() < deadline and not target:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as r:
                    pages = [t for t in json.load(r) if t.get("type") == "page"]
                    target = pages[0]["webSocketDebuggerUrl"] if pages else None
            except OSError:
                time.sleep(0.2)
        if not target:
            self.close()
            raise ConnectionError("The browser did not start.")
        self.ws, self.n, self.dialogs, self.next_dialog = _Socket(target), 0, [], {"accept": True, "text": ""}
        for method, params in (("Page.enable", {}), ("Runtime.enable", {}),
                               ("Emulation.setDeviceMetricsOverride",
                                {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": width < 700})):
            self.command(method, params)

    def command(self, method, params=None):
        self.n += 1
        mine = self.n
        self.ws.send(json.dumps({"id": mine, "method": method, "params": params or {}}))
        while True:
            message = json.loads(self.ws.receive())
            if message.get("method") == "Page.javascriptDialogOpening":
                opened = message["params"]
                self.dialogs.append({"type": opened.get("type"), "message": opened.get("message"), **self.next_dialog})
                self.n += 1
                self.ws.send(json.dumps({"id": self.n, "method": "Page.handleJavaScriptDialog",
                                         "params": {"accept": self.next_dialog["accept"], "promptText": self.next_dialog["text"]}}))
                self.next_dialog = {"accept": True, "text": ""}
            if message.get("id") == mine:
                if "error" in message:
                    raise RuntimeError(message["error"].get("message", "The browser refused the command."))
                return message.get("result", {})

    def name(self):
        """Which browser this is, for the person reading the result: "Chrome 131"."""
        product = self.command("Browser.getVersion").get("product", "")
        kind, _, version = product.partition("/")
        return (kind.replace("Headless", "") or "A browser") + (" " + version.split(".")[0] if version else "")

    def js(self, expression):
        result = self.command("Runtime.evaluate", {"expression": expression, "returnByValue": True, "awaitPromise": True})
        return result.get("result", {}).get("value")

    def settle(self, seconds=0.4):
        deadline = time.time() + 15
        while time.time() < deadline and self.js("document.readyState") != "complete":
            time.sleep(0.1)
        time.sleep(seconds)

    def open(self, url):
        self.command("Page.navigate", {"url": url})
        self.settle()

    def _locate(self, target, typing):
        return self.js(FIND % (json.dumps(target), "true" if typing else "false"))

    def click(self, target):
        found = self._locate(target, False)
        if not found:
            return None
        for kind in ("mousePressed", "mouseReleased"):
            self.command("Input.dispatchMouseEvent", {"type": kind, "x": found["x"], "y": found["y"], "button": "left", "clickCount": 1})
        self.settle(0.3)
        return found

    def type(self, target, text):
        found = self._locate(target, True)
        if not found:
            return None
        self.command("Input.insertText", {"text": text})
        return found

    def press(self, key):
        codes = {"Enter": 13, "Tab": 9, "Escape": 27, "Backspace": 8}
        params = {"key": key, "code": key, "windowsVirtualKeyCode": codes.get(key, 0), "text": "\r" if key == "Enter" else ""}
        self.command("Input.dispatchKeyEvent", {"type": "keyDown", **params})
        self.command("Input.dispatchKeyEvent", {"type": "keyUp", **params})
        self.settle(0.3)

    def text(self):
        return (self.js("document.body ? document.body.innerText : ''") or "").strip()

    def picture(self, path):
        data = self.command("Page.captureScreenshot", {"format": "png"}).get("data", "")
        pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(path).write_bytes(base64.b64decode(data))

    def close(self):
        if getattr(self, "ws", None):
            try:  # ask the browser to quit, so that what the page saved reaches the disk
                self.n += 1
                self.ws.send(json.dumps({"id": self.n, "method": "Browser.close"}))
            except OSError:
                pass
        if getattr(self, "proc", None):
            try:
                self.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
        if getattr(self, "ws", None):
            self.ws.close()
        if not self.keep:
            shutil.rmtree(self.profile, ignore_errors=True)


def address(root, page):
    """The address to open for a project file or a page on this machine, or None if it is neither."""
    if LOCAL.match(page):
        return page
    root = pathlib.Path(root).resolve()
    target = (root / page).resolve()
    return target.as_uri() if root in target.parents and target.is_file() else None


def walk(binary, root, steps, pictures, width=390, height=844, profile=None):
    """Carry out the steps in one browser, then close it. Returns one line per step saying what happened.

    With a `profile` folder the browser keeps what pages saved there, so a second walk with the
    same folder shows what is still there after a real close.

    A step is {"do": ..., "target": ..., "text": ..., "name": ...}, where do is one of:
      open     target: a file of the project or an address on this machine
      click    target: the visible words of a button or link, or a selector
      type     target: the field's label, placeholder or selector; text: what to type
      press    target: Enter, Tab, Escape or Backspace
      dialog   how to answer the next question the page asks: text for a prompt; target "cancel" to refuse
      read     gives the words on the page
      picture  name: saves what the person sees
      wait     text: seconds
    """
    lines, page = [], None
    try:
        page = Page(binary, int(width), int(height), profile)
        lines.append(f"The browser is {page.name()}, the one installed on this machine, run without a window, "
                     f"at {int(width)} by {int(height)} points. What you see here counts as seen in that browser.")
        for i, step in enumerate(steps, 1):
            do, target, text = step.get("do", ""), str(step.get("target", "")), str(step.get("text", ""))
            before = len(page.dialogs)
            if do == "open":
                url = address(root, target)
                if not url:
                    lines.append(f"{i}. open: {target} is not a file of this project or an address on this machine.")
                    continue
                page.open(url)
                lines.append(f"{i}. opened {target}; the page title is \"{page.js('document.title')}\".")
            elif do == "click":
                found = page.click(target)
                lines.append(f"{i}. clicked the {found['tag']} \"{found['text']}\" ({found['width']} by {found['height']} points)."
                             if found else f"{i}. click: nothing on the page matches \"{target}\".")
            elif do == "type":
                found = page.type(target, text)
                lines.append(f"{i}. typed \"{text}\" into the {found['tag']} \"{found['text'] or target}\"."
                             if found else f"{i}. type: no field on the page matches \"{target}\".")
            elif do == "press":
                page.press(target or "Enter")
                lines.append(f"{i}. pressed {target or 'Enter'}.")
            elif do == "dialog":
                page.next_dialog = {"accept": target.lower() != "cancel", "text": text}
                lines.append(f"{i}. the next question from the page will be " + ("refused." if target.lower() == "cancel" else f"answered with \"{text}\"."))
            elif do == "read":
                lines.append(f"{i}. the page says:\n" + page.text()[:3000])
            elif do == "picture":
                name = re.sub(r"[^a-zA-Z0-9_-]", "-", step.get("name") or target or f"step-{i}")[:40]
                path = pathlib.Path(pictures) / f"{name}.png"
                page.picture(path)
                lines.append(f"{i}. saved what the person sees to {path.relative_to(pathlib.Path(root).resolve())}. Read that file to see it.")
            elif do == "wait":
                time.sleep(min(float(text or target or 1), 20))
                lines.append(f"{i}. waited.")
            else:
                lines.append(f"{i}. \"{do}\" is not a step. Use open, click, type, press, dialog, read, picture or wait.")
            for d in page.dialogs[before:]:
                lines.append(f"   the page showed a {d['type']} saying \"{d['message']}\"; it was "
                             + ("accepted" if d["accept"] else "refused") + (f" with \"{d['text']}\"." if d["text"] else "."))
    except (ConnectionError, RuntimeError, OSError) as e:
        lines.append(f"The browser stopped: {e}")
    finally:
        if page:
            page.close()
            lines.append("The browser was closed." + (" Its saved data is kept for the next walk of this session." if profile else ""))
    return lines
