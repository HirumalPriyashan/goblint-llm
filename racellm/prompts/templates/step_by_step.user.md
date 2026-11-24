Does this C program have a data race?

```c
$program
```

Analyse it in these steps, briefly:
1. Threads: which thread functions are started, from where, and how many instances can run at once.
2. Shared locations: globals, heap objects and pointers that more than one thread can reach.
3. Accesses: for each shared location, the reads and writes in each thread, with the locks
   held and any atomic sections around them.
4. Ordering: for each pair of conflicting accesses (one a write) from different threads, is
   there a create/join, lock, barrier or other synchronization that orders them?
5. Decide.

Then end your reply with the JSON object.

$answer_format
