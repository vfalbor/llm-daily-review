#!/usr/bin/env python3
import subprocess, sys, time, tracemalloc, os, shutil, json, pathlib, textwrap, hashlib

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, **kwargs):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)

def apk_install(pkg):
    try:
        res = run_cmd(['apk', 'add', '--no-cache', pkg], check=False)
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:{res.stderr.strip() or 'apk error'}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")

def pip_install(pkg):
    try:
        res = run_cmd([sys.executable, '-m', 'pip', 'install', pkg], check=False)
        if res.returncode == 0:
            print_marker("INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:{res.stderr.strip() or 'pip error'}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{e}")

def measure_time(func, *args, **kwargs):
    start = time.time()
    result = func(*args, **kwargs)
    end = time.time()
    return result, end - start

def benchmark(name, value, fmt="{:.4f}"):
    print_marker(f"BENCHMARK:{name}:{fmt.format(value)}")

def main():
    # 1. System packages
    apk_install('git')

    # 2. Try pip install first
    import_success = False
    import_time = None
    try:
        (out, import_time) = measure_time(lambda: subprocess.run([sys.executable, '-c', 'import nethack'], check=True))
        import_success = True
        benchmark('import_time_ms', import_time*1000)
    except Exception as e:
        print_marker(f"TEST_FAIL:import_module:{e}")

    # 3. If pip install fails, fallback to git clone + editable install
    if not import_success:
        repo_url = "https://github.com/nethack/nethack.git"
        src_dir = pathlib.Path("/tmp/nethack_src")
        if src_dir.exists():
            shutil.rmtree(src_dir)
        try:
            clone_res = run_cmd(['git', 'clone', '--depth', '1', repo_url, str(src_dir)])
            if clone_res.returncode != 0:
                raise RuntimeError(clone_res.stderr)
            # attempt editable install
            install_res = run_cmd([sys.executable, '-m', 'pip', 'install', '-e', str(src_dir)], check=False)
            if install_res.returncode != 0:
                raise RuntimeError(install_res.stderr)
            # re‑measure import
            (out, import_time) = measure_time(lambda: subprocess.run([sys.executable, '-c', 'import nethack'], check=True))
            import_success = True
            benchmark('import_time_ms', import_time*1000)
            print_marker("TEST_PASS:editable_install")
        except Exception as e:
            print_marker(f"TEST_FAIL:clone_or_editable_install:{e}")

    # 4. Build from source using autotools (if source present)
    build_time = None
    binary_path = None
    src_dir = pathlib.Path("/tmp/nethack_src")
    if src_dir.is_dir():
        try:
            def build():
                # configure
                cfg = run_cmd(['sh', 'autoconf'], cwd=str(src_dir))
                if cfg.returncode != 0:
                    raise RuntimeError('autoconf failed')
                cfg = run_cmd(['sh', 'configure'], cwd=str(src_dir))
                if cfg.returncode != 0:
                    raise RuntimeError('configure failed')
                # make
                make = run_cmd(['make', '-j2'], cwd=str(src_dir))
                if make.returncode != 0:
                    raise RuntimeError('make failed')
                return True
            (_, build_time) = measure_time(build)
            benchmark('build_time_s', build_time)
            # locate binary
            possible = src_dir / "nethack"
            if possible.is_file():
                binary_path = possible
            else:
                # search
                for p in src_dir.rglob('nethack'):
                    if p.is_file() and os.access(p, os.X_OK):
                        binary_path = p
                        break
            if binary_path:
                size = binary_path.stat().st_size
                benchmark('binary_size_bytes', size, fmt="{:.0f}")
                print_marker("TEST_PASS:build_executable")
            else:
                raise RuntimeError('binary not found after build')
        except Exception as e:
            print_marker(f"TEST_FAIL:build_executable:{e}")

    # 5. Run ./nethack -h
    if binary_path and binary_path.is_file():
        try:
            (out, run_time) = measure_time(lambda: run_cmd([str(binary_path), '-h']))
            if out.returncode == 0:
                print_marker("TEST_PASS:help_flag")
                benchmark('help_flag_latency_ms', run_time*1000)
            else:
                raise RuntimeError(out.stderr)
        except Exception as e:
            print_marker(f"TEST_FAIL:help_flag:{e}")

    # 6. Simple playthrough (automated via input pipe)
    if binary_path and binary_path.is_file():
        try:
            # Feed 5 newline commands (e.g., 's' for stay) to simulate turns
            cmds = b'\n'*5
            start = time.time()
            proc = subprocess.Popen([str(binary_path), '-n', '-D', 'test'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            stdout, stderr = proc.communicate(input=cmds, timeout=30)
            duration = time.time() - start
            if proc.returncode == 0:
                # rudimentary check: ensure output contains turn count or similar
                if b'Turn' in stdout or b'You' in stdout:
                    print_marker("TEST_PASS:simple_playthrough")
                else:
                    print_marker("TEST_FAIL:simple_playthrough:output validation failed")
                benchmark('playthrough_latency_ms', duration*1000)
            else:
                raise RuntimeError(stderr.decode())
        except Exception as e:
            print_marker(f"TEST_FAIL:simple_playthrough:{e}")

    # 7. Baseline comparison against Rogue (assume rogue installed via apk)
    try:
        # install rogue for comparison
        apk_install('rogue')
        rogue_bin = shutil.which('rogue')
        if rogue_bin:
            # measure import-like time: just start and exit
            (out, rogue_time) = measure_time(lambda: run_cmd([rogue_bin, '-h']))
            benchmark('vs_rogue_help_latency_ms', rogue_time*1000)
        else:
            raise RuntimeError('rogue binary not found')
    except Exception as e:
        print_marker(f"TEST_FAIL:baseline_rogue:{e}")

    # Ensure at least three benchmark lines (already emitted many)
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()