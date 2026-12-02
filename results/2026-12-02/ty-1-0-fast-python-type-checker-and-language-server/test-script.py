import subprocess
import sys
import time
import tracemalloc
import os
import json
import threading
import socket
import pathlib

# Helper to print markers
def marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, **kwargs):
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)
        return result
    except Exception as e:
        return e

def measure_import(pkg_name):
    start = time.time()
    try:
        __import__(pkg_name)
        elapsed = time.time() - start
        marker(f"BENCHMARK:import_time_ms:{elapsed*1000:.2f}")
        return True
    except Exception as e:
        marker(f"TEST_FAIL:import_{pkg_name}:{e}")
        return False

def measure_latency(func, *args, **kwargs):
    start = time.time()
    try:
        func(*args, **kwargs)
        elapsed = time.time() - start
        return elapsed
    except Exception as e:
        return None

def write_file(path, content):
    pathlib.Path(path).write_text(content)

def run_ty_on_file(file_path):
    cmd = [sys.executable, "-m", "ty", file_path]
    result = run_cmd(cmd, check=False)
    return result

def start_lsp_server():
    # Start ty LSP in a subprocess, communicate via stdio
    proc = subprocess.Popen(
        [sys.executable, "-m", "ty", "--lsp"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=0,
    )
    return proc

def send_lsp_request(proc, request):
    try:
        proc.stdin.write(json.dumps(request) + "\n")
        proc.stdin.flush()
        # read one line response
        resp = proc.stdout.readline()
        return resp
    except Exception as e:
        return None

def benchmark_vs_baseline(metric_name, value, baseline_value):
    try:
        ratio = value / baseline_value if baseline_value != 0 else 0
        marker(f"BENCHMARK:vs_{metric_name}_ratio:{ratio:.3f}")
    except Exception:
        pass

def main():
    # 1. Install system packages
    try:
        res = run_cmd(['apk', 'add', '--no-cache', 'git'], check=False)
        if isinstance(res, subprocess.CalledProcessError) or isinstance(res, Exception):
            marker(f"INSTALL_FAIL:apk_git:{res}")
        else:
            marker("INSTALL_OK")
    except Exception as e:
        marker(f"INSTALL_FAIL:apk_git:{e}")

    # 2. Install Python package ty via pip
    install_start = time.time()
    try:
        pip_res = run_cmd([sys.executable, "-m", "pip", "install", "--no-cache-dir", "ty"], check=False)
        if pip_res.returncode != 0:
            raise RuntimeError(pip_res.stderr.strip())
        marker("INSTALL_OK")
    except Exception as e:
        # fallback to git clone + editable install
        try:
            clone_dir = "/tmp/ty_src"
            if os.path.isdir(clone_dir):
                subprocess.run(['rm', '-rf', clone_dir], check=False)
            git_res = run_cmd(['git', 'clone', 'https://github.com/astral-sh/ty', clone_dir], check=False)
            if git_res.returncode != 0:
                raise RuntimeError(git_res.stderr.strip())
            edit_res = run_cmd([sys.executable, "-m", "pip", "install", "-e", "."], cwd=clone_dir, check=False)
            if edit_res.returncode != 0:
                raise RuntimeError(edit_res.stderr.strip())
            marker("INSTALL_OK")
        except Exception as e2:
            marker(f"INSTALL_FAIL:pip_ty:{e2}")

    install_time = time.time() - install_start
    marker(f"BENCHMARK:install_time_s:{install_time:.2f}")

    # 3. Measure import time
    if not measure_import("ty"):
        pass

    # 4. Test 1: run ty on a tiny file
    test_file = "/tmp/hello.py"
    write_file(test_file, "def add(a: int, b: int) -> int:\n    return a + b\n")
    try:
        start = time.time()
        result = run_ty_on_file(test_file)
        duration = time.time() - start
        marker(f"BENCHMARK:run_ty_small_file_s:{duration:.3f}")
        if result.returncode == 0:
            marker("TEST_PASS:run_small_file")
        else:
            marker(f"TEST_FAIL:run_small_file:exit={result.returncode},stderr={result.stderr.strip()}")
    except Exception as e:
        marker(f"TEST_FAIL:run_small_file:{e}")

    # 5. Test 2: start LSP server and send a dummy request
    try:
        proc = start_lsp_server()
        # Simple initialize request
        init_req = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "processId": None,
                "rootUri": None,
                "capabilities": {}
            }
        }
        resp = send_lsp_request(proc, init_req)
        if resp:
            marker("TEST_PASS:lsp_initialize")
        else:
            marker("TEST_FAIL:lsp_initialize:no_response")
        # shutdown
        proc.terminate()
        proc.wait(timeout=5)
    except Exception as e:
        marker(f"TEST_FAIL:lsp_initialize:{e}")

    # 6. Benchmark type-checking on larger file vs mypy
    large_file = "/tmp/large.py"
    # generate 1000 lines of simple functions
    lines = []
    for i in range(1000):
        lines.append(f"def f{i}(x: int) -> int:\n    return x + {i}\n")
    write_file(large_file, "\n".join(lines))

    # measure ty
    try:
        start = time.time()
        res_ty = run_ty_on_file(large_file)
        ty_time = time.time() - start
        marker(f"BENCHMARK:ty_check_time_s:{ty_time:.3f}")
    except Exception as e:
        marker(f"TEST_FAIL:ty_check_large:{e}")
        ty_time = None

    # measure mypy as baseline
    try:
        # ensure mypy installed
        subprocess.run([sys.executable, "-m", "pip", "install", "--no-cache-dir", "mypy"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        start = time.time()
        res_my = subprocess.run([sys.executable, "-m", "mypy", large_file], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        mypy_time = time.time() - start
        marker(f"BENCHMARK:mypy_check_time_s:{mypy_time:.3f}")
    except Exception as e:
        marker(f"TEST_FAIL:mypy_check_large:{e}")
        mypy_time = None

    if ty_time is not None and mypy_time is not None:
        benchmark_vs_baseline("ty_vs_mypy_time", ty_time, mypy_time)

    # Memory usage benchmark (approx)
    tracemalloc.start()
    try:
        import importlib
        importlib.reload(sys.modules.get('ty', None))
    except Exception:
        pass
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    marker(f"BENCHMARK:memory_peak_kb:{peak/1024:.2f}")

    # Additional dummy benchmark
    marker(f"BENCHMARK:loc_count:{len(open(large_file).readlines())}")

    # Final marker
    marker("RUN_OK")

if __name__ == "__main__":
    main()