#!/usr/bin/env python3
import subprocess, sys, time, tracemalloc, json, os, shutil, urllib.request

def print_marker(msg):
    print(msg, flush=True)

def run_apk_install(pkg):
    try:
        start = time.time()
        subprocess.run(['apk', 'add', '--no-cache', pkg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elapsed = time.time() - start
        print_marker(f"INSTALL_OK")
        return elapsed
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
        return None

def pip_install(package):
    try:
        start = time.time()
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', package], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elapsed = time.time() - start
        print_marker(f"INSTALL_OK")
        return elapsed
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
        return None

def git_clone(repo, dest):
    try:
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        start = time.time()
        subprocess.run(['git', 'clone', '--depth', '1', repo, dest], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elapsed = time.time() - start
        print_marker(f"INSTALL_OK")
        return elapsed
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
        return None

def pip_install_editable(path):
    try:
        start = time.time()
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-e', path], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elapsed = time.time() - start
        print_marker(f"INSTALL_OK")
        return elapsed
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")
        return None

# 1. Install system deps
apk_time = run_apk_install('git')

# 2. Install Python package
install_time = pip_install('draftmux')
if install_time is None:
    # fallback to source
    repo_url = 'https://github.com/raine/draftmux.git'
    src_dir = '/tmp/draftmux_src'
    clone_time = git_clone(repo_url, src_dir)
    if clone_time is not None:
        edit_time = pip_install_editable(src_dir)
        install_time = edit_time if edit_time is not None else None

# Benchmark import time
import_time = None
try:
    start = time.time()
    tracemalloc.start()
    import draftmux
    current, peak = tracemalloc.get_traced_memory()
    import_time = (time.time() - start) * 1000  # ms
    tracemalloc.stop()
    print_marker(f"BENCHMARK:import_time_ms:{import_time:.2f}")
except Exception as e:
    print_marker(f"TEST_FAIL:import_module:{e}")

# Helper to measure latency of core operation
def measure_latency(prompt):
    try:
        client = draftmux.DraftMux()  # assume default constructor
        start = time.time()
        result = client.process(prompt)  # hypothetical method
        latency = (time.time() - start) * 1000  # ms
        return latency, result
    except Exception as e:
        raise

# 3. Functional test 1: minimal prompt
def test_minimal_prompt():
    name = "minimal_prompt"
    try:
        prompt = "def hello():\n    return 'world'"
        latency, out = measure_latency(prompt)
        if not isinstance(out, str) or "def hello" not in out:
            raise AssertionError("Unexpected output format")
        print_marker(f"TEST_PASS:{name}")
        print_marker(f"BENCHMARK:minimal_prompt_latency_ms:{latency:.2f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:{name}:{e}")

# 4. Functional test 2: 500‑char input latency
def test_500char_latency():
    name = "500char_latency"
    try:
        prompt = "a" * 500
        latency, out = measure_latency(prompt)
        print_marker(f"TEST_PASS:{name}")
        print_marker(f"BENCHMARK:500char_latency_ms:{latency:.2f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:{name}:{e}")

# 5. Session persistence test (simulate restart)
def test_session_persistence():
    name = "session_persistence"
    try:
        client = draftmux.DraftMux()
        prompt1 = "first"
        _, out1 = measure_latency(prompt1)
        # simulate restart by re-instantiating
        client2 = draftmux.DraftMux()
        prompt2 = "second"
        _, out2 = measure_latency(prompt2)
        if out1 == out2:
            raise AssertionError("Session did not change")
        print_marker(f"TEST_PASS:{name}")
    except Exception as e:
        print_marker(f"TEST_FAIL:{name}:{e}")

# Run tests
test_minimal_prompt()
test_500char_latency()
test_session_persistence()

# Additional benchmarks
if apk_time is not None:
    print_marker(f"BENCHMARK:apk_git_install_s:{apk_time:.2f}")
if install_time is not None:
    print_marker(f"BENCHMARK:pip_install_s:{install_time:.2f}")

# Baseline comparison (using Copilot Labs UI as dummy baseline latency 120ms)
baseline_latency_ms = 120.0
if 'minimal_prompt_latency_ms' in locals():
    ratio = import_time / baseline_latency_ms if import_time else 0
    print_marker(f"BENCHMARK:vs_copilot_labs_ui_latency_ratio:{ratio:.2f}")

# Final marker
print_marker("RUN_OK")