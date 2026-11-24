import unittest

from racellm.source import DEFAULT_CLEANERS, apply, number_lines
from racellm.source.c_scan import top_level_chunks

I_FILE = '''typedef unsigned int __u_int;
typedef unsigned long int pthread_t;
typedef union { char __size[40]; long int __align; } pthread_mutex_t;
struct __pthread_list { struct __pthread_list *next; };
struct timespec { long tv_sec; long tv_nsec; };
enum { PTHREAD_CREATE_JOINABLE, PTHREAD_CREATE_DETACHED };
extern int pthread_create (pthread_t *__restrict __newthread,
      void *(*__start_routine) (void *)) __attribute__ ((__nothrow__));
extern __inline int __bswap(int x) { return x; }
static __inline unsigned int __bswap_32 (unsigned int __bsx) { return __bsx; }
extern int __VERIFIER_nondet_int(void);
void reach_error() { __assert_fail("0", "fib_unsafe-5-racy.c", 3, "f"); }
typedef struct node { int v; } node;
enum color { RED, GREEN };
int g = 0; // RACE!
/* the race is here */
void *t(void *a) { g++; return 0; }
int main() { pthread_t x; pthread_create(&x, 0, t, 0); g++; return 0; }
'''


class Cleaners(unittest.TestCase):
    def setUp(self):
        self.out = apply(I_FILE, DEFAULT_CLEANERS)

    def test_removes_label_leaks(self):
        self.assertNotIn("RACE", self.out)
        self.assertNotIn("race", self.out)
        self.assertNotIn("unsafe", self.out)
        self.assertIn('"program.c"', self.out)

    def test_removes_header_noise(self):
        for gone in ("__u_int", "typedef unsigned long int pthread_t", "pthread_mutex_t;", "__pthread_list",
                     "timespec", "PTHREAD_CREATE_JOINABLE", "extern int pthread_create", "__bswap"):
            self.assertNotIn(gone, self.out, gone)

    def test_keeps_program(self):
        for kept in ("__VERIFIER_nondet_int", "typedef struct node", "enum color", "int g = 0;",
                     "void *t(void *a)", "int main()"):
            self.assertIn(kept, self.out, kept)

    def test_strings_survive_comment_stripping(self):
        self.assertEqual(apply('char *s = "a // b /* c */";\n', ["strip_comments"]), 'char *s = "a // b /* c */";\n')

    def test_chunks_cover_source(self):
        self.assertEqual("".join(top_level_chunks(I_FILE)), I_FILE)

    def test_unknown_cleaner(self):
        with self.assertRaises(KeyError):
            apply("x", ["nope"])

    def test_numbering(self):
        self.assertEqual(number_lines("a\nb\n"), "1| a\n2| b")


if __name__ == "__main__":
    unittest.main()
