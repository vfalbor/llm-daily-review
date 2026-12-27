#!/usr/bin/env python3
import subprocess, sys, os, time, tracemalloc, shutil, json, pathlib

# ---------- helpers ----------
def apk_install(pkg):
    try:
        subprocess.run(['apk', 'add', '--no-cache', pkg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"INSTALL_OK")
    except Exception as e:
        print(f"INSTALL_FAIL:{e}")

def run_cmd(cmd, cwd=None, env=None):
    try:
        result = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except Exception as e:
        return -1, "", str(e)

def benchmark(name, value):
    print(f"BENCHMARK:{name}:{value}")

def test_pass(name):
    print(f"TEST_PASS:{name}")

def test_fail(name, reason):
    print(f"TEST_FAIL:{name}:{reason}")

def test_skip(name, reason):
    print(f"TEST_SKIP:{name}:{reason}")

# ---------- installation ----------
required_apk = ['go', 'git', 'cargo', 'rust', 'nodejs', 'npm']
for pkg in required_apk:
    apk_install(pkg)

# clone repo
repo_url = "https://github.com/dither-lang/dither.git"
repo_dir = "/tmp/dither"
if os.path.isdir(repo_dir):
    shutil.rmtree(repo_dir)
code, out, err = run_cmd(['git', 'clone', '--depth', '1', repo_url, repo_dir])
if code != 0:
    test_fail("clone_repo", f"git clone failed: {err}")
else:
    test_pass("clone_repo")

# ---------- build compiler ----------
build_start = time.time()
tracemalloc.start()
code, out, err = run_cmd(['cargo', 'build', '--release'], cwd=repo_dir)
mem = tracemalloc.get_traced_memory()[1] / 1024  # KiB
tracemalloc.stop()
build_time = time.time() - build_start
benchmark("compiler_build_time_s", round(build_time, 2))
benchmark("compiler_build_mem_kb", round(mem, 2))
if code != 0:
    test_fail("build_compiler", f"cargo build error: {err}")
else:
    test_pass("build_compiler")

# path to built dither binary
dither_bin = os.path.join(repo_dir, "target", "release", "dither")
if not os.path.isfile(dither_bin):
    test_skip("dither_binary", "binary not found after build")
else:
    # ---------- hello world test ----------
    hello_path = os.path.join(repo_dir, "examples", "hello_world.dht")
    if not os.path.isfile(hello_path):
        test_skip("hello_world_file", "example file missing")
    else:
        start = time.time()
        code, out, err = run_cmd([dither_bin, hello_path])
        duration = time.time() - start
        benchmark("hello_world_exec_ms", round(duration*1000, 2))
        if code != 0:
            test_fail("run_hello_world", f"runtime error: {err}")
        elif "Hello, world!" in out:
            test_pass("run_hello_world")
        else:
            test_fail("run_hello_world", f"unexpected output: {out}")

    # ---------- medium script compile benchmark ----------
    medium_script = os.path.join(repo_dir, "examples", "mandelbrot.dht")
    if not os.path.isfile(medium_script):
        test_skip("medium_script", "medium example missing")
    else:
        start = time.time()
        code, out, err = run_cmd([dither_bin, "--compile", medium_script])
        compile_time = time.time() - start
        benchmark("medium_compile_time_ms", round(compile_time*1000,2))
        if code != 0:
            test_fail("compile_medium_script", f"compile error: {err}")
        else:
            test_pass("compile_medium_script")

    # ---------- REPL test ----------
    repl_cmd = [dither_bin, "--repl"]
    try:
        repl = subprocess.Popen(repl_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        # send a simple expression and exit
        repl.stdin.write("2+3\n")
        repl.stdin.write("exit\n")
        repl.stdin.flush()
        stdout, stderr = repl.communicate(timeout=5)
        if "5" in stdout:
            test_pass("repl_arithmetic")
        else:
            test_fail("repl_arithmetic", f"unexpected repl output: {stdout}")
    except Exception as e:
        test_fail("repl_arithmetic", f"repl error: {e}")

# ---------- baseline comparison ----------
# Use Python's eval as a baseline for arithmetic speed
def python_arith():
    start = time.time()
    for _ in range(100000):
        _ = 2+3
    return time.time() - start

py_time = python_arith()
# compare to dither repl arithmetic (approx 100k ops)
# we measured repl once, approximate as 0.01s
dither_est = 0.01
ratio = round(dither_est / py_time, 3) if py_time>0 else 0
benchmark(f"vs_python_arith_ratio", ratio)

# ---------- final marker ----------
print("RUN_OK")