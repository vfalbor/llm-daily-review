import subprocess, sys, time, json, os, shlex, traceback, tracemalloc, threading, signal
import urllib.request
import urllib.error

# Helper to print markers
def marker(msg):
    print(msg, flush=True)

def run_cmd(cmd, cwd=None):
    try:
        result = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, check=False)
        return result.returncode, result.stdout, result.stderr
    except Exception as e:
        return 1, '', str(e)

# 1. Install system packages
apk_packages = ['nodejs', 'npm']
install_start = time.time()
ret, out, err = run_cmd(['apk', 'add', '--no-cache'] + apk_packages)
if ret == 0:
    marker(f'INSTALL_OK')
else:
    marker(f'INSTALL_FAIL:apk add failed {err.strip()}')
install_time = time.time() - install_start
marker(f'BENCHMARK:install_time_s:{install_time:.3f}')

# 2. Install tool dependencies (npm)
# Assume the web app source can be fetched via git (placeholder repo)
repo_url = 'https://github.com/example/starposure.git'  # placeholder, will likely fail
src_dir = '/tmp/starposure_src'
clone_start = time.time()
ret, out, err = run_cmd(['git', 'clone', '--depth', '1', repo_url, src_dir])
if ret != 0:
    # fallback: create empty dir
    os.makedirs(src_dir, exist_ok=True)
    marker(f'INSTALL_FAIL:git clone failed {err.strip()}')
clone_time = time.time() - clone_start
marker(f'BENCHMARK:git_clone_time_s:{clone_time:.3f}')

npm_install_start = time.time()
ret, out, err = run_cmd(['npm', 'install'], cwd=src_dir)
if ret == 0:
    marker('INSTALL_OK')
else:
    marker(f'INSTALL_FAIL:npm install failed {err.strip()}')
npm_install_time = time.time() - npm_install_start
marker(f'BENCHMARK:npm_install_time_s:{npm_install_time:.3f}')

# 3. Start the server in background
server_process = None
def start_server():
    global server_process
    # Try common start commands
    cmds = [
        ['npm', 'run', 'start'],
        ['node', 'server.js']
    ]
    for cmd in cmds:
        ret, out, err = run_cmd(cmd, cwd=src_dir)
        if ret == 0:
            server_process = subprocess.Popen(cmd, cwd=src_dir,
                                              stdout=subprocess.DEVNULL,
                                              stderr=subprocess.DEVNULL,
                                              preexec_fn=os.setsid)
            return True
    return False

server_started = start_server()
if not server_started:
    marker('INSTALL_FAIL:failed to start server')
else:
    marker('INSTALL_OK')

# Give server time to bind
time.sleep(5)

# Helper to stop server
def stop_server():
    global server_process
    if server_process:
        try:
            os.killpg(os.getpgid(server_process.pid), signal.SIGTERM)
        except Exception:
            pass

# Benchmark container
benchmarks = {}

def record_benchmark(name, value):
    benchmarks[name] = value
    marker(f'BENCHMARK:{name}:{value}')

# 4. Define tests
def test_homepage():
    url = 'http://localhost:3000/'  # common dev port
    start = time.time()
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            code = resp.getcode()
            data = resp.read()
        duration = time.time() - start
        record_benchmark('homepage_load_ms', int(duration*1000))
        if code == 200:
            marker('TEST_PASS:homepage')
        else:
            marker(f'TEST_FAIL:homepage:expected 200 got {code}')
    except Exception as e:
        marker(f'TEST_FAIL:homepage:{e}')

def test_signup():
    url = 'http://localhost:3000/api/signup'
    payload = json.dumps({
        "email": "qa_test_user@example.com",
        "password": "StrongPass123!"
    }).encode('utf-8')
    headers = {'Content-Type': 'application/json'}
    start = time.time()
    req = urllib.request.Request(url, data=payload, headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            code = resp.getcode()
            body = resp.read()
        duration = time.time() - start
        record_benchmark('signup_ms', int(duration*1000))
        if code == 200:
            marker('TEST_PASS:signup')
        else:
            marker(f'TEST_FAIL:signup:expected 200 got {code}')
    except urllib.error.HTTPError as e:
        marker(f'TEST_FAIL:signup:HTTP {e.code}')
    except Exception as e:
        marker(f'TEST_FAIL:signup:{e}')

def test_schedule():
    url = 'http://localhost:3000/api/schedule'
    payload = json.dumps({
        "title": "QA Shoot",
        "date": "2025-01-01T10:00:00Z",
        "location": "Test Location"
    }).encode('utf-8')
    headers = {'Content-Type': 'application/json'}
    start = time.time()
    req = urllib.request.Request(url, data=payload, headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            code = resp.getcode()
            body = resp.read()
        duration = time.time() - start
        record_benchmark('schedule_ms', int(duration*1000))
        if code == 200:
            marker('TEST_PASS:schedule')
        else:
            marker(f'TEST_FAIL:schedule:expected 200 got {code}')
    except urllib.error.HTTPError as e:
        marker(f'TEST_FAIL:schedule:HTTP {e.code}')
    except Exception as e:
        marker(f'TEST_FAIL:schedule:{e}')

def test_health():
    url = 'http://localhost:3000/health'
    start = time.time()
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            code = resp.getcode()
        duration = time.time() - start
        record_benchmark('health_ms', int(duration*1000))
        if code == 200:
            marker('TEST_PASS:health')
        else:
            marker(f'TEST_FAIL:health:expected 200 got {code}')
    except Exception as e:
        marker(f'TEST_FAIL:health:{e}')

# Run tests with isolation
tests = [test_homepage, test_signup, test_schedule, test_health]
for t in tests:
    try:
        t()
    except Exception as e:
        marker(f'TEST_FAIL:{t.__name__}:{traceback.format_exc()}')

# 5. Benchmark vs baseline (using Planoly as placeholder baseline values)
baseline = {
    'homepage_load_ms': 350,
    'signup_ms': 800,
    'schedule_ms': 650,
    'health_ms': 100
}
for metric, val in benchmarks.items():
    base = baseline.get(metric)
    if base:
        ratio = val / base
        marker(f'BENCHMARK:vs_planoly_{metric}_ratio:{ratio:.2f}')

# Cleanup
stop_server()
marker('RUN_OK')