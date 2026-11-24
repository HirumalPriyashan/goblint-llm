#!/usr/bin/env python3
"""Run Goblint on every task in a manifest, with a timeout, memory limit and parallel jobs.

Appends one JSON line per task to --out. Already finished tasks are skipped, so you can rerun after a crash.

Task paths are relative to <bench>/c. Goblint runs with <bench>/c as its working directory
(mounted at /sv/c in Docker), so its messages, the logs and the results contain only relative
paths such as pthread/fib_bench-1.i.

--bench defaults to benchmarks/sv-benchmarks next to this scripts/ folder.

Docker (from goblint-llm/):
  python3 scripts/run_goblint.py --tasks baseline/tasks_sample.tsv --out results/goblint.jsonl \
      --docker ghcr.io/goblint/analyzer:latest \
      --conf /opt/goblint/analyzer/share/goblint/conf/svcomp25.json --timeout 300 --mem-gb 4 --jobs 3
Native:
  ... --goblint goblint --conf ../analyzer/conf/svcomp25.json
Apptainer:
  ... --goblint "apptainer exec --pwd $PWD/benchmarks/sv-benchmarks/c $HOME/project/goblint.sif goblint"
"""
import argparse, json, os, re, resource, shlex, shutil, signal, subprocess, tempfile, time, uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

DEFAULT_BENCH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir,
                                             "benchmarks", "sv-benchmarks"))
VERDICT_RE = re.compile(r"SV-COMP[^\n]*?:\s*(true|false|unknown)", re.I)


def build_cmd(a, task):
    args = ["--conf", a.conf, "--set", "ana.specification", a.prp,
            "--set", "exp.architecture", task["arch"]]
    if task["input"].endswith(".c"):
        # SV-COMP confs set pre.enabled=false (inputs are usually preprocessed .i files);
        # .c tasks (goblint-regression, weaver) #include system headers and need cpp.
        args += ["--set", "pre.enabled", "true"]
    # Goblint writes a scratch dir (.goblint) into its cwd; the benchmark is read-only, so use /tmp
    scratch = "/tmp/.goblint" if a.docker else tempfile.mkdtemp(prefix="goblint_")
    args += ["--set", "goblint-dir", scratch]
    args += a.extra + [task["input"]]
    if a.docker:
        name = f"gb_{uuid.uuid4().hex[:10]}"
        mounts = ["-v", f"{a.cdir}:/sv/c:ro", "-w", "/sv/c"]
        cmd = ["docker", "run", "--rm", "--platform", "linux/amd64", "--name", name, f"--memory={a.mem_gb}g", "--cpus=1"] + mounts + [a.docker] + args
        return cmd, name
    return shlex.split(a.goblint) + args, None


def limit_memory(gb):
    def f():
        b = gb * 1024 ** 3
        try:
            resource.setrlimit(resource.RLIMIT_AS, (b, b))
        except (ValueError, OSError):
            pass  # not supported (e.g. macOS); Linux servers enforce it
    return f


RACE_WARN_RE = re.compile(r"^\[Warning\]\[Race\]", re.M)
UNSAFE_RE = re.compile(r"^\s*unsafe:\s*(\d+)", re.M)
MISSING_RE = re.compile(r"No such file or directory|Sys_error")


def run_one(a, task, attempt=0):
    cmd, cname = build_cmd(a, task)
    t0 = time.time()
    status = "done"
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         start_new_session=True, cwd=a.cdir,
                         preexec_fn=None if a.docker else limit_memory(a.mem_gb))
    try:
        out, _ = p.communicate(timeout=a.timeout)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        status, rc = "timeout", None
        if cname:
            subprocess.run(["docker", "kill", cname], capture_output=True)
        try:
            os.killpg(p.pid, signal.SIGKILL)  # kill goblint and any children
        except ProcessLookupError:
            pass
        out, _ = p.communicate()
    out = out or ""
    wall = round(time.time() - t0, 2)
    if not a.docker and "goblint-dir" in cmd:
        shutil.rmtree(cmd[cmd.index("goblint-dir") + 1], ignore_errors=True)
    if a.docker and status == "done" and attempt < 2 and MISSING_RE.search(out) \
            and not VERDICT_RE.search(out):
        time.sleep(3)  # Docker Desktop file sharing can briefly fail to mount; retry
        return run_one(a, task, attempt + 1)
    m = VERDICT_RE.findall(out)
    verdict = m[-1].lower() if m else ("timeout" if status == "timeout" else "error")
    if status == "done" and verdict == "error" and re.search(r"out of memory|Out_of_memory|Cannot allocate", out, re.I):
        verdict = "memout"
    log_path = os.path.join(a.logdir, task["yml"].replace("/", "__").replace(".yml", ".log"))
    shown_cmd = " ".join(map(shlex.quote, cmd)).replace(a.cdir, "<bench>/c")
    with open(log_path, "w") as f:
        f.write(shown_cmd + "\n\n" + out.replace(a.cdir + "/", ""))
    # Bug-finder view: Goblint as a sound verifier rarely answers "false"; a race warning
    # (unsafe memory location) is treated as "racy" in this mode.
    m_unsafe = UNSAFE_RE.findall(out)
    unsafe = int(m_unsafe[-1]) if m_unsafe else None
    n_warn = len(RACE_WARN_RE.findall(out))
    if verdict in ("true", "false"):
        bugfinder = verdict
    elif verdict == "unknown" and (n_warn > 0 or (unsafe or 0) > 0):
        bugfinder = "false"
    else:
        bugfinder = verdict
    return dict(yml=task["yml"], subdir=task["subdir"], expected=task["expected"], verdict=verdict,
                bugfinder_verdict=bugfinder, race_warnings=n_warn, unsafe_locations=unsafe,
                status=status, returncode=rc, wall_s=wall, loc=int(task["loc"]),
                log=os.path.relpath(log_path, os.path.dirname(os.path.abspath(a.out))),
                attempts=attempt + 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--conf", required=True)
    ap.add_argument("--bench", default=DEFAULT_BENCH, help="sv-benchmarks root; task paths are relative to <bench>/c (default: %(default)s)")
    ap.add_argument("--prp", default="properties/no-data-race.prp", help="property file, relative to <bench>/c")
    ap.add_argument("--goblint", default="goblint", help="command prefix for native or apptainer")
    ap.add_argument("--docker", default="", help="docker image; if set, runs each task in a container")
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--mem-gb", type=int, default=8)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--extra", nargs=argparse.REMAINDER, default=[], help="extra goblint args (put last)")
    a = ap.parse_args()
    a.cdir = os.path.abspath(os.path.join(os.path.expanduser(a.bench), "c"))
    if os.path.isabs(a.prp) or os.path.exists(a.prp):  # accept a host path too; make it relative
        a.prp = os.path.relpath(os.path.abspath(a.prp), a.cdir)
    if not a.docker:
        a.conf = os.path.abspath(os.path.expanduser(a.conf))

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    a.logdir = os.path.join(os.path.dirname(os.path.abspath(a.out)), "logs_" + os.path.basename(a.out).rsplit(".", 1)[0])
    os.makedirs(a.logdir, exist_ok=True)

    lines = open(a.tasks).read().strip().split("\n")
    hdr = lines[0].split("\t")
    tasks = [dict(zip(hdr, l.split("\t"))) for l in lines[1:]]
    done = set()
    if os.path.exists(a.out):
        done = {json.loads(l)["yml"] for l in open(a.out) if l.strip()}
    todo = [t for t in tasks if t["yml"] not in done]
    print(f"{len(tasks)} tasks, {len(done)} already done, {len(todo)} to run, jobs={a.jobs}, timeout={a.timeout}s")

    with open(a.out, "a") as f, ThreadPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(run_one, a, t): t for t in todo}
        for i, fu in enumerate(as_completed(futs), 1):
            r = fu.result()
            f.write(json.dumps(r) + "\n"); f.flush()
            print(f"[{i}/{len(todo)}] {r['verdict']:8} (expected {r['expected']}) {r['wall_s']:7.1f}s  {os.path.basename(r['yml'])}")


if __name__ == "__main__":
    main()
