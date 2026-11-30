How C and pthreads behave:
- Threads: main is a thread. Each pthread_create starts a new thread running the given
  function. Created in a loop, several instances of one function can run at once and race
  with each other.
- These order accesses: the same mutex or spin lock held at both (with a read-write lock,
  two read locks do not exclude each other); one access before pthread_create of the other
  thread, or after pthread_join of it; a barrier; a condition variable or semaphore whose
  use guarantees the order. Atomic operations (_Atomic objects, atomic_* functions,
  __atomic_* and __sync_* builtins) do not race with each other.
- These do NOT order accesses: sleep or other timing, the order threads are created in, a
  busy-wait on a plain (non-atomic) flag (the flag accesses themselves race), a race being
  unlikely.
- pthread_mutex_trylock holds the lock only on the path where it returned 0.
- Memory: a local variable is shared only if its address reaches another thread; heap
  memory is shared only if a pointer to it reaches more than one thread; _Thread_local and
  __thread variables are per thread.
