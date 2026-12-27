#!/usr/bin/env python3
import subprocess, sys, time, tracemalloc, os, shutil, json, math, pathlib

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def install_apk(pkg):
    try:
        start = time.time()
        res = subprocess.run(['apk', 'add', '--no-cache', pkg], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        elapsed = time.time() - start
        if res.returncode == 0:
            print_marker(f"INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:{pkg} {res.stderr.strip()}")
        return elapsed
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{pkg} {e}")
        return None

def pip_install(pkg):
    try:
        start = time.time()
        res = subprocess.run([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', pkg],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        elapsed = time.time() - start
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:pip {pkg} {res.stderr.strip()}")
        return elapsed
    except Exception as e:
        print_marker(f"INSTALL_FAIL:pip {pkg} {e}")
        return None

def clone_repo(url, dest):
    try:
        start = time.time()
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        res = run_cmd(['git', 'clone', '--depth', '1', url, dest])
        elapsed = time.time() - start
        if res.returncode == 0:
            print_marker("INSTALL_OK")
            return elapsed
        else:
            print_marker(f"INSTALL_FAIL:git clone {res.stderr.strip()}")
            return None
    except Exception as e:
        print_marker(f"INSTALL_FAIL:git clone {e}")
        return None

def measure_import(module_name):
    try:
        tracemalloc.start()
        start = time.time()
        __import__(module_name)
        import_time = (time.time() - start) * 1000  # ms
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print_marker(f"BENCHMARK:import_time_ms:{import_time:.2f}")
        print_marker(f"BENCHMARK:import_mem_peak_kb:{peak/1024:.2f}")
        return import_time
    except Exception as e:
        print_marker(f"TEST_FAIL:import_{module_name}:{e}")
        return None

def write_small_proof(path):
    proof = """def foo (n : Nat) : Nat := n
#eval foo 3
"""
    with open(path, 'w') as f:
        f.write(proof)

def run_doppio(doppio_cmd, file_path):
    try:
        start = time.time()
        res = run_cmd([doppio_cmd, file_path])
        elapsed = time.time() - start
        if res.returncode == 0:
            print_marker("TEST_PASS:doppio_run")
        else:
            print_marker(f"TEST_FAIL:doppio_run:{res.stderr.strip()}")
        print_marker(f"BENCHMARK:doppio_time_s:{elapsed:.3f}")
        return elapsed
    except Exception as e:
        print_marker(f"TEST_FAIL:doppio_run:{e}")
        return None

def run_lean(lean_cmd, file_path):
    try:
        start = time.time()
        res = run_cmd([lean_cmd, file_path])
        elapsed = time.time() - start
        if res.returncode == 0:
            print_marker("TEST_PASS:lean_run")
        else:
            print_marker(f"TEST_FAIL:lean_run:{res.stderr.strip()}")
        print_marker(f"BENCHMARK:lean_time_s:{elapsed:.3f}")
        return elapsed
    except Exception as e:
        print_marker(f"TEST_FAIL:lean_run:{e}")
        return None

def main():
    # 1. Install system packages
    apk_time = install_apk('git')
    if apk_time is not None:
        print_marker(f"BENCHMARK:apk_git_time_s:{apk_time:.3f}")

    # 2. Try pip install
    pip_time = pip_install('doppio')
    if pip_time is not None:
        print_marker(f"BENCHMARK:pip_install_time_s:{pip_time:.3f}")

    # 3. Fallback to git clone + editable install if pip failed
    repo_url = 'https://github.com/leanprover/doppio.git'
    repo_dir = '/tmp/doppio_src'
    if pip_time is None:
        clone_time = clone_repo(repo_url, repo_dir)
        if clone_time is not None:
            print_marker(f"BENCHMARK:clone_time_s:{clone_time:.3f}")
            # attempt editable install
            edit_time = pip_install('-e ' + repo_dir)
            if edit_time is not None:
                print_marker(f"BENCHMARK:editable_install_time_s:{edit_time:.3f}")

    # 4. Measure import time (module name may be 'doppio')
    import_time = measure_import('doppio')
    
    # 5. Prepare a small Lean file
    proof_path = '/tmp/small_test.lean'
    write_small_proof(proof_path)

    # 6. Run Doppio on the proof
    doppio_cmd = shutil.which('doppio') or 'doppio'  # assume in PATH after install
    doppio_time = run_doppio(doppio_cmd, proof_path)

    # 7. Run standard Lean 4 checker for comparison
    lean_cmd = shutil.which('lean') or 'lean'
    lean_time = run_lean(lean_cmd, proof_path)

    # 8. Benchmark comparison
    if doppio_time is not None and lean_time is not None and lean_time > 0:
        ratio = doppio_time / lean_time
        print_marker(f"BENCHMARK:vs_lean_time_ratio:{ratio:.3f}")

    # 9. Verify bytecode validity (placeholder: just check existence of compiled file)
    try:
        # Assume doppio can compile to .bc file with --compile flag
        compiled_path = proof_path + '.bc'
        compile_start = time.time()
        res = run_cmd([doppio_cmd, '--compile', proof_path])
        compile_elapsed = time.time() - compile_start
        if res.returncode == 0 and os.path.isfile(compiled_path):
            print_marker("TEST_PASS:bytecode_generated")
            print_marker(f"BENCHMARK:compile_time_s:{compile_elapsed:.3f}")
        else:
            print_marker(f"TEST_FAIL:bytecode_generated:{res.stderr.strip()}")
    except Exception as e:
        print_marker(f"TEST_FAIL:bytecode_generated:{e}")

    # 10. Additional generic benchmarks
    try:
        file_count = len(list(pathlib.Path('/tmp').glob('*.lean')))
        print_marker(f"BENCHMARK:test_files_count:{file_count}")
    except Exception as e:
        print_marker(f"TEST_FAIL:test_files_count:{e}")

    # Final marker
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()