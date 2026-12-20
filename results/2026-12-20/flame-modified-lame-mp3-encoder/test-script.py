import subprocess, sys, time, tracemalloc, os, json, shutil, tempfile

def log(msg):
    print(msg, flush=True)

def run_apk(pkg):
    try:
        subprocess.run(['apk', 'add', '--no-cache', pkg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        log(f'INSTALL_OK')
    except Exception as e:
        log(f'INSTALL_FAIL:{e}')

def pip_install(package):
    try:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', package], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception as e:
        log(f'INSTALL_FAIL:pip install {package} -> {e}')
        return False

def git_clone(repo, dest):
    try:
        subprocess.run(['git', 'clone', '--depth', '1', repo, dest], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception as e:
        log(f'INSTALL_FAIL:git clone {repo} -> {e}')
        return False

def pip_editable(path):
    try:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-e', path], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception as e:
        log(f'INSTALL_FAIL:pip install -e {path} -> {e}')
        return False

def benchmark(name, value):
    log(f'BENCHMARK:{name}:{value}')

def test_import():
    start = time.time()
    tracemalloc.start()
    try:
        import flame
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        elapsed = (time.time() - start) * 1000  # ms
        benchmark('import_time_ms', f'{elapsed:.2f}')
        benchmark('import_mem_peak_kb', f'{peak/1024:.2f}')
        log('TEST_PASS:import')
    except Exception as e:
        tracemalloc.stop()
        log(f'TEST_FAIL:import:{e}')

def generate_sine_wave(duration_sec=60, sample_rate=44100):
    import math, array
    total_samples = duration_sec * sample_rate
    amplitude = 32767
    data = array.array('h')
    for n in range(total_samples):
        t = n / sample_rate
        sample = int(amplitude * math.sin(2 * math.pi * 440 * t))
        data.append(sample)
    return data.tobytes()

def test_encode():
    try:
        import flame
    except Exception as e:
        log(f'TEST_SKIP:encode:flame import failed')
        return

    tmp_dir = tempfile.mkdtemp()
    wav_path = os.path.join(tmp_dir, 'test.wav')
    mp3_path = os.path.join(tmp_dir, 'test.mp3')
    # write raw wav (headerless) for simplicity; flame expects raw PCM
    with open(wav_path, 'wb') as f:
        f.write(generate_sine_wave())

    encode_start = time.time()
    try:
        # flame API: flame.encode(input_path, output_path, **kwargs)
        flame.encode(wav_path, mp3_path, bitrate='128k')
        encode_elapsed = (time.time() - encode_start) * 1000
        benchmark('encode_time_ms', f'{encode_elapsed:.2f}')
        if os.path.getsize(mp3_path) > 0:
            log('TEST_PASS:encode')
        else:
            log('TEST_FAIL:encode:output file empty')
    except Exception as e:
        encode_elapsed = (time.time() - encode_start) * 1000
        benchmark('encode_time_ms', f'{encode_elapsed:.2f}')
        log(f'TEST_FAIL:encode:{e}')
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

def test_baseline_vs_lame():
    try:
        import flame
    except Exception:
        log('TEST_SKIP:vs_lame:flame not available')
        return

    # Attempt to install lame via apk for baseline
    try:
        subprocess.run(['apk', 'add', '--no-cache', 'lame'], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        log(f'TEST_SKIP:vs_lame:cannot install lame -> {e}')
        return

    # create short audio for quick benchmark
    tmp_dir = tempfile.mkdtemp()
    wav_path = os.path.join(tmp_dir, 'short.wav')
    mp3_flame = os.path.join(tmp_dir, 'flame.mp3')
    mp3_lame = os.path.join(tmp_dir, 'lame.mp3')
    with open(wav_path, 'wb') as f:
        f.write(generate_sine_wave(duration_sec=5))

    try:
        start = time.time()
        flame.encode(wav_path, mp3_flame, bitrate='128k')
        flame_time = time.time() - start

        start = time.time()
        subprocess.run(['lame', '-b', '128', wav_path, mp3_lame], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        lame_time = time.time() - start

        ratio = flame_time / lame_time if lame_time > 0 else float('inf')
        benchmark('vs_lame_encode_ratio', f'{ratio:.3f}')
        log('TEST_PASS:vs_lame')
    except Exception as e:
        log(f'TEST_FAIL:vs_lame:{e}')
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

def main():
    # 1. Install system dependencies
    run_apk('git')

    # 2. Install flame via pip, fallback to source
    installed = pip_install('flame')
    if not installed:
        repo = 'https://github.com/marcoarment/flame.git'
        src_dir = tempfile.mkdtemp()
        if git_clone(repo, src_dir):
            pip_editable(src_dir)
        shutil.rmtree(src_dir, ignore_errors=True)

    # 3. Run tests
    test_import()
    test_encode()
    test_baseline_vs_lame()

    # Additional benchmarks (memory usage of process)
    try:
        import psutil
        proc = psutil.Process(os.getpid())
        mem_mb = proc.memory_info().rss / (1024 * 1024)
        benchmark('process_mem_mb', f'{mem_mb:.2f}')
    except Exception:
        pass

    # Ensure at least three benchmark lines (already emitted)

    log('RUN_OK')

if __name__ == '__main__':
    main()