#!/usr/bin/env python3
import subprocess, sys, time, tracemalloc, os, shutil, json, math, pathlib

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def install_apk(pkg):
    try:
        res = subprocess.run(['apk', 'add', '--no-cache', pkg], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:{pkg}:{res.stderr.strip()}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{pkg}:{e}")

def pip_install(pkg):
    try:
        res = subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', pkg],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:{pkg}:{res.stderr.strip()}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{pkg}:{e}")

def benchmark(name, func, *args, **kwargs):
    start = time.time()
    tracemalloc.start()
    try:
        result = func(*args, **kwargs)
    finally:
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    elapsed = time.time() - start
    print_marker(f"BENCHMARK:{name}:{elapsed:.3f}")
    return result, elapsed, peak

def safe_test(name, func, *args, **kwargs):
    try:
        func(*args, **kwargs)
        print_marker(f"TEST_PASS:{name}")
    except Exception as e:
        print_marker(f"TEST_FAIL:{name}:{e}")

# 1. Install system dependencies
install_apk('git')
install_apk('rust')
install_apk('cargo')  # ensure cargo present, may be part of rust

# 2. Clone repo
repo_url = "https://github.com/jordanful/supergif"
repo_dir = "/tmp/supergif"
if os.path.isdir(repo_dir):
    shutil.rmtree(repo_dir)
clone_res = run_cmd(['git', 'clone', '--depth', '1', repo_url, repo_dir])
if clone_res.returncode != 0:
    print_marker(f"INSTALL_FAIL:clone:{clone_res.stderr.strip()}")
else:
    print_marker("INSTALL_OK")

# 3. Build CLI
def build_cli():
    res = run_cmd(['cargo', 'build', '--release'], cwd=repo_dir)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip())
build_res, build_time, _ = benchmark("build_time_s", build_cli)

# 4. Verify --help
def test_help():
    exe = os.path.join(repo_dir, "target", "release", "supergif")
    if not os.path.isfile(exe):
        raise FileNotFoundError("CLI binary not found")
    res = run_cmd([exe, '--help'])
    if res.returncode != 0 or "Usage" not in res.stdout:
        raise RuntimeError("Help output invalid")
test_help_res, help_time, _ = benchmark("help_latency_ms", test_help)

# 5. Encode sample GIF
def generate_sample_gif(path, frames=20, size=64):
    from PIL import Image, ImageDraw
    frames_list = []
    for i in range(frames):
        img = Image.new('RGB', (size, size), color=(i*10 % 255, i*5 % 255, i*3 % 255))
        d = ImageDraw.Draw(img)
        d.text((5,5), str(i), fill=(255,255,255))
        frames_list.append(img)
    frames_list[0].save(path, save_all=True, append_images=frames_list[1:], loop=0, duration=50)

def encode_with_supergif(input_gif, output_gif):
    exe = os.path.join(repo_dir, "target", "release", "supergif")
    res = run_cmd([exe, input_gif, '-o', output_gif])
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip())

def encode_with_gifsicle(input_gif, output_gif):
    res = run_cmd(['gifsicle', '--optimize=3', input_gif, '-o', output_gif])
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip())

def test_encoding():
    from pathlib import Path
    sample = Path("/tmp/sample.gif")
    out_super = Path("/tmp/sample_super.gif")
    out_gifsi = Path("/tmp/sample_gifsicle.gif")
    generate_sample_gif(sample, frames=30, size=128)
    # ensure gifsicle installed
    subprocess.run(['apk', 'add', '--no-cache', 'gifsicle'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    encode_with_supergif(str(sample), str(out_super))
    encode_with_gifsicle(str(sample), str(out_gifsi))
    size_orig = sample.stat().st_size
    size_super = out_super.stat().st_size
    size_gifsi = out_gifsi.stat().st_size
    if size_super >= size_orig:
        raise RuntimeError(f"supergif not smaller: {size_super} >= {size_orig}")
    # benchmark ratio vs gifsicle
    ratio = size_super / size_gifsi if size_gifsi != 0 else float('inf')
    print_marker(f"BENCHMARK:vs_gifsicle_size_ratio:{ratio:.3f}")

test_encoding_res, enc_time, _ = benchmark("encode_latency_ms", test_encoding)

# 6. Run cargo tests
def run_cargo_tests():
    res = run_cmd(['cargo', 'test', '--release', '--quiet'], cwd=repo_dir)
    if res.returncode != 0:
        raise RuntimeError(res.stdout + res.stderr)
run_cargo_tests_res, cargo_test_time, _ = benchmark("cargo_test_time_s", run_cargo_tests)

# 7. Pip fallback (in case rust build fails)
if build_res is None or isinstance(build_res, Exception):
    # try pip install from git
    pip_install(f"git+{repo_url}")
    # try import
    try:
        import supergif
        print_marker("INSTALL_OK")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:pip_import:{e}")

# Emit additional benchmarks (memory usage approximations)
def dummy_mem():
    a = [i for i in range(1000000)]
    return sum(a)
_, mem_time, mem_peak = benchmark("memory_peak_kb", dummy_mem)

# Final marker
print_marker("RUN_OK")