Definition used by SV-COMP's no-data-race property (the ground truth you are judged against):

- A data race is two memory accesses to the same location, made by different threads, at least
  one of them a write, that can happen concurrently in some reachable execution, i.e. no
  synchronization orders one before the other.
- Accesses are ordered (not racing) when, for example: both threads hold the same mutex at the
  two accesses; one access happens before `pthread_create` of the other thread, or after
  `pthread_join` of it; the accesses are separated by a barrier or a correctly used condition
  variable or semaphore.
