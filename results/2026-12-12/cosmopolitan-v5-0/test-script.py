#!/usr/bin/env python3
import subprocess
import sys
import time
import os
import shutil
import tracemalloc
import json

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, **kwargs):
    try:
        start = time.time()
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)
        elapsed = time.time() - start
        return result, elapsed
    except Exception as e:
        return None, 0.0

def install_apk(pkg):
    result, _ = run_cmd(['apk', 'add', '--no-cache', pkg])
    if result and result.returncode == 0:
        print_marker("INSTALL_OK")
        return True
    else:
        reason = (result.stderr.strip() if result else "exception")
        print_marker(f"INSTALL_FAIL:{reason}")
        return False

def install_pip(pkg):
    result, _ = run_cmd([sys.executable, '-m', 'pip', 'install', '--quiet', pkg])
    if result and result.returncode == 0:
        print_marker("INSTALL_OK")
        return True
    else:
        reason = (result.stderr.strip() if result else "exception")
        print_marker(f"INSTALL_FAIL:{reason}")
        return False

def benchmark(name, func):
    tracemalloc.start()
    start = time.time()
    try:
        func()
        success = True
    except Exception as e:
        success = False
        err = str(e)
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    elapsed = time.time() - start
    print_marker(f"BENCHMARK:{name}:{elapsed:.4f}")
    return elapsed, peak, success, err if not success else None

# 1. Install required system packages
install_apk('git')
install_apk('make')
install_apk('gcc')
install_apk('musl-dev')
install_apk('openssl-dev')
install_apk('libc-dev')

# 2. Clone repository
repo_url = "https://github.com/jart/cosmopolitan"
repo_dir = "/tmp/cosmopolitan"
if os.path.isdir(repo_dir):
    shutil.rmtree(repo_dir)
clone_res, clone_time = run_cmd(['git', 'clone', '--depth', '1', repo_url, repo_dir])
if clone_res and clone_res.returncode == 0:
    print_marker("INSTALL_OK")
else:
    reason = clone_res.stderr.strip() if clone_res else "git clone failed"
    print_marker(f"INSTALL_FAIL:{reason}")

# 3. Build runtime library
def build_runtime():
    os.chdir(repo_dir)
    res, _ = run_cmd(['make', '-j4'])
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip())
build_time, _, build_success, build_err = benchmark("build_runtime", build_runtime)
if build_success:
    print_marker("TEST_PASS:build_runtime")
else:
    print_marker(f"TEST_FAIL:build_runtime:{build_err}")

# 4. Compile hello world
hello_c = r'''
#include <stdio.h>
int main(){printf("Hello Cosmopolitan!\n");return 0;}
'''
hello_path = "/tmp/hello.c"
with open(hello_path, "w") as f:
    f.write(hello_c)

def compile_hello():
    os.chdir(repo_dir)
    cl_path = os.path.join(repo_dir, "o//tool", "cl")
    if not os.path.isfile(cl_path):
        raise FileNotFoundError("cl wrapper not found")
    cmd = [cl_path, "-static", "-o", "/tmp/hello_cosmo.com", hello_path]
    res, _ = run_cmd(cmd)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip())
compile_time, _, compile_success, compile_err = benchmark("compile_hello", compile_hello)
if compile_success:
    print_marker("TEST_PASS:compile_hello")
else:
    print_marker(f"TEST_FAIL:compile_hello:{compile_err}")

# 5. Execute binary (Linux native)
def run_cosmo_binary():
    res, _ = run_cmd(['/tmp/hello_cosmo.com'])
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip())
run_time, _, run_success, run_err = benchmark("run_cosmo_binary", run_cosmo_binary)
if run_success:
    print_marker("TEST_PASS:run_cosmo_binary")
else:
    print_marker(f"TEST_FAIL:run_cosmo_binary:{run_err}")

# 6. Native gcc compile for comparison
native_c_path = "/tmp/hello_native.c"
with open(native_c_path, "w") as f:
    f.write(hello_c)

def compile_native():
    cmd = ["gcc", "-static", "-o", "/tmp/hello_native.com", native_c_path]
    res, _ = run_cmd(cmd)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip())
native_compile_time, _, native_compile_success, native_compile_err = benchmark("compile_native", compile_native)
if native_compile_success:
    print_marker("TEST_PASS:compile_native")
else:
    print_marker(f"TEST_FAIL:compile_native:{native_compile_err}")

def run_native_binary():
    res, _ = run_cmd(['/tmp/hello_native.com'])
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip())
native_run_time, _, native_run_success, native_run_err = benchmark("run_native_binary", run_native_binary)
if native_run_success:
    print_marker("TEST_PASS:run_native_binary")
else:
    print_marker(f"TEST_FAIL:run_native_binary:{native_run_err}")

# 7. Benchmark vs baseline (native)
if run_success and native_run_success:
    ratio = run_time / native_run_time if native_run_time != 0 else 0
    print_marker(f"BENCHMARK:vs_gcc_run_ratio:{ratio:.4f}")

# Ensure at least three benchmark lines (we already printed many)
# Final marker
print_marker("RUN_OK")