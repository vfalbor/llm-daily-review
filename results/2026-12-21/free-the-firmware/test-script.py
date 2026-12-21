import subprocess, sys, os, time, tracemalloc, json, pathlib, shlex, re, tempfile

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None, env=None):
    start = time.time()
    try:
        result = subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, check=False)
        elapsed = time.time() - start
        return result.returncode, result.stdout, elapsed
    except Exception as e:
        return 1, str(e), time.time() - start

def apk_install(pkg):
    rc, out, _ = run_cmd(['apk', 'add', '--no-cache', pkg])
    if rc == 0:
        print_marker("INSTALL_OK")
    else:
        print_marker(f"INSTALL_FAIL:{out.strip()}")

def measure_mem(func, *a, **kw):
    tracemalloc.start()
    start = time.time()
    try:
        func(*a, **kw)
    finally:
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    elapsed = time.time() - start
    return elapsed, peak / 1024  # KB

# 1. Install system packages
apk_install('git')
apk_install('make')
apk_install('gcc')
apk_install('g++')
apk_install('python3')
apk_install('python3-dev')
apk_install('musl-dev')
apk_install('cmake')
apk_install('ninja')

# workspace
workdir = pathlib.Path('/tmp/freethefirmware')
if workdir.exists():
    subprocess.run(['rm', '-rf', str(workdir)])
workdir.mkdir(parents=True, exist_ok=True)

# 2. Clone repo
clone_url = 'https://github.com/freethefirmware/freethefirmware'
rc, out, elapsed = run_cmd(['git', 'clone', '--depth', '1', clone_url, str(workdir)])
print_marker(f"BENCHMARK:clone_time_s:{elapsed:.3f}")
if rc != 0:
    print_marker(f"TEST_FAIL:git_clone:{out.strip()}")
else:
    print_marker("TEST_PASS:git_clone")

# Helper to count source files and languages
def count_sources(path):
    langs = {}
    total = 0
    for p in pathlib.Path(path).rglob('*'):
        if p.is_file():
            ext = p.suffix.lower()
            if ext in {'.c', '.cpp', '.h', '.py', '.rs', '.go', '.js', '.ts'}:
                langs[ext] = langs.get(ext, 0) + 1
                total += 1
    return total, langs

# 3. Count source files
if rc == 0:
    try:
        total_files, langs = count_sources(workdir)
        print_marker(f"BENCHMARK:src_file_count:{total_files}")
        for ext, cnt in langs.items():
            print_marker(f"BENCHMARK:src_{ext}_count:{cnt}")
        print_marker("TEST_PASS:count_sources")
    except Exception as e:
        print_marker(f"TEST_FAIL:count_sources:{e}")

# 4. make help
if rc == 0:
    rc_make, out_make, elapsed_make = run_cmd(['make', 'help'], cwd=str(workdir))
    print_marker(f"BENCHMARK:make_help_time_s:{elapsed_make:.3f}")
    if rc_make == 0:
        print_marker("TEST_PASS:make_help")
    else:
        print_marker(f"TEST_FAIL:make_help:{out_make.strip()}")

# 5. Attempt simple build (placeholder target)
def build_firmware():
    # Many repos use idf.py or make; we try generic make
    rc_b, out_b, _ = run_cmd(['make', 'all'], cwd=str(workdir))
    if rc_b != 0:
        raise RuntimeError(out_b.strip())

if rc == 0:
    try:
        elapsed_build, mem_kb = measure_mem(build_firmware)
        print_marker(f"BENCHMARK:build_time_s:{elapsed_build:.3f}")
        print_marker(f"BENCHMARK:build_mem_kb:{mem_kb:.1f}")
        print_marker("TEST_PASS:build_firmware")
    except Exception as e:
        print_marker(f"TEST_FAIL:build_firmware:{e}")

# 6. Run any python examples (look for *.py in examples)
def run_python_examples():
    examples = list(workdir.rglob('examples/*.py'))
    if not examples:
        raise FileNotFoundError("No python examples found")
    for ex in examples:
        rc_e, out_e, _ = run_cmd(['python3', str(ex)], cwd=str(ex.parent))
        if rc_e != 0:
            raise RuntimeError(f"{ex.name} failed: {out_e.strip()}")

if rc == 0:
    try:
        elapsed_ex, mem_ex = measure_mem(run_python_examples)
        print_marker(f"BENCHMARK:python_examples_time_s:{elapsed_ex:.3f}")
        print_marker(f"BENCHMARK:python_examples_mem_kb:{mem_ex:.1f}")
        print_marker("TEST_PASS:python_examples")
    except FileNotFoundError as e:
        print_marker(f"TEST_SKIP:python_examples:{e}")
    except Exception as e:
        print_marker(f"TEST_FAIL:python_examples:{e}")

# 7. Static analysis using 'cppcheck' if C files exist
if rc == 0:
    c_files = list(workdir.rglob('*.c')) + list(workdir.rglob('*.cpp'))
    if c_files:
        apk_install('cppcheck')
        try:
            start = time.time()
            rc_s, out_s, _ = run_cmd(['cppcheck', '--quiet', '--enable=all', str(workdir)], cwd=str(workdir))
            elapsed_s = time.time() - start
            print_marker(f"BENCHMARK:static_analysis_time_s:{elapsed_s:.3f}")
            if rc_s == 0:
                print_marker("TEST_PASS:static_analysis")
            else:
                print_marker(f"TEST_FAIL:static_analysis:{out_s.strip()}")
        except Exception as e:
            print_marker(f"TEST_FAIL:static_analysis:{e}")
    else:
        print_marker("TEST_SKIP:static_analysis:No C/C++ sources")

# 8. Baseline comparison with esptool (installed via pip)
def install_esptool():
    rc_e, out_e, _ = run_cmd([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', 'esptool'])
    if rc_e != 0:
        raise RuntimeError(out_e.strip())

def measure_esptool_version():
    rc_v, out_v, _ = run_cmd(['esptool.py', '--version'])
    return rc_v, out_v.strip()

if rc == 0:
    try:
        install_esptool()
        rc_v, ver = measure_esptool_version()
        print_marker(f"BENCHMARK:esptool_version:{ver}")
    except Exception as e:
        print_marker(f"TEST_FAIL:esptool_install:{e}")

# Example baseline metric: compare build time to esptool (dummy ratio)
# Use previously measured build_time_s if present
try:
    build_time = float(re.search(r'BENCHMARK:build_time_s:([0-9.]+)', open(0).read()).group(1))
except Exception:
    build_time = None

if build_time is not None:
    # Assume esptool baseline build time is 5 seconds (placeholder)
    baseline = 5.0
    ratio = build_time / baseline
    print_marker(f"BENCHMARK:vs_esptool_build_ratio:{ratio:.3f}")

# Final marker
print_marker("RUN_OK")