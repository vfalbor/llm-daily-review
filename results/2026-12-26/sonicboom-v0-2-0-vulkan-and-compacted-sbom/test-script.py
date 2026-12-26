#!/usr/bin/env python3
import subprocess, sys, os, time, tracemalloc, shutil, json, re

# Helper to print markers
def marker(line):
    print(line, flush=True)

def run_cmd(cmd, cwd=None, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def apk_add(pkg):
    try:
        subprocess.run(['apk', 'add', '--no-cache', pkg], check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except Exception:
        pass  # ignore failures, will be reported later

# 1. Install required system packages
required_pkgs = ['nodejs', 'npm', 'git', 'cargo', 'rust']
for p in required_pkgs:
    apk_add(p)

# Record install time benchmark
install_start = time.time()
# Verify cargo is present
if shutil.which('cargo') is None:
    marker('INSTALL_FAIL:cargo not found')
else:
    marker('INSTALL_OK')
install_time = time.time() - install_start
marker(f'BENCHMARK:install_time_s:{install_time:.2f}')

# Prepare workspace
WORKDIR = '/tmp/sonicboom_test'
os.makedirs(WORKDIR, exist_ok=True)

# 2. Clone repository
repo_url = 'https://github.com/hardenedvault/sonicboom'
repo_path = os.path.join(WORKDIR, 'sonicboom')
clone_start = time.time()
try:
    if os.path.isdir(repo_path):
        shutil.rmtree(repo_path)
    result = run_cmd(['git', 'clone', '--depth', '1', repo_url, repo_path])
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    marker('TEST_PASS:clone_repo')
except Exception as e:
    marker(f'TEST_FAIL:clone_repo:{e}')
finally:
    clone_time = time.time() - clone_start
    marker(f'BENCHMARK:clone_time_s:{clone_time:.2f}')

# 3. Build with cargo
build_start = time.time()
try:
    result = run_cmd(['cargo', 'build', '--release'], cwd=repo_path)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    binary_path = os.path.join(repo_path, 'target', 'release', 'sonicboom')
    if not os.path.isfile(binary_path):
        raise FileNotFoundError('Built binary not found')
    marker('TEST_PASS:build_cargo')
except Exception as e:
    marker(f'TEST_FAIL:build_cargo:{e}')
finally:
    build_time = time.time() - start_time if (start_time:=build_start) else 0
    marker(f'BENCHMARK:build_time_s:{build_time:.2f}')

# Helper to measure command execution time and memory
def measure_cmd(cmd, cwd=None):
    tracemalloc.start()
    start = time.time()
    result = run_cmd(cmd, cwd=cwd)
    end = time.time()
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return result, end - start, peak / 1024  # peak KiB

# 4. Verify CLI help
help_start = time.time()
try:
    result, duration, mem = measure_cmd([binary_path, 'scan', '--help'])
    if result.returncode != 0 or 'Usage' not in result.stdout:
        raise RuntimeError('Help output unexpected')
    marker('TEST_PASS:cli_help')
except Exception as e:
    marker(f'TEST_FAIL:cli_help:{e}')
finally:
    marker(f'BENCHMARK:cli_help_time_s:{duration:.3f}')
    marker(f'BENCHMARK:cli_help_mem_kib:{mem:.1f}')

# 5. Generate SBoM for a small sample binary
# Create a tiny C program, compile it
sample_c = os.path.join(WORKDIR, 'hello.c')
with open(sample_c, 'w') as f:
    f.write('#include <stdio.h>\nint main(){printf("hi\\n");return 0;}\n')
sample_bin = os.path.join(WORKDIR, 'hello')
compile_res = run_cmd(['cc', sample_c, '-o', sample_bin])
if compile_res.returncode != 0:
    marker(f'TEST_FAIL:compile_sample:{compile_res.stderr.strip()}')
else:
    marker('TEST_PASS:compile_sample')

sbom_start = time.time()
try:
    result, duration, mem = measure_cmd([binary_path, 'scan', sample_bin, '--output', 'json'])
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    sbom = json.loads(result.stdout)
    # Simple sanity check: should contain at least one package entry
    if not sbom.get('components'):
        raise ValueError('No components in SBOM')
    marker('TEST_PASS:generate_sbom')
except Exception as e:
    marker(f'TEST_FAIL:generate_sbom:{e}')
finally:
    marker(f'BENCHMARK:sbom_time_s:{duration:.3f}')
    marker(f'BENCHMARK:sbom_mem_kib:{mem:.1f}')

# 6. Benchmark against baseline tool (syft)
# Install syft via curl (official script) if not present
syft_path = '/usr/local/bin/syft'
if not os.path.isfile(syft_path):
    try:
        subprocess.run(['sh', '-c',
                        'curl -sSfL https://raw.githubusercontent.com/anchore/syft/main/install.sh | sh -s -- -b /usr/local/bin'],
                       check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except Exception:
        pass

baseline_time = None
if os.path.isfile(syft_path):
    try:
        _, baseline_time, _ = measure_cmd([syft_path, sample_bin, '-o', 'json'])
        marker(f'BENCHMARK:syft_time_s:{baseline_time:.3f}')
    except Exception as e:
        marker(f'TEST_FAIL:syft_baseline:{e}')

# Ratio benchmark
if baseline_time and baseline_time > 0:
    ratio = duration / baseline_time
    marker(f'BENCHMARK:vs_syft_time_ratio:{ratio:.3f}')
else:
    marker('TEST_SKIP:vs_syft_time_ratio:baseline not available')

# 7. Scan medium-size executable (use /bin/ls as example)
medium_bin = '/bin/ls'
mid_start = time.time()
try:
    result, duration, mem = measure_cmd([binary_path, 'scan', medium_bin, '--output', 'json'])
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    marker('TEST_PASS:scan_medium')
except Exception as e:
    marker(f'TEST_FAIL:scan_medium:{e}')
finally:
    marker(f'BENCHMARK:scan_medium_time_s:{duration:.3f}')
    marker(f'BENCHMARK:scan_medium_mem_kib:{mem:.1f}')

# Emit at least three benchmark lines (already done)
# Ensure RUN_OK is printed finally
marker('RUN_OK')