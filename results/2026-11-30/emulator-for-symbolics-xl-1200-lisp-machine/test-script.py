import subprocess, sys, os, time, tracemalloc, shlex, json, pathlib, re

REPO_URL = "https://github.com/unya/xl1200-emu"
REPO_DIR = "/tmp/xl1200-emu"
BASELINE_TOOL = "x86-emu"
BASELINE_STARTUP_MS = 200.0  # assumed baseline startup time in ms

def run_cmd(cmd, cwd=None, capture_output=False):
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            check=False,
            text=True,
            stdout=subprocess.PIPE if capture_output else None,
            stderr=subprocess.PIPE if capture_output else None,
        )
        return result
    except Exception as e:
        return None

def print_marker(msg):
    sys.stdout.write(msg + "\n")
    sys.stdout.flush()

def install_apk_packages():
    pkgs = ["nodejs", "npm", "git", "cargo", "rust"]
    start = time.time()
    result = run_cmd(["apk", "add", "--no-cache"] + pkgs, capture_output=True)
    elapsed = time.time() - start
    if result and result.returncode == 0:
        print_marker(f"INSTALL_OK")
    else:
        reason = (result.stderr.strip() if result else "exception").replace("\n", " ")
        print_marker(f"INSTALL_FAIL:{reason}")
    print_marker(f"BENCHMARK:install_time_s:{elapsed:.3f}")

def clone_repo():
    try:
        if os.path.isdir(REPO_DIR):
            subprocess.run(["rm", "-rf", REPO_DIR], check=False)
        start = time.time()
        res = run_cmd(["git", "clone", REPO_URL, REPO_DIR], capture_output=True)
        elapsed = time.time() - start
        if res and res.returncode == 0:
            print_marker("TEST_PASS:clone_repo")
        else:
            reason = (res.stderr.strip() if res else "exception").replace("\n", " ")
            print_marker(f"TEST_FAIL:clone_repo:{reason}")
        print_marker(f"BENCHMARK:clone_time_s:{elapsed:.3f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:clone_repo:{e}")

def build_binary():
    try:
        build_sh = os.path.join(REPO_DIR, "build.sh")
        if not os.path.isfile(build_sh):
            raise FileNotFoundError("build.sh not found")
        start = time.time()
        res = run_cmd(["sh", "build.sh"], cwd=REPO_DIR, capture_output=True)
        elapsed = time.time() - start
        if res and res.returncode == 0:
            print_marker("TEST_PASS:build_binary")
        else:
            reason = (res.stderr.strip() if res else "exception").replace("\n", " ")
            print_marker(f"TEST_FAIL:build_binary:{reason}")
        print_marker(f"BENCHMARK:build_time_s:{elapsed:.3f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:build_binary:{e}")

def exec_help():
    try:
        exe = "./xl1200-emu"
        exe_path = os.path.join(REPO_DIR, exe)
        if not os.path.isfile(exe_path):
            raise FileNotFoundError(f"{exe} not found")
        start = time.time()
        res = run_cmd([exe_path, "--help"], cwd=REPO_DIR, capture_output=True)
        elapsed = (time.time() - start) * 1000  # ms
        if res and res.returncode == 0 and "Usage" in res.stdout:
            print_marker("TEST_PASS:help_output")
        else:
            reason = (res.stderr.strip() if res else "exception").replace("\n", " ")
            print_marker(f"TEST_FAIL:help_output:{reason}")
        print_marker(f"BENCHMARK:help_startup_ms:{elapsed:.2f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:help_output:{e}")

def run_hello_lisp():
    try:
        exe = "./xl1200-emu"
        exe_path = os.path.join(REPO_DIR, exe)
        hello_path = os.path.join(REPO_DIR, "examples", "hello.lisp")
        if not os.path.isfile(hello_path):
            raise FileNotFoundError("examples/hello.lisp not found")
        start = time.time()
        res = run_cmd([exe_path, hello_path], cwd=REPO_DIR, capture_output=True)
        elapsed = (time.time() - start) * 1000
        expected = "Hello, world"
        if res and res.returncode == 0 and expected in res.stdout:
            print_marker("TEST_PASS:hello_lisp")
        else:
            reason = (res.stderr.strip() if res else "no output").replace("\n", " ")
            print_marker(f"TEST_FAIL:hello_lisp:{reason}")
        print_marker(f"BENCHMARK:hello_lisp_ms:{elapsed:.2f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:hello_lisp:{e}")

def load_system_image():
    try:
        exe = "./xl1200-emu"
        exe_path = os.path.join(REPO_DIR, exe)
        img_path = os.path.join(REPO_DIR, "samples", "system.img")
        if not os.path.isfile(img_path):
            raise FileNotFoundError("samples/system.img not found")
        start = time.time()
        # Run the emulator with the image and a command to load *load*
        cmd = f"{exe_path} -i {img_path} -c '*load*'"
        res = run_cmd(shlex.split(cmd), cwd=REPO_DIR, capture_output=True)
        elapsed = (time.time() - start) * 1000
        if res and res.returncode == 0 and "initialized" in (res.stdout + res.stderr).lower():
            print_marker("TEST_PASS:load_image")
        else:
            reason = (res.stderr.strip() if res else "no output").replace("\n", " ")
            print_marker(f"TEST_FAIL:load_image:{reason}")
        print_marker(f"BENCHMARK:load_image_ms:{elapsed:.2f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:load_image:{e}")

def benchmark_startup():
    try:
        exe = "./xl1200-emu"
        exe_path = os.path.join(REPO_DIR, exe)
        start = time.time()
        res = run_cmd([exe_path, "--version"], cwd=REPO_DIR, capture_output=True)
        elapsed_ms = (time.time() - start) * 1000
        if res and res.returncode == 0:
            print_marker("TEST_PASS:startup_time")
        else:
            print_marker("TEST_FAIL:startup_time:non-zero exit")
        print_marker(f"BENCHMARK:startup_time_ms:{elapsed_ms:.2f}")
        # compare vs baseline
        ratio = elapsed_ms / BASELINE_STARTUP_MS if BASELINE_STARTUP_MS else 0
        print_marker(f"BENCHMARK:vs_{BASELINE_TOOL}_startup_ratio:{ratio:.3f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:startup_time:{e}")

def memory_benchmark():
    try:
        tracemalloc.start()
        exe = "./xl1200-emu"
        exe_path = os.path.join(REPO_DIR, exe)
        res = run_cmd([exe_path, "--help"], cwd=REPO_DIR, capture_output=True)
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print_marker(f"BENCHMARK:memory_peak_kb:{peak/1024:.2f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:memory_benchmark:{e}")

def main():
    install_apk_packages()
    clone_repo()
    build_binary()
    exec_help()
    run_hello_lisp()
    load_system_image()
    benchmark_startup()
    memory_benchmark()
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()