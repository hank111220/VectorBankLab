"""One-command local launch for non-engineer review."""

from pathlib import Path
from argparse import ArgumentParser
from webbrowser import open as open_browser

from vectorbanklab.experiment import benchmark
from vectorbanklab.report import generate
from vectorbanklab.web import make_server


ROOT = Path(__file__).resolve().parent
parser = ArgumentParser(description="Run and display the VectorBankLab demonstration")
parser.add_argument("--port", type=int, default=8765)
parser.add_argument("--no-browser", action="store_true")
args = parser.parse_args()
RUNS = ROOT / "runs"
RUNS.mkdir(exist_ok=True)
number = 1
while (RUNS / f"session-{number:03d}").exists():
    number += 1
out = RUNS / f"session-{number:03d}"
result = benchmark(out)
page = generate(out)
print(f"Verification: {result['verification']['status']}")
print(f"Saved report: {page}")
with make_server(out, args.port) as server:
    url = f"http://127.0.0.1:{server.server_port}/index.html"
    print(f"Local report: {url}")
    if not args.no_browser:
        open_browser(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Local report stopped.")
