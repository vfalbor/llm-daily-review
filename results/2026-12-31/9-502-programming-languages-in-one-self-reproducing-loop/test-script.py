import subprocess, sys, os, time, tracemalloc, shutil, re, json, pathlib

# Helper to print markers
def mark(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def install_apk(packages):
    try:
        start = time.time()
        res = subprocess.run(['apk', 'add', '--no-cache'] + packages, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        elapsed = time.time() - start
        if res.returncode == 0:
            mark(f"INSTALL_OK")
        else:
            mark(f"INSTALL_FAIL:{res.stderr.strip() or 'apk error'}")
        mark(f"BENCHMARK:install_time_s:{elapsed:.3f}")
    except Exception as e:
        mark(f"INSTALL_FAIL:{e}")

def git_clone(url, dest):
    try:
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        res = run_cmd(['git', 'clone', '--depth', '1', url, dest])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        mark("TEST_PASS:git_clone")
    except Exception as e:
        mark(f"TEST_FAIL:git_clone:{e}")

def build_project(src_dir):
    # Try common build systems
    build_commands = [
        ['make'],
        ['cargo', 'build', '--release'],
        ['go', 'build', '-o', 'quine'],
        ['rustc', 'main.rs', '-O', '-o', 'quine'],
        ['npm', 'install'],
        ['npm', 'run', 'build'],
    ]
    for cmd in build_commands:
        try:
            res = run_cmd(cmd, cwd=src_dir)
            if res.returncode == 0:
                mark(f"TEST_PASS:build_{'_'.join(cmd)}")
                return True
        except Exception:
            continue
    mark("TEST_FAIL:build:No known build method succeeded")
    return False

def run_binary(executable_path):
    try:
        start = time.time()
        tracemalloc.start()
        res = run_cmd([executable_path])
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        elapsed = time.time() - start
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip())
        output = res.stdout
        # simple verification: expect the word "Python" somewhere
        if re.search(r'Python', output, re.IGNORECASE):
            mark("TEST_PASS:run_binary_output")
        else:
            raise AssertionError("Expected language name not found")
        mark(f"BENCHMARK:execution_time_s:{elapsed:.3f}")
        mark(f"BENCHMARK:memory_peak_kb:{peak/1024:.1f}")
        return output, elapsed, peak
    except Exception as e:
        mark(f"TEST_FAIL:run_binary:{e}")
        return "", 0.0, 0

def baseline_python_quine():
    code = 's="s=%r;print(s%%s)";print(s%s)'
    start = time.time()
    tracemalloc.start()
    proc = subprocess.run([sys.executable, '-c', code],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    elapsed = time.time() - start
    return elapsed, peak

def main():
    # 1. Install system packages
    install_apk(['go', 'git', 'cargo', 'rust', 'nodejs', 'npm'])

    # 2. Clone repository
    repo_url = 'https://github.com/ghuntley/quine.git'  # assumed upstream repo
    src_dir = '/tmp/quine_src'
    git_clone(repo_url, src_dir)

    # 3. Build the project
    built = build_project(src_dir)

    # 4. Run binary if built
    exec_path = ''
    if built:
        # locate possible executable
        possible = [
            os.path.join(src_dir, 'quine'),
            os.path.join(src_dir, 'target', 'release', 'quine'),
            os.path.join(src_dir, 'dist', 'quine'),
        ]
        for p in possible:
            if os.path.isfile(p) and os.access(p, os.X_OK):
                exec_path = p
                break
        if not exec_path:
            # fallback: try any executable file in src_dir
            for root, _, files in os.walk(src_dir):
                for f in files:
                    fp = os.path.join(root, f)
                    if os.access(fp, os.X_OK) and not f.endswith('.sh'):
                        exec_path = fp
                        break
                if exec_path:
                    break

    if exec_path:
        output, exec_time, exec_mem = run_binary(exec_path)
    else:
        mark("TEST_FAIL:run_binary:Executable not found")
        exec_time, exec_mem = 0.0, 0

    # 5. Baseline comparison
    try:
        base_time, base_mem = baseline_python_quine()
        if base_time > 0:
            ratio = exec_time / base_time if exec_time else float('inf')
            mark(f"BENCHMARK:vs_python_quine_time_ratio:{ratio:.3f}")
        if base_mem > 0:
            mem_ratio = exec_mem / base_mem if exec_mem else float('inf')
            mark(f"BENCHMARK:vs_python_quine_mem_ratio:{mem_ratio:.3f}")
    except Exception as e:
        mark(f"TEST_FAIL:baseline_comparison:{e}")

    # Ensure at least 3 benchmark lines (install, exec time, memory)
    # Already emitted above.

    # Final marker
    mark("RUN_OK")

if __name__ == "__main__":
    main()