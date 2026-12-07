"""Run each regression in its own process so a blocked modal cannot mask other checks."""
import ast
import pathlib
import subprocess
import sys
import time

root = pathlib.Path(__file__).resolve().parents[2]
selected = set(sys.argv[1:])
out = root / "build/individual"
out.mkdir(parents=True, exist_ok=True)
failures = []
for source in sorted((root / "tests").glob("test_*.py")):
    for cls in ast.parse(source.read_text(encoding="utf8")).body:
        if not isinstance(cls, ast.ClassDef):
            continue
        for method in cls.body:
            if not isinstance(method, ast.FunctionDef) or not method.name.startswith("test_"):
                continue
            name = ".".join((source.stem, cls.name, method.name))
            if selected and method.name not in selected and name not in selected:
                continue
            start = time.monotonic()
            with (out / (method.name+".log")).open("w", encoding="utf8") as log:
                proc = subprocess.Popen([sys.executable, "-X", "faulthandler", "-u", str(root / "scripts/qa/qa_left_suite.py"), name], cwd=root, stdout=log, stderr=subprocess.STDOUT)
                try:
                    code = proc.wait(timeout=22)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    code = "TIMEOUT"
            print(code, f"{time.monotonic()-start:.1f}s", name, flush=True)
            if code == 23:
                sys.exit("Screen boundary guard stopped the checks")
            if code != 0:
                failures.append(name)
print("Failed:", failures, flush=True)
sys.exit(bool(failures))
