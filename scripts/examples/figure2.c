#include <pthread.h>
int count = 0, last = 0;
pthread_mutex_t m = PTHREAD_MUTEX_INITIALIZER;
void *worker(void *arg) {
  int id = *(int *)arg;
  pthread_mutex_lock(&m);
  count = count + 1;
  pthread_mutex_unlock(&m);
  last = id;
  return 0;
}
int main(void) {
  pthread_t t[2]; int ids[2] = {1, 2};
  for (int i = 0; i < 2; i++)
    pthread_create(&t[i], 0, worker, &ids[i]);
  for (int i = 0; i < 2; i++)
    pthread_join(t[i], 0);
  return count + last;
}
