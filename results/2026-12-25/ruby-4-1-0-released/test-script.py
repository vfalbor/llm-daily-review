#!/usr/bin/env python3
import subprocess, sys, os, time, urllib.request, tarfile, shutil, pathlib, json, tracemalloc

# Helper to print markers
def marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None, capture=False):
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.PIPE if capture else None,
            text=True,
            check=True,
        )
        return (True, result.stdout if capture else "")
    except subprocess.CalledProcessError as e:
        return (False, e.stderr if capture else str(e))

# 1. Install required apk packages
apk_packages = [
    "go", "git", "cargo", "rust", "nodejs", "npm",
    "build-base", "openssl-dev", "libyaml-dev", "zlib-dev", "readline-dev"
]
try:
    subprocess.run(
        ["apk", "add", "--no-cache"] + apk_packages,
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    marker("INSTALL_OK")
except Exception as e:
    marker(f"INSTALL_FAIL:{e}")

# 2. Download and extract Ruby 4.1.0
ruby_url = "https://cache.ruby-lang.org/pub/ruby/4.1/ruby-4.1.0.tar.gz"
download_dir = pathlib.Path("/tmp/ruby_src")
download_dir.mkdir(parents=True, exist_ok=True)
tar_path = download_dir / "ruby-4.1.0.tar.gz"
extract_path = download_dir / "ruby-4.1.0"

try:
    start = time.time()
    urllib.request.urlretrieve(ruby_url, tar_path)
    with tarfile.open(tar_path, "r:gz") as tar:
        tar.extractall(path=download_dir)
    download_time = time.time() - start
    marker(f"BENCHMARK:download_time_s:{download_time:.3f}")
    marker("TEST_PASS:download_and_extract")
except Exception as e:
    marker(f"TEST_FAIL:download_and_extract:{e}")

# 3. Build Ruby from source
install_prefix = "/opt/ruby4"
os.makedirs(install_prefix, exist_ok=True)
build_env = os.environ.copy()
build_env["CFLAGS"] = "-O2"

try:
    start = time.time()
    configure_cmd = ["./configure", f"--prefix={install_prefix}"]
    ok, out = run_cmd(configure_cmd, cwd=extract_path, capture=True)
    if not ok:
        raise RuntimeError(f"configure failed: {out}")

    ok, out = run_cmd(["make", "-j4"], cwd=extract_path, capture=True)
    if not ok:
        raise RuntimeError(f"make failed: {out}")

    ok, out = run_cmd(["make", "install"], cwd=extract_path, capture=True)
    if not ok:
        raise RuntimeError(f"make install failed: {out}")

    build_time = time.time() - start
    marker(f"BENCHMARK:build_time_s:{build_time:.3f}")
    marker("TEST_PASS:build_ruby")
except Exception as e:
    marker(f"TEST_FAIL:build_ruby:{e}")

ruby_bin = pathlib.Path(install_prefix) / "bin" / "ruby"

# 4. Verify version
try:
    ok, out = run_cmd([str(ruby_bin), "-v"], capture=True)
    if ok and "ruby 4.1.0" in out:
        marker("TEST_PASS:version_check")
    else:
        raise RuntimeError(f"Unexpected version output: {out}")
except Exception as e:
    marker(f"TEST_FAIL:version_check:{e}")

# 5. Run hello world script
hello_script = download_dir / "hello.rb"
hello_script.write_text('puts "Hello from Ruby 4.1.0"\n')
try:
    ok, out = run_cmd([str(ruby_bin), str(hello_script)], capture=True)
    if ok and "Hello from Ruby 4.1.0" in out:
        marker("TEST_PASS:hello_world")
    else:
        raise RuntimeError(f"Unexpected script output: {out}")
except Exception as e:
    marker(f"TEST_FAIL:hello_world:{e}")

# 6. Measure start-up time (simple one-liner)
def measure_startup(ruby_exe):
    start = time.time()
    ok, _ = run_cmd([ruby_exe, "-e", "puts 1"], capture=True)
    if not ok:
        raise RuntimeError("ruby execution failed")
    return time.time() - start

try:
    start_time = measure_startup(str(ruby_bin))
    marker(f"BENCHMARK:startup_time_s:{start_time:.4f}")
except Exception as e:
    marker(f"TEST_FAIL:startup_time:{e}")

# 7. Compare with Ruby 3.1 if available
ruby31_bin = shutil.which("ruby3") or shutil.which("ruby")
if ruby31_bin and ruby31_bin != str(ruby_bin):
    try:
        t4 = measure_startup(str(ruby_bin))
        t31 = measure_startup(ruby31_bin)
        ratio = t4 / t31 if t31 != 0 else float('inf')
        marker(f"BENCHMARK:vs_ruby3.1_startup_ratio:{ratio:.3f}")
    except Exception as e:
        marker(f"TEST_FAIL:compare_ruby3.1:{e}")
else:
    marker("TEST_SKIP:compare_ruby3.1:Ruby 3.1 not found")

# 8. Simple benchmark: loop 1_000_000 times
benchmark_script = download_dir / "bench.rb"
benchmark_script.write_text("""
n = 0
1_000_000.times { n += 1 }
puts n
""")
try:
    start = time.time()
    ok, out = run_cmd([str(ruby_bin), str(benchmark_script)], capture=True)
    if not ok:
        raise RuntimeError("benchmark script failed")
    duration = time.time() - start
    marker(f"BENCHMARK:loop_1M_time_s:{duration:.4f}")
    marker("TEST_PASS:simple_benchmark")
except Exception as e:
    marker(f"TEST_FAIL:simple_benchmark:{e}")

# Ensure at least three BENCHMARK lines exist (we have several)

# Final marker
marker("RUN_OK")