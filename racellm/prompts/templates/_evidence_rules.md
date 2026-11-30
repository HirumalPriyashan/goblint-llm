Evidence:
- "race" needs one concrete pair: two accesses to the same location, by different threads
  (or two instances of one thread function), at least one a write, both reachable, with
  nothing that orders them. Name the lines of both accesses and what you checked.
- "no_race" needs, for every shared location some thread writes, the reason by line that
  its conflicting accesses are ordered.
- Threads and globals alone are not evidence of a race; locks alone are not evidence of no
  race.
