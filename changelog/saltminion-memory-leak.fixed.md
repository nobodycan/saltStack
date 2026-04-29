Fix multiple memory leak / hung-process issues in `salt-minion` on Linux that
caused the daemon's RSS to grow unboundedly over time and occasionally led
to a `_thread_multi_return` child process getting stuck and then suddenly
ballooning in memory until the service crashed:

- `Minion._thread_return` and `Minion._thread_multi_return` now properly
  drain and close the per-job `asyncio` event loop before returning. The
  previous code created a new loop with `asyncio.new_event_loop()` but
  never closed it, leaving selector file descriptors, transports and
  pending futures alive inside child processes. When a child got stuck
  (e.g. waiting on master reauth or an HTTP transport), those buffers
  could grow without bound until the kernel OOM-killed the process.
- Heavy attributes (`functions`, `returners`, `executors`,
  `function_errors`, `matchers`) are explicitly released and a
  `gc.collect()` is performed at the end of each child job so
  C-extension allocators (msgpack, pyzmq, cryptography) can return
  memory before the process exits.
- New `minion_job_hard_timeout` option (seconds, default `0` = disabled)
  installs a `SIGALRM` watchdog inside each job child on Linux/Unix.
  Hung jobs are forcefully exited via `os._exit(99)` to guarantee
  memory is reclaimed.
- `salt.utils.process.SubprocessList.cleanup` now accepts a
  `hard_timeout` argument and `Minion.cleanup_subprocesses` passes
  `minion_job_hard_timeout` through. Children that exceed this
  wall-clock budget are `terminate()`-then-`SIGKILL`-ed and removed
  from the tracked list, so the parent can finally drop the heavy
  `args=(instance, opts, data, ...)` tuple it was pinning.
- `Minion.cleanup_subprocesses` calls `libc.malloc_trim(0)` on glibc
  systems to return freed heap arenas to the kernel. Long-running
  minions accumulate significant glibc fragmentation from constant
  small-object churn (jid_queue, event payloads, grains/pillar
  refreshes); without this, RSS grew monotonically even when Python
  itself was not leaking.
- `grains_refresh_pre_exec` now updates the existing grains dict
  in-place instead of replacing the dict object. The old behaviour
  doubled the peak grains footprint on each refresh because every
  loader/module that had captured the previous tree by reference
  kept it alive until garbage collection happened to run.
- The `Process` object created in `_invoke_execution` is stamped with
  a `_salt_started_at` timestamp so the cleanup pass can age children
  reliably across `cleanup_subprocesses` invocations.
