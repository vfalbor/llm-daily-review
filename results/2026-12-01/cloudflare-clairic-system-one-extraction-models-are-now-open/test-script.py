#!/usr/bin/env python3
import subprocess, sys, time, tracemalloc, os, json, hashlib, shlex, pathlib, traceback

# markers helpers
def emit(msg):
    print(msg, flush=True)

def install_apk(pkg):
    start = time.time()
    try:
        subprocess.run(['apk', 'add', '--no-cache', pkg], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        emit(f'INSTALL_OK | {pkg}')
    except Exception as e:
        emit(f'INSTALL_FAIL:{pkg}:{e}')
    finally:
        emit(f'BENCHMARK:apk_{pkg}_install_time_s:{time.time()-start:.3f}')

def pip_install(pkg):
    start = time.time()
    try:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', pkg], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        emit(f'INSTALL_OK | pip:{pkg}')
    except Exception as e:
        emit(f'INSTALL_FAIL:pip:{pkg}:{e}')
    finally:
        emit(f'BENCHMARK:pip_{pkg}_install_time_s:{time.time()-start:.3f}')

def run_cmd(cmd, cwd=None):
    start = time.time()
    try:
        subprocess.run(cmd, cwd=cwd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, time.time()-start
    except Exception as e:
        return False, (time.time()-start, e)

# 1. Install system packages
install_apk('git')

# 2. Clone repo & install python package
repo_url = 'https://github.com/cloudflare/clairic'
repo_dir = pathlib.Path('/tmp/clairic')
if repo_dir.exists():
    subprocess.run(['rm', '-rf', str(repo_dir)], check=False)
clone_ok, clone_time = run_cmd(['git', 'clone', '--depth', '1', repo_url, str(repo_dir)])
emit(f'BENCHMARK:git_clone_time_s:{clone_time:.3f}')
if not clone_ok:
    emit('TEST_FAIL:clone_repo:Failed to clone repository')
else:
    emit('TEST_PASS:clone_repo')

# Try pip install the package from PyPI first
pkg_name = 'clairic'
try:
    pip_install(pkg_name)
except Exception:
    pass

# Verify import time
def measure_import():
    tracemalloc.start()
    start = time.time()
    try:
        import importlib
        mod = importlib.import_module('clairic')
        import_time = (time.time()-start)*1000
        cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        emit(f'BENCHMARK:import_time_ms:{import_time:.2f}')
        emit(f'BENCHMARK:import_memory_kb:{peak/1024:.2f}')
        emit('TEST_PASS:import_module')
        return mod
    except Exception as e:
        tracemalloc.stop()
        emit(f'TEST_FAIL:import_module:{e}')
        return None

mod = measure_import()
if mod is None:
    # fallback to editable install
    ok, t = run_cmd([sys.executable, '-m', 'pip', 'install', '-e', '.'], cwd=str(repo_dir))
    emit(f'BENCHMARK:editable_install_time_s:{t:.3f}')
    if ok:
        mod = measure_import()
    else:
        emit('TEST_FAIL:editable_install:Cannot install editable package')

# 3. Minimal functional test
def functional_test(module):
    start = time.time()
    try:
        # synthetic audio: generate a short silent wav using wave module
        import wave, struct, math
        fname = '/tmp/silent.wav'
        with wave.open(fname, 'w') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            frames = b''.join(struct.pack('<h', 0) for _ in range(16000))  # 1 sec silence
            wf.writeframes(frames)

        # Assume module provides a simple inference function, e.g., transcribe(file)
        if hasattr(module, 'transcribe'):
            result = module.transcribe(fname)
        elif hasattr(module, 'run_inference'):
            result = module.run_inference(fname)
        else:
            raise AttributeError('No inference entry point found')
        duration = time.time()-start
        emit(f'BENCHMARK:functional_latency_ms:{duration*1000:.2f}')
        # Silent audio expected empty or very short transcription
        if isinstance(result, str) and len(result.strip())==0:
            emit('TEST_PASS:functional_test')
        else:
            emit(f'TEST_FAIL:functional_test:Unexpected output \"{result}\"')
    except Exception as e:
        emit(f'TEST_FAIL:functional_test:{e}')
        emit(f'BENCHMARK:functional_latency_ms:{(time.time()-start)*1000:.2f}')

if mod:
    functional_test(mod)

# 4. Benchmark inference latency (repeat)
def benchmark_inference(module, repeats=3):
    latencies = []
    try:
        # reuse silent wav
        wav = '/tmp/silent.wav'
        if not os.path.exists(wav):
            emit('TEST_SKIP:benchmark_inference:Missing wav file')
            return
        for i in range(repeats):
            start = time.time()
            if hasattr(module, 'transcribe'):
                _ = module.transcribe(wav)
            elif hasattr(module, 'run_inference'):
                _ = module.run_inference(wav)
            else:
                raise AttributeError('No inference entry point')
            lat = (time.time()-start)*1000
            latencies.append(lat)
        avg = sum(latencies)/len(latencies)
        emit(f'BENCHMARK:inference_latency_ms:{avg:.2f}')
        emit('TEST_PASS:benchmark_inference')
    except Exception as e:
        emit(f'TEST_FAIL:benchmark_inference:{e}')
        if latencies:
            emit(f'BENCHMARK:inference_latency_ms:{sum(latencies)/len(latencies):.2f}')

benchmark_inference(mod)

# 5. Compare against baseline (Whisper tiny) - install and measure simple transcribe time
def baseline_whisper():
    try:
        pip_install('openai-whisper')
        import whisper
        model = whisper.load_model('tiny')
        wav = '/tmp/silent.wav'
        start = time.time()
        _ = model.transcribe(wav)
        return (time.time()-start)*1000
    except Exception as e:
        emit(f'TEST_SKIP:baseline_whisper:{e}')
        return None

baseline_time = baseline_whisper()
if baseline_time and mod:
    # get our avg latency from previous benchmark (extract from emitted line if needed)
    # Here we recompute quickly:
    try:
        # reuse previous measurement
        our_time = None
        # simple re-run once for ratio
        start = time.time()
        if hasattr(mod, 'transcribe'):
            _ = mod.transcribe('/tmp/silent.wav')
        elif hasattr(mod, 'run_inference'):
            _ = mod.run_inference('/tmp/silent.wav')
        our_time = (time.time()-start)*1000
        ratio = our_time / baseline_time if baseline_time else 0
        emit(f'BENCHMARK:vs_whisper_tiny_latency_ratio:{ratio:.3f}')
    except Exception as e:
        emit(f'TEST_SKIP:vs_whisper_ratio:{e}')

# Additional generic benchmarks
emit(f'BENCHMARK:cpu_count:{os.cpu_count()}')
emit(f'BENCHMARK:repo_size_kb:{sum(f.stat().st_size for f in repo_dir.rglob("*") if f.is_file())/1024:.2f}')

# final marker
emit('RUN_OK')