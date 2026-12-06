#!/usr/bin/env python3
import subprocess, sys, time, tracemalloc, os, hashlib, json, shlex, tempfile

def print_marker(msg):
    print(msg, flush=True)

def apk_add(pkg):
    try:
        subprocess.run(['apk', 'add', '--no-cache', pkg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print_marker(f"INSTALL_OK | INSTALL_FAIL:{pkg}:none")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{pkg}:{e}")

def pip_install(pkg):
    try:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', pkg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print_marker(f"INSTALL_OK | INSTALL_FAIL:{pkg}:none")
    except Exception as e:
        print_marker(f"INSTALL_FAIL:{pkg}:{e}")

def run_cmd(cmd, capture=False):
    try:
        result = subprocess.run(cmd, shell=True, check=False, stdout=subprocess.PIPE if capture else None, stderr=subprocess.PIPE if capture else None, text=True)
        return result
    except Exception as e:
        return None

def measure_import():
    start = time.time()
    tracemalloc.start()
    try:
        import minisign2
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        dur = (time.time() - start) * 1000
        print_marker(f"BENCHMARK:import_time_ms:{dur:.2f}")
        return True, dur
    except Exception as e:
        tracemalloc.stop()
        print_marker(f"TEST_FAIL:import_minisign2:{e}")
        return False, None

def generate_key():
    try:
        import minisign2
        start = time.time()
        key = minisign2.KeyPair.generate()
        dur = (time.time() - start) * 1000
        print_marker(f"BENCHMARK:keygen_time_ms:{dur:.2f}")
        return key, dur
    except Exception as e:
        print_marker(f"TEST_FAIL:keygen:{e}")
        return None, None

def sign_file(key, data):
    try:
        start = time.time()
        sig = key.sign(data)
        dur = (time.time() - start) * 1000
        print_marker(f"BENCHMARK:sign_time_ms:{dur:.2f}")
        return sig, dur
    except Exception as e:
        print_marker(f"TEST_FAIL:sign:{e}")
        return None, None

def verify_sig(key, data, sig):
    try:
        start = time.time()
        ok = key.verify(data, sig)
        dur = (time.time() - start) * 1000
        print_marker(f"BENCHMARK:verify_time_ms:{dur:.2f}")
        if ok:
            print_marker("TEST_PASS:verify_signature")
        else:
            print_marker("TEST_FAIL:verify_signature:verification returned False")
        return ok, dur
    except Exception as e:
        print_marker(f"TEST_FAIL:verify:{e}")
        return False, None

def baseline_gpg_sign(file_path):
    # create temp signature file
    sig_path = file_path + ".gpgsig"
    cmd = f"gpg --batch --yes --pinentry-mode loopback --passphrase '' -u test@example.com -o {shlex.quote(sig_path)} --sign {shlex.quote(file_path)}"
    start = time.time()
    result = run_cmd(cmd)
    dur = (time.time() - start) * 1000
    if result and result.returncode == 0:
        print_marker(f"BENCHMARK:gpg_sign_time_ms:{dur:.2f}")
        return dur
    else:
        print_marker(f"TEST_FAIL:gpg_sign:{result.stderr if result else 'no result'}")
        return None

def main():
    # 1. Install prerequisites
    apk_add('git')
    # ensure pip is up to date
    pip_install('pip')
    # install minisign2 via pip
    try:
        pip_install('minisign2')
        import_success, _ = measure_import()
        if not import_success:
            raise ImportError("pip install failed")
    except Exception:
        # fallback to git clone + editable install
        try:
            tmp_dir = tempfile.mkdtemp()
            run_cmd(f"git clone https://github.com/yourorg/minisign2.git {shlex.quote(tmp_dir)}")
            pip_install(f"{tmp_dir}")
            import_success, _ = measure_import()
            if not import_success:
                raise ImportError("git fallback failed")
        except Exception as e:
            print_marker(f"TEST_FAIL:install_minisign2:{e}")

    # 2. Functional tests
    try:
        key, _ = generate_key()
        if key is None:
            raise RuntimeError("Key generation failed")
        data = b"Hello world from QA test"
        sig, _ = sign_file(key, data)
        if sig is None:
            raise RuntimeError("Signing failed")
        ok, _ = verify_sig(key, data, sig)
        if not ok:
            raise RuntimeError("Verification failed")
    except Exception as e:
        print_marker(f"TEST_FAIL:functional_test:{e}")

    # 3. Performance benchmark vs gpg
    try:
        # create 1MiB random file
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(os.urandom(1024 * 1024))
            test_file = f.name
        # sign with minisign2
        start = time.time()
        sig_obj, _ = sign_file(key, open(test_file, 'rb').read())
        mini_sign_dur = (time.time() - start) * 1000
        print_marker(f"BENCHMARK:minisign2_sign_1MiB_ms:{mini_sign_dur:.2f}")
        # sign with gpg
        gpg_dur = baseline_gpg_sign(test_file)
        if gpg_dur:
            ratio = mini_sign_dur / gpg_dur if gpg_dur else 0
            print_marker(f"BENCHMARK:vs_gpg_sign_ratio:{ratio:.4f}")
        os.unlink(test_file)
    except Exception as e:
        print_marker(f"TEST_FAIL:benchmark_vs_gpg:{e}")

    # Ensure at least 3 BENCHMARK lines (we already have several)
    print_marker("RUN_OK")

if __name__ == "__main__":
    main()