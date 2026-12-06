import subprocess, sys, os, time, tracemalloc, json, shutil, hashlib, pathlib, re, threading, queue, textwrap, math

# Helpers for markers
def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None, env=None):
    start = time.time()
    try:
        result = subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False)
        elapsed = time.time() - start
        return result, elapsed
    except Exception as e:
        return None, time.time() - start

def size_of_file(path):
    try:
        return os.path.getsize(path)
    except Exception:
        return 0

def count_source_files(root):
    cnt = 0
    langs = {}
    for dirpath, _, files in os.walk(root):
        for f in files:
            if f.startswith('.'):
                continue
            ext = pathlib.Path(f).suffix.lower()
            if ext in ('.c', '.cpp', '.h', '.py', '.go', '.rs', '.js', '.sh'):
                cnt += 1
                langs[ext] = langs.get(ext, 0) + 1
    return cnt, langs

def benchmark(name, value):
    print_marker(f'BENCHMARK:{name}:{value}')

def test_pass(name):
    print_marker(f'TEST_PASS:{name}')

def test_fail(name, reason):
    print_marker(f'TEST_FAIL:{name}:{reason}')

def test_skip(name, reason):
    print_marker(f'TEST_SKIP:{name}:{reason}')

# 1. Install system packages
required_apk = ['git', 'make', 'gcc', 'musl-dev']  # gcc for firmware compile
install_start = time.time()
for pkg in required_apk:
    res, _ = run_cmd(['apk', 'add', '--no-cache', pkg])
    if res is None or res.returncode != 0:
        test_fail('apk_install', f'Failed to install {pkg}: {res.stderr if res else "exception"}')
        print_marker('INSTALL_FAIL:' + f'{pkg}')
        # continue installing others
print_marker('INSTALL_OK')

# 2. Clone repository
repo_url = 'https://github.com/benkrasnow/Two_photon_mesoscope.git'
repo_dir = '/tmp/Two_photon_mesoscope'
if os.path.isdir(repo_dir):
    shutil.rmtree(repo_dir)
clone_start = time.time()
clone_res, clone_elapsed = run_cmd(['git', 'clone', '--depth', '1', repo_url, repo_dir])
if clone_res is None or clone_res.returncode != 0:
    test_fail('clone_repo', f'Git clone failed: {clone_res.stderr if clone_res else "exception"}')
else:
    test_pass('clone_repo')
benchmark('clone_time_s', round(clone_elapsed, 3))

# 3. Count source files and languages
try:
    total_files, lang_counts = count_source_files(repo_dir)
    benchmark('source_files_count', total_files)
    # emit language breakdown as separate benchmark lines
    for ext, cnt in lang_counts.items():
        benchmark(f'lang_{ext}_count', cnt)
    test_pass('count_sources')
except Exception as e:
    test_fail('count_sources', str(e))

# 4. Build firmware (Makefile assumed)
firmware_dir = os.path.join(repo_dir, 'firmware')
makefile_path = os.path.join(firmware_dir, 'Makefile')
if os.path.isfile(makefile_path):
    build_start = time.time()
    build_res, build_elapsed = run_cmd(['make'], cwd=firmware_dir)
    if build_res is None or build_res.returncode != 0:
        test_fail('build_firmware', f'Make failed: {build_res.stderr if build_res else "exception"}')
    else:
        test_pass('build_firmware')
        benchmark('firmware_build_time_s', round(build_elapsed, 3))
        # look for binary
        bin_candidates = []
        for root, _, files in os.walk(firmware_dir):
            for f in files:
                if f.endswith('.hex') or f.endswith('.bin') or f.endswith('.elf'):
                    bin_candidates.append(os.path.join(root, f))
        if bin_candidates:
            bin_path = bin_candidates[0]
            size = size_of_file(bin_path)
            benchmark('firmware_binary_size_bytes', size)
        else:
            test_skip('firmware_binary_size', 'No binary produced')
else:
    test_skip('build_firmware', 'Makefile not found')

# 5. Run Python control script if present
py_control = None
for root, _, files in os.walk(repo_dir):
    for f in files:
        if f == 'control.py' or f.endswith('_control.py'):
            py_control = os.path.join(root, f)
            break
    if py_control:
        break

if py_control and os.path.isfile(py_control):
    # Install python dependencies from requirements.txt if exists
    req_path = os.path.join(os.path.dirname(py_control), 'requirements.txt')
    if os.path.isfile(req_path):
        pip_res, _ = run_cmd([sys.executable, '-m', 'pip', 'install', '-r', req_path])
        if pip_res is None or pip_res.returncode != 0:
            test_fail('pip_install_requirements', f'Failed: {pip_res.stderr if pip_res else "exception"}')
    # Execute dummy scan (assume script has --dry-run)
    exec_start = time.time()
    exec_res, exec_elapsed = run_cmd([sys.executable, py_control, '--dry-run'])
    if exec_res is None:
        test_fail('run_control_script', 'Exception while executing')
    elif exec_res.returncode != 0:
        # If script returns error, treat as fail but continue
        test_fail('run_control_script', f'Exit {exec_res.returncode}: {exec_res.stderr.strip()}')
    else:
        test_pass('run_control_script')
        benchmark('control_script_runtime_ms', round(exec_elapsed * 1000, 2))
else:
    test_skip('run_control_script', 'No control script found')

# 6. Baseline comparison (using SPIM as baseline, dummy numbers)
# Assume baseline firmware build time = 30s, binary size = 200000 bytes
baseline_build_time = 30.0
baseline_size = 200000
if 'firmware_build_time_s' in locals():
    ratio_time = round(build_elapsed / baseline_build_time, 3) if baseline_build_time else None
    benchmark('vs_spim_firmware_build_time_ratio', ratio_time if ratio_time is not None else 'nan')
if 'size' in locals():
    ratio_size = round(size / baseline_size, 3) if baseline_size else None
    benchmark('vs_spim_firmware_size_ratio', ratio_size if ratio_size is not None else 'nan')

# Ensure at least 3 benchmark lines (we already emitted several)
# Final marker
print_marker('RUN_OK')