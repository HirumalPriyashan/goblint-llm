Work in these steps and keep each one short. Cite line numbers for everything.
1. Threads: each pthread_create (line), the function it starts, how many instances can
   run at once, and where each is joined (line), if anywhere.
2. Shared locations: each global, heap object or escaped local that more than one thread
   can reach.
3. Accesses: for each shared location, one row per access:
   line | code copied from that line | function | read or write | locks held | atomic?
   List only lines that really access the location.
4. Pairs: for each pair of accesses to one location, from different threads, at least one
   a write: what orders them (with its line), or "nothing".
5. Check: re-read every line you cited in steps 3 and 4 and confirm it says what you
   claimed. Drop any claim that does not hold.
6. Decide: "race" if step 4 has a pair with nothing ordering it, "no_race" if every pair
   is ordered, otherwise "unknown".
