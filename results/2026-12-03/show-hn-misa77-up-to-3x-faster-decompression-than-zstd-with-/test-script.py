import subprocess, sys, time, tracemalloc, os, hashlib, json, shutil, pathlib, textwrap

# Helper to print markers
def marker(line):
    print(line, flush=True)

def run_cmd(cmd, cwd=None, capture_output=False):
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            stdout=subprocess.PIPE if capture_output else None,
            stderr=subprocess.PIPE if capture_output else None,
            text=True,
            check=False,
        )
        return result
    except Exception as e:
        return e

def install_apk(pkg):
    res = run_cmd(['apk', 'add', '--no-cache', pkg])
    if isinstance(res, Exception) or res.returncode != 0:
        reason = getattr(res, 'stderr', str(res))
        marker(f'INSTALL_FAIL:{pkg}:{reason}')
        return False
    return True

def pip_install(pkg):
    res = run_cmd([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', pkg])
    if isinstance(res, Exception) or res.returncode != 0:
        reason = getattr(res, 'stderr', str(res))
        marker(f'INSTALL_FAIL:{pkg}:{reason}')
        return False
    return True

def git_clone(repo, dest):
    res = run_cmd(['git', 'clone', '--depth', '1', repo, dest])
    if isinstance(res, Exception) or res.returncode != 0:
        reason = getattr(res, 'stderr', str(res))
        marker(f'INSTALL_FAIL:{repo}:{reason}')
        return False
    return True

def measure_import(module_name):
    start = time.time()
    tracemalloc.start()
    try:
        __import__(module_name)
    except Exception as e:
        marker(f'TEST_FAIL:import_{module_name}:{e}')
        return None, None
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    duration = (time.time() - start) * 1000  # ms
    return duration, peak / 1024  # KB

def measure_cmd_time(cmd, cwd=None):
    start = time.time()
    res = run_cmd(cmd, cwd=cwd, capture_output=True)
    elapsed = (time.time() - start) * 1000  # ms
    return res, elapsed

def file_hash(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            chunk = f.read(8192)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()

# 1. Install system deps
if not install_apk('git'):
    sys.exit(1)

# 2. Install misa77 python package (fallback to source)
install_success = pip_install('misa77')
if not install_success:
    # fallback to source install
    src_dir = '/tmp/misa77_src'
    if git_clone('https://github.com/welcome-to-the-sunny-side/misa77.git', src_dir):
        install_success = pip_install('-e .')
        if not install_success:
            marker('TEST_SKIP:install_misa77:both pip and source install failed')
    else:
        marker('TEST_SKIP:install_misa77:git clone failed')

# Benchmark import
import_time, import_mem = measure_import('misa77')
if import_time is not None:
    marker(f'TEST_PASS:import_misa77')
    marker(f'BENCHMARK:import_time_ms:{import_time:.2f}')
    marker(f'BENCHMARK:import_mem_kb:{import_mem:.2f}')
else:
    marker('TEST_FAIL:import_misa77:Import error')

# Prepare test files
test_dir = pathlib.Path('/tmp/misa77_test')
test_dir.mkdir(parents=True, exist_ok=True)
bin_path = test_dir / 'test.bin'
out_path = test_dir / 'out.bin'
misa_path = test_dir / 'test.misa'
zstd_path = test_dir / 'test.zst'

# Create 1MiB synthetic data
with open(bin_path, 'wb') as f:
    f.write(os.urandom(1024 * 1024))

# 3. Compress with misa77 (CLI)
compress_res, compress_time = measure_cmd_time(['misa77', 'compress', str(bin_path), '-o', str(misa_path)])
if compress_res.returncode == 0:
    marker('TEST_PASS:compress_misa77')
    marker(f'BENCHMARK:compress_misa77_time_ms:{compress_time:.2f}')
else:
    marker(f'TEST_FAIL:compress_misa77:{compress_res.stderr}')

# 4. Decompress with misa77
decompress_res, decompress_time = measure_cmd_time(['misa77', 'decompress', str(misa_path), '-o', str(out_path)])
if decompress_res.returncode == 0:
    marker('TEST_PASS:decompress_misa77')
    marker(f'BENCHMARK:decompress_misa77_time_ms:{decompress_time:.2f}')
else:
    marker(f'TEST_FAIL:decompress_misa77:{decompress_res.stderr}')

# 5. Verify integrity
if out_path.exists() and file_hash(bin_path) == file_hash(out_path):
    marker('TEST_PASS:integrity_check')
else:
    marker('TEST_FAIL:integrity_check:output differs')

# 6. Baseline comparison with zstd
# install zstd CLI if not present
if not shutil.which('zstd'):
    if not install_apk('zstd'):
        marker('TEST_SKIP:zstd_install:cannot install zstd')
else:
    # compress with zstd
    zstd_compress_res, zstd_compress_time = measure_cmd_time(['zstd', '-c', str(bin_path), '-o', str(zstd_path)])
    if zstd_compress_res.returncode == 0:
        marker('TEST_PASS:compress_zstd')
        marker(f'BENCHMARK:compress_zstd_time_ms:{zstd_compress_time:.2f}')
        # compare ratios
        misa_size = misa_path.stat().st_size
        zstd_size = zstd_path.stat().st_size
        ratio = misa_size / zstd_size if zstd_size != 0 else float('inf')
        marker(f'BENCHMARK:vs_zstd_ratio:{ratio:.3f}')
    else:
        marker(f'TEST_FAIL:compress_zstd:{zstd_compress_res.stderr}')

# Additional benchmarks
marker(f'BENCHMARK:file_size_bytes:{bin_path.stat().st_size}')
marker(f'BENCHMARK:misa_compressed_bytes:{misa_path.stat().st_size if misa_path.exists() else 0}')
marker(f'BENCHMARK:zstd_compressed_bytes:{zstd_path.stat().st_size if zstd_path.exists() else 0}')

# Final marker
marker('RUN_OK')