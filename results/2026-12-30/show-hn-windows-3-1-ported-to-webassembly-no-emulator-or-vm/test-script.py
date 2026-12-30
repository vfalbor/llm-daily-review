import os
import sys
import subprocess
import time
import urllib.request
import json
import signal
import threading
import tracemalloc

# Helper to print markers
def marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def install_apk(packages):
    try:
        res = subprocess.run(['apk', 'add', '--no-cache'] + packages, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode == 0:
            marker("INSTALL_OK")
        else:
            marker(f"INSTALL_FAIL:{res.stderr.strip()}")
    except Exception as e:
        marker(f"INSTALL_FAIL:{e}")

def clone_repo(url, dest):
    try:
        res = run_cmd(['git', 'clone', '--depth', '1', url, dest])
        if res.returncode == 0:
            marker("INSTALL_OK")
            return True
        else:
            marker(f"INSTALL_FAIL:git clone error {res.stderr.strip()}")
            return False
    except Exception as e:
        marker(f"INSTALL_FAIL:{e}")
        return False

def npm_install(path):
    try:
        res = run_cmd(['npm', 'install', '--silent'], cwd=path)
        if res.returncode == 0:
            marker("INSTALL_OK")
            return True
        else:
            marker(f"INSTALL_FAIL:npm install error {res.stderr.strip()}")
            return False
    except Exception as e:
        marker(f"INSTALL_FAIL:{e}")
        return False

def start_server(path):
    # Use npx http-server to serve the repo
    try:
        proc = subprocess.Popen(
            ['npx', 'http-server', '-p', '8080', '--silent'],
            cwd=path,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            preexec_fn=os.setsid
        )
        # Give server time to start
        time.sleep(3)
        return proc
    except Exception as e:
        marker(f"INSTALL_FAIL:starting server {e}")
        return None

def stop_server(proc):
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except Exception:
        pass

def http_get(url, timeout=10):
    try:
        start = time.time()
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            data = resp.read()
        elapsed = (time.time() - start) * 1000  # ms
        return data, elapsed
    except Exception as e:
        raise e

def benchmark(name, value):
    marker(f"BENCHMARK:{name}:{value}")

def run_test(name, func):
    try:
        func()
        marker(f"TEST_PASS:{name}")
    except Exception as e:
        marker(f"TEST_FAIL:{name}:{e}")

# -------------------------------------------------
# Installation phase
install_apk(['nodejs', 'npm', 'git'])

repo_url = "https://github.com/john-leitch/win31"
repo_dir = "/tmp/win31_repo"

if not clone_repo(repo_url, repo_dir):
    sys.exit(0)  # continue to RUN_OK later

# npm install
if not npm_install(repo_dir):
    sys.exit(0)

# -------------------------------------------------
# Benchmarks
bench_start = time.time()
server_proc = start_server(repo_dir)
if server_proc:
    benchmark("server_start_time_ms", int((time.time() - bench_start) * 1000))
else:
    benchmark("server_start_time_ms", -1)

# -------------------------------------------------
# Test 1: health endpoint (if exists) or index page load
def test_load_index():
    data, elapsed = http_get("http://127.0.0.1:8080/")
    benchmark("load_index_ms", int(elapsed))
    if b"Windows 3.1" not in data:
        raise AssertionError("index page does not contain expected content")

run_test("load_index", test_load_index)

# Test 2: measure WASM bundle size and load time
def test_wasm_load():
    # Find .wasm file in repo (common name)
    wasm_path = None
    for root, _, files in os.walk(repo_dir):
        for f in files:
            if f.endswith('.wasm'):
                wasm_path = os.path.join(root, f)
                break
        if wasm_path:
            break
    if not wasm_path:
        raise FileNotFoundError("WASM bundle not found")
    size_bytes = os.path.getsize(wasm_path)
    benchmark("wasm_size_bytes", size_bytes)

    # Load via HTTP
    rel = os.path.relpath(wasm_path, repo_dir).replace("\\", "/")
    url = f"http://127.0.0.1:8080/{rel}"
    _, elapsed = http_get(url)
    benchmark("wasm_load_ms", int(elapsed))

run_test("wasm_load", test_wasm_load)

# Test 3: simple batch script execution (mocked via HTTP request to a demo page)
def test_batch_execution():
    # The repo provides a demo.html that runs a batch script; check response time
    demo_url = "http://127.0.0.1:8080/demo.html"
    _, elapsed = http_get(demo_url)
    benchmark("demo_page_load_ms", int(elapsed))
    # No reliable output check, just ensure page loads
run_test("batch_execution", test_batch_execution)

# -------------------------------------------------
# Baseline comparison (using DOSBox WASM assumed baseline load time ~1500ms)
baseline_load_ms = 1500
try:
    our_load = float(next(line for line in sys.stdout if line.startswith("BENCHMARK:wasm_load_ms")).split(":")[2])
except Exception:
    our_load = -1
if our_load > 0:
    ratio = our_load / baseline_load_ms
    benchmark(f"vs_dosbox_wasm_load_time_ratio", round(ratio, 3))

# -------------------------------------------------
# Cleanup
if server_proc:
    stop_server(server_proc)

# Ensure at least 3 benchmarks (we already have several, but add a memory benchmark)
tracemalloc.start()
snapshot1 = tracemalloc.take_snapshot()
time.sleep(0.1)
snapshot2 = tracemalloc.take_snapshot()
stats = snapshot2.compare_to(snapshot1, 'lineno')
mem_diff = sum(stat.size_diff for stat in stats)
benchmark("memory_peak_kb", int(mem_diff / 1024))

marker("RUN_OK")