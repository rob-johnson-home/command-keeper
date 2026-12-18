"""End-to-end PTY test: drive interactive bash through the Ctrl+S save
widget and the Ctrl+R search/insert picker.

Run: python3 -m unittest tests.test_pty_widgets -v
Skipped automatically where a POSIX pty/bash is unavailable.
"""

import os
import pty
import select
import shutil
import signal
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "command-keeper"


@unittest.skipUnless(os.name == "posix" and shutil.which("bash"),
                     "needs POSIX pty and bash")
@unittest.skipUnless(os.access(SCRIPT, os.X_OK), "command-keeper not executable")
class BashWidgetPtyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.bin_dir = base / "bin"
        self.bin_dir.mkdir()
        os.symlink(SCRIPT, self.bin_dir / "command-keeper")
        self.rcfile = base / "bashrc"
        self.rcfile.write_text(
            "PS1='CKPROMPT$ '\n"
            f"export PATH=\"{self.bin_dir}:$PATH\"\n"
            f"export XDG_DATA_HOME=\"{base}/data\"\n"
            f"source \"{ROOT}/shell/command-keeper.bash\"\n",
            encoding="utf-8")
        self.env = dict(os.environ)
        self.env.update({
            "HOME": str(base),
            "TERM": "xterm-256color",
            "XDG_DATA_HOME": str(base / "data"),
            "PATH": f"{self.bin_dir}:{os.environ.get('PATH', '')}",
        })
        self.buf = bytearray()
        self.pid = None
        self.fd = None
        self._spawn()

    def tearDown(self):
        if self.pid:
            try:
                # Interactive bash ignores SIGTERM; SIGKILL always works.
                os.kill(self.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                os.waitpid(self.pid, 0)
            except ChildProcessError:
                pass

    # -- pty plumbing ---------------------------------------------------------
    def _spawn(self):
        pid, fd = pty.fork()
        if pid == 0:  # child: controlling terminal is the pty slave
            try:
                os.execvpe("bash", ["bash", "--rcfile", str(self.rcfile), "-i"],
                           self.env)
            except Exception:
                os._exit(127)
        self.pid = pid
        self.fd = fd

    def _send(self, data: bytes):
        os.write(self.fd, data)
        time.sleep(0.05)

    def wait_for(self, needle: bytes, start: int = 0, timeout=10.0) -> int:
        """Wait until needle appears at/after byte offset start in the output.

        Returns the offset just past the matched needle.
        """
        deadline = time.time() + timeout
        while True:
            idx = bytes(self.buf).find(needle, start)
            if idx != -1:
                return idx + len(needle)
            if time.time() > deadline:
                tail = bytes(self.buf[start:][-3000:]).decode("utf-8", "replace")
                self.fail(f"timed out waiting for {needle!r}; output since "
                          f"offset {start}:\n{tail!r}")
            ready, _, _ = select.select([self.fd], [], [], 0.1)
            if ready:
                try:
                    chunk = os.read(self.fd, 65536)
                except OSError:
                    chunk = b""
                if chunk:
                    self.buf.extend(chunk)

    # -- the actual flow --------------------------------------------------------
    def test_ctrl_s_saves_and_ctrl_r_recalls_into_line(self):
        pos = self.wait_for(b"CKPROMPT$")
        self.assertGreater(pos, 0)

        # 1. Type a command, press Ctrl+S, answer the keyword prompt.
        #    The typed line must survive (ready to run).
        self._send(b"echo hello-from-buffer")
        start = len(self.buf)
        self._send(b"\x13")  # Ctrl+S
        pos = self.wait_for(b"Keywords", start)
        kw_start = pos
        self._send(b"greeting,test\r")
        pos = self.wait_for(b"Saved #1", kw_start)
        # Bash redraws the prompt with the original line still on it.
        pos = self.wait_for(b"CKPROMPT$", pos)
        seg_start = bytes(self.buf).rfind(b"CKPROMPT$", 0, pos)
        seg = bytes(self.buf)[seg_start:pos + 200]
        self.assertIn(b"echo hello-from-buffer", seg,
                      "saved line should still be on the command line")
        # And it runs normally when Enter is pressed.
        run_start = len(self.buf)
        self._send(b"\r")
        pos = self.wait_for(b"hello-from-buffer", run_start)
        self.wait_for(b"CKPROMPT$", pos)

        # 2. Save a second, uniquely-keyworded command.
        self._send(b"printf second-command")
        start = len(self.buf)
        self._send(b"\x13")
        self.wait_for(b"Keywords", start)
        self._send(b"special\r")
        self.wait_for(b"Saved #2", start)
        self._send(b"\x15")  # Ctrl+U: discard the line

        # 3. New line: type a prefix, Ctrl+R, filter by keyword, Enter.
        #    The selection must be APPENDED to the prefix on the same line.
        self._send(b"echo START:")
        start = len(self.buf)
        self._send(b"\x12")  # Ctrl+R
        self.wait_for(b"command-keeper", start)
        self._send(b"special")
        pos = self.wait_for(b"printf second-command", start)
        self._send(b"\r")  # Enter in picker = append
        self.wait_for(b"echo START: printf second-command", start)
        # Prompt precedes the redrawn line text, so search from `start`.
        self.wait_for(b"CKPROMPT$", start)

        # 4. Pressing Enter runs the combined line. (printf is an argument
        #    to echo here, so the output is the words separated by spaces.)
        run_start = len(self.buf)
        self._send(b"\r")
        self.wait_for(b"START: printf second-command", run_start)
        self.wait_for(b"CKPROMPT$", run_start)

        # 5. Ctrl+T inside the picker replaces the line instead of appending.
        self._send(b"total garbage")
        start = len(self.buf)
        self._send(b"\x12")
        self.wait_for(b"command-keeper", start)
        self._send(b"special")
        self.wait_for(b"printf second-command", start)
        self._send(b"\x14")  # Ctrl+T = replace
        # The redrawn line must be exactly the recalled command after the
        # prompt — the garbage prefix must be gone, not appended to.
        self.wait_for(b"CKPROMPT$ printf second-command", start)
        self.assertNotIn(b"total garbage printf", bytes(self.buf)[start:])

        # 6. Esc in the picker cancels and leaves the line alone.
        self._send(b"\x15")  # clear line
        self._send(b"keep me")
        start = len(self.buf)
        self._send(b"\x12")
        self.wait_for(b"command-keeper", start)
        self._send(b"\x1b")  # Esc
        pos = self.wait_for(b"CKPROMPT$", start)
        seg = bytes(self.buf)[bytes(self.buf).rfind(b"CKPROMPT$", start):]
        self.assertIn(b"keep me", seg)

        self._send(b"\x03")  # Ctrl+C: abandon line
        self._send(b"exit\r")

    def test_ctrl_s_on_empty_line_is_harmless(self):
        self.wait_for(b"CKPROMPT$")
        start = len(self.buf)
        self._send(b"\x13")  # Ctrl+S with nothing typed
        self.wait_for(b"nothing to save", start)


if __name__ == "__main__":
    unittest.main()
