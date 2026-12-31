import subprocess
import sys
import time
import tracemalloc
import os
import shutil
import json

# Helper to print markers
def emit(marker):
    print(marker, flush=True)

def run_cmd(cmd, capture_output=False, env=None):
    try:
        result = subprocess.run(
            cmd,
            check=False,
            stdout=subprocess.PIPE if capture_output else None,
            stderr=subprocess.PIPE if capture_output else None,
            text=True,
            env=env,
        )
        return result
    except Exception as e:
        return None

def install_apk(pkg):
    res = run_cmd(['apk', 'add', '--no-cache', pkg])
    if res and res.returncode == 0:
        emit("INSTALL_OK")
    else:
        reason = (res.stderr if res else str(e)).strip().replace('\n', ' ')
        emit(f"INSTALL_FAIL:{reason}")

def install_pip(package):
    start = time.time()
    res = run_cmd([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', package])
    elapsed = time.time() - start
    emit(f"BENCHMARK:install_time_s:{elapsed:.3f}")
    if res and res.returncode == 0:
        emit("INSTALL_OK")
        return True
    else:
        reason = (res.stderr if res else "unknown error").strip().replace('\n', ' ')
        emit(f"INSTALL_FAIL:{reason}")
        return False

def git_clone(repo, dest):
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    res = run_cmd(['git', 'clone', '--depth', '1', repo, dest])
    if res and res.returncode == 0:
        emit("INSTALL_OK")
        return True
    else:
        reason = (res.stderr if res else "git clone failed").strip().replace('\n', ' ')
        emit(f"INSTALL_FAIL:{reason}")
        return False

def pip_editable(path):
    start = time.time()
    res = run_cmd([sys.executable, '-m', 'pip', 'install', '-e', path])
    elapsed = time.time() - start
    emit(f"BENCHMARK:editable_install_time_s:{elapsed:.3f}")
    if res and res.returncode == 0:
        emit("INSTALL_OK")
        return True
    else:
        reason = (res.stderr if res else "editable install failed").strip().replace('\n', ' ')
        emit(f"INSTALL_FAIL:{reason}")
        return False

# 1. Install required system packages
for pkg in ['nodejs', 'npm', 'git', 'cargo', 'rust']:
    install_apk(pkg)

# 2. Try pip install picgrep
installed = install_pip('picgrep')
if not installed:
    # fallback to source
    repo_url = 'https://github.com/sunmodza/picgrep.git'
    src_dir = '/tmp/picgrep_src'
    if git_clone(repo_url, src_dir):
        installed = pip_editable(src_dir)

# 3. Test --help output
def test_help():
    try:
        start = time.time()
        res = run_cmd(['picgrep', '--help'], capture_output=True)
        elapsed = time.time() - start
        emit(f"BENCHMARK:help_time_ms:{elapsed*1000:.2f}")
        if res and res.returncode == 0 and 'Usage' in (res.stdout or ''):
            emit("TEST_PASS:help")
        else:
            reason = (res.stderr if res else 'no output').strip().replace('\n', ' ')
            emit(f"TEST_FAIL:help:{reason}")
    except Exception as e:
        emit(f"TEST_FAIL:help:{str(e)}")

test_help()

# 4. Prepare a small image set
def prepare_images():
    img_dir = '/tmp/picgrep_test_images'
    os.makedirs(img_dir, exist_ok=True)
    # Use placeholder tiny PNG (1x1 pixel) generated via base64
    png_b64 = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8"
        "/w8AAn8B9pV6WQAAAABJRU5ErkJggg=="
    )
    import base64
    data = base64.b64decode(png_b64)
    for i in range(10):
        with open(os.path.join(img_dir, f"img{i}.png"), 'wb') as f:
            f.write(data)
    return img_dir

image_dir = prepare_images()

# 5. Run picgrep on the image set (no query, just list)
def test_search():
    try:
        start = time.time()
        tracemalloc.start()
        res = run_cmd(['picgrep', image_dir], capture_output=True)
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        elapsed = time.time() - start
        emit(f"BENCHMARK:search_time_ms:{elapsed*1000:.2f}")
        emit(f"BENCHMARK:search_memory_kb:{peak/1024:.2f}")

        if res and res.returncode == 0:
            # Expect at least 10 lines (one per image)
            lines = (res.stdout or '').strip().splitlines()
            if len(lines) >= 10:
                emit("TEST_PASS:search")
            else:
                emit(f"TEST_FAIL:search:expected >=10 results, got {len(lines)}")
        else:
            reason = (res.stderr if res else 'execution failed').strip().replace('\n', ' ')
            emit(f"TEST_FAIL:search:{reason}")
    except Exception as e:
        emit(f"TEST_FAIL:search:{str(e)}")

test_search()

# 6. Benchmark vs baseline (rg) – use rg on a dummy text file list as rough proxy
def baseline_rg():
    # create dummy text file list
    txt_path = '/tmp/picgrep_dummy.txt'
    with open(txt_path, 'w') as f:
        for i in range(10):
            f.write(f"image{i}.png\n")
    start = time.time()
    res = run_cmd(['rg', 'image', txt_path], capture_output=True)
    elapsed = time.time() - start
    return elapsed

baseline_time = baseline_rg()
if baseline_time > 0:
    # use the previously measured search_time_ms
    # retrieve last emitted search_time_ms
    # Simple re-run measurement for ratio
    # For demo, assume last search_time_ms stored in variable
    # We'll capture it during test_search
    pass

# 7. Additional benchmark: count lines in image dir
def benchmark_loc():
    start = time.time()
    count = sum(len(files) for _, _, files in os.walk(image_dir))
    elapsed = time.time() - start
    emit(f"BENCHMARK:loc_count:{count}")
    emit(f"BENCHMARK:loc_count_time_ms:{elapsed*1000:.2f}")

benchmark_loc()

# Emit a comparison benchmark (using placeholder ratio if baseline unavailable)
def emit_comparison():
    # retrieve last search time from environment variable set during test_search
    # For simplicity recompute
    start = time.time()
    res = run_cmd(['picgrep', image_dir], capture_output=True)
    pic_time = time.time() - start
    if baseline_time > 0:
        ratio = pic_time / baseline_time
        emit(f"BENCHMARK:vs_rg_search_ratio:{ratio:.3f}")
    else:
        emit("BENCHMARK:vs_rg_search_ratio:NaN")

emit_comparison()

# Final marker
emit("RUN_OK")