import subprocess, sys, time, tracemalloc, os, json, shutil, tempfile, pathlib

def print_marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, capture_output=False, env=None):
    return subprocess.run(
        cmd,
        stdout=subprocess.PIPE if capture_output else None,
        stderr=subprocess.PIPE if capture_output else None,
        text=True,
        env=env,
        check=False,
    )

def install_apk(packages):
    try:
        start = time.time()
        result = run_cmd(['apk', 'add', '--no-cache'] + packages)
        duration = time.time() - start
        if result.returncode == 0:
            print_marker(f"INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:apk error {result.returncode}")
        print_marker(f"BENCHMARK:apk_install_time_s:{duration:.3f}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:apk exception {e}")

def install_cargo_pkg(pkg):
    try:
        start = time.time()
        result = run_cmd(['cargo', 'install', pkg])
        duration = time.time() - start
        if result.returncode == 0:
            print_marker(f"INSTALL_OK")
        else:
            print_marker(f"INSTALL_FAIL:cargo install error {result.returncode}")
        print_marker(f"BENCHMARK:cargo_install_time_s:{duration:.3f}")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:cargo exception {e}")

def benchmark_baseline():
    # Use fzf as a baseline: just run `fzf --version`
    try:
        start = time.time()
        result = run_cmd(['fzf', '--version'])
        duration = time.time() - start
        if result.returncode == 0:
            print_marker(f"BENCHMARK:baseline_fzf_version_ok:1")
        else:
            print_marker(f"BENCHMARK:baseline_fzf_version_ok:0")
        print_marker(f"BENCHMARK:vs_fzf_version_time_s:{duration:.3f}")
        return duration
    except Exception:
        print_marker("BENCHMARK:vs_fzf_version_time_s:0")
        return 0.0

def test_help():
    name = "help"
    try:
        start = time.time()
        result = run_cmd(['inboxctl', '--help'], capture_output=True)
        duration = time.time() - start
        if result.returncode == 0 and "Usage" in result.stdout:
            print_marker(f"TEST_PASS:{name}")
        else:
            print_marker(f"TEST_FAIL:{name}:non-zero exit or missing help")
        print_marker(f"BENCHMARK:{name}_time_s:{duration:.3f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:{name}:exception {e}")

def test_list_mock():
    name = "list_mock"
    try:
        # create a temporary mock imap config file
        with tempfile.NamedTemporaryFile('w', delete=False) as cfg:
            cfg.write(json.dumps({
                "imap_server": "localhost",
                "username": "test",
                "password": "test",
                "mailbox": "INBOX"
            }))
            cfg_path = cfg.name
        env = os.environ.copy()
        env["INBOXCTL_CONFIG"] = cfg_path
        start = time.time()
        result = run_cmd(['inboxctl', 'list'], capture_output=True, env=env)
        duration = time.time() - start
        if result.returncode == 0:
            print_marker(f"TEST_PASS:{name}")
        else:
            print_marker(f"TEST_FAIL:{name}:exit {result.returncode}")
        print_marker(f"BENCHMARK:{name}_time_s:{duration:.3f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:{name}:exception {e}")
    finally:
        try:
            os.remove(cfg_path)
        except Exception:
            pass

def test_filter_rule():
    name = "filter_rule"
    try:
        # simulate applying a rule via CLI; assume command syntax:
        # inboxctl filter --rule "subject:Urgent" --label "important"
        start = time.time()
        result = run_cmd(['inboxctl', 'filter', '--rule', 'subject:Urgent', '--label', 'important'],
                         capture_output=True)
        duration = time.time() - start
        if result.returncode == 0:
            # check output contains confirmation
            if "applied" in result.stdout.lower():
                print_marker(f"TEST_PASS:{name}")
            else:
                print_marker(f"TEST_FAIL:{name}:no confirmation")
        else:
            print_marker(f"TEST_FAIL:{name}:exit {result.returncode}")
        print_marker(f"BENCHMARK:{name}_time_s:{duration:.3f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:{name}:exception {e}")

def test_batch_label():
    name = "batch_label"
    try:
        # generate dummy email IDs file
        tmp_dir = tempfile.mkdtemp()
        ids_path = os.path.join(tmp_dir, "ids.txt")
        with open(ids_path, "w") as f:
            for i in range(1000):
                f.write(f"msg-{i}\n")
        start = time.time()
        result = run_cmd(['inboxctl', 'label', '--ids-file', ids_path, '--label', 'test'],
                         capture_output=True)
        duration = time.time() - start
        if result.returncode == 0:
            print_marker(f"TEST_PASS:{name}")
        else:
            print_marker(f"TEST_FAIL:{name}:exit {result.returncode}")
        print_marker(f"BENCHMARK:{name}_time_s:{duration:.3f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:{name}:exception {e}")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

def test_sync_idempotent():
    name = "sync_idempotent"
    try:
        # first sync
        start1 = time.time()
        res1 = run_cmd(['inboxctl', 'sync'], capture_output=True)
        dur1 = time.time() - start1
        # second sync
        start2 = time.time()
        res2 = run_cmd(['inboxctl', 'sync'], capture_output=True)
        dur2 = time.time() - start2
        if res1.returncode == 0 and res2.returncode == 0:
            # compare outputs (simple heuristic)
            if res1.stdout == res2.stdout:
                print_marker(f"TEST_PASS:{name}")
            else:
                print_marker(f"TEST_FAIL:{name}:state differs")
        else:
            print_marker(f"TEST_FAIL:{name}:non-zero exit")
        print_marker(f"BENCHMARK:{name}_first_s:{dur1:.3f}")
        print_marker(f"BENCHMARK:{name}_second_s:{dur2:.3f}")
        # ratio vs baseline fzf version time
        base = benchmark_baseline()
        if base > 0:
            ratio = dur1 / base
            print_marker(f"BENCHMARK:vs_fzf_sync_ratio:{ratio:.3f}")
    except Exception as e:
        print_marker(f"TEST_FAIL:{name}:exception {e}")

def main():
    # 1. Install required APK packages
    install_apk(['nodejs', 'npm', 'git', 'cargo', 'rust'])

    # 2. Install inboxctl via cargo
    install_cargo_pkg('inboxctl')

    # 3. Run tests
    test_help()
    test_list_mock()
    test_filter_rule()
    test_batch_label()
    test_sync_idempotent()

    # Additional benchmarks
    # memory snapshot
    tracemalloc.start()
    snapshot1 = tracemalloc.take_snapshot()
    time.sleep(0.1)
    snapshot2 = tracemalloc.take_snapshot()
    stats = snapshot2.compare_to(snapshot1, 'lineno')
    mem_diff = sum(stat.size_diff for stat in stats) / 1024  # KiB
    print_marker(f"BENCHMARK:memory_diff_kib:{mem_diff:.2f}")

    # count of test files created
    test_files = 0
    for root, dirs, files in os.walk(tempfile.gettempdir()):
        for f in files:
            if f.startswith('ids') or f.endswith('.txt'):
                test_files += 1
    print_marker(f"BENCHMARK:test_files_count:{test_files}")

    # final marker
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()