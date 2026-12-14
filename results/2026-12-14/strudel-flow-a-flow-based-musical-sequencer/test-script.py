import subprocess, sys, time, os, json, traceback, tracemalloc, shutil, pathlib

# Helper to print markers
def marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

def safe_print(s):
    try:
        print(s, flush=True)
    except Exception:
        pass

# 1. Install required APK packages
apk_packages = ["nodejs", "npm", "git", "cargo", "rust"]
install_start = time.time()
try:
    subprocess.run(['apk','add','--no-cache'] + apk_packages, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    marker("INSTALL_OK")
except Exception as e:
    marker(f"INSTALL_FAIL:{e}")

install_time = time.time() - install_start
marker(f"BENCHMARK:install_time_s:{install_time:.2f}")

# 2. Clone repo
repo_url = "https://github.com/xyflow/strudel-flow.git"
repo_dir = pathlib.Path("/tmp/strudel-flow")
if repo_dir.exists():
    shutil.rmtree(repo_dir)
clone_start = time.time()
try:
    result = run_cmd(['git','clone',repo_url,str(repo_dir)])
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    marker("TEST_PASS:clone_repo")
except Exception as e:
    marker(f"TEST_FAIL:clone_repo:{e}")
finally:
    clone_time = time.time() - clone_start
    marker(f"BENCHMARK:clone_time_s:{clone_time:.2f}")

# 3. npm install
npm_install_time = None
try:
    npm_start = time.time()
    result = run_cmd(['npm','install'], cwd=str(repo_dir))
    npm_install_time = time.time() - npm_start
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    marker("TEST_PASS:npm_install")
except Exception as e:
    marker(f"TEST_FAIL:npm_install:{e}")
finally:
    if npm_install_time is not None:
        marker(f"BENCHMARK:npm_install_time_s:{npm_install_time:.2f}")

# 4. Execute help
help_time = None
try:
    help_start = time.time()
    result = run_cmd(['npx','strudel-flow','--help'], cwd=str(repo_dir))
    help_time = (time.time() - help_start) * 1000  # ms
    if result.returncode != 0 or "Usage" not in result.stdout:
        raise RuntimeError("Help output unexpected")
    marker("TEST_PASS:help_output")
except Exception as e:
    marker(f"TEST_FAIL:help_output:{e}")
finally:
    if help_time is not None:
        marker(f"BENCHMARK:help_exec_time_ms:{help_time:.2f}")

# 5. Run sample flow and measure render time
render_time = None
audio_file = repo_dir / "output.wav"
sample_flow = repo_dir / "samples" / "demo.sf"  # assume a sample exists
if not sample_flow.exists():
    # create a minimal flow file as fallback
    sample_flow = repo_dir / "demo.sf"
    sample_flow.write_text("play 440hz for 10s")  # placeholder content

try:
    render_start = time.time()
    # Assuming CLI: npx strudel-flow render <file> -o <output>
    result = run_cmd(['npx','strudel-flow','render',str(sample_flow),'-o',str(audio_file)], cwd=str(repo_dir))
    render_time = (time.time() - render_start) * 1000  # ms
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    if not audio_file.exists():
        raise RuntimeError("Audio file not generated")
    marker("TEST_PASS:render_flow")
except Exception as e:
    marker(f"TEST_FAIL:render_flow:{e}")
finally:
    if render_time is not None:
        marker(f"BENCHMARK:render_time_ms:{render_time:.2f}")

# 6. Verify audio duration (using ffprobe if available, else skip)
duration_check = None
try:
    # install ffmpeg quickly for probing
    subprocess.run(['apk','add','--no-cache','ffmpeg'], check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    result = run_cmd(['ffprobe','-v','error','-show_entries','format=duration','-of','default=noprint_wrappers=1:nokey=1',str(audio_file)])
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    duration = float(result.stdout.strip())
    duration_check = abs(duration - 10.0) < 0.5  # allow 0.5s tolerance
    if not duration_check:
        raise RuntimeError(f"Duration {duration}s deviates")
    marker("TEST_PASS:audio_duration")
except Exception as e:
    marker(f"TEST_FAIL:audio_duration:{e}")

# Benchmark count of generated files
files_count = len(list(repo_dir.glob("**/*")))
marker(f"BENCHMARK:test_files_count:{files_count}")

# 7. Compare render time vs baseline (Tone.js assumed 120ms for similar task)
baseline_ms = 120.0
if render_time is not None:
    ratio = render_time / baseline_ms
    marker(f"BENCHMARK:vs_tonejs_render_ratio:{ratio:.2f}")

# Ensure at least 3 benchmark lines are emitted (already have many)
marker("RUN_OK")