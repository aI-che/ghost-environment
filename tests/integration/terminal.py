"""Only approve the synthetic local fixture in a private pseudo-terminal."""
import os
from pathlib import Path
import pty
import select
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"src"), str(ROOT/"tests"), str(ROOT/"tests/integration/npm")]
from test_beta import Beta


def check(answers, expected):
    case = Beta()
    master, slave = pty.openpty()
    try:
        case.setUp()
        proc = subprocess.Popen([ROOT/"dist/0.5.0-beta.4/ghost-env", "setup", "--offline"],
                                cwd=case.root, stdin=slave, stdout=slave, stderr=slave)
        os.close(slave)
        try:
            output = b""
            prompts = 0
            while select.select([master], [], [], 15)[0]:
                try:
                    output += os.read(master, 65536)
                except OSError:
                    break
                if output.count(b"[y/N]") > prompts:
                    os.write(master, answers[prompts] + b"\n")
                    prompts += 1
            if proc.wait(timeout=3) != expected or prompts != len(answers):
                raise RuntimeError("unexpected approval sequence")
            if expected == 5 and ((case.root/".ghost").exists() or (case.root/".ghost-npm").exists()):
                raise RuntimeError("changes without authorization")
            print("CLI OK", prompts, "prompts, exit", expected)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    finally:
        case.doCleanups()
        os.close(master)


if __name__ == "__main__":
    check([b"n"], 5)
    check([b""], 5)
    check([b"y", b"Y", b"y"], 0)
