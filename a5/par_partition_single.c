#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>

#ifdef __APPLE__
#include <mach/mach_time.h>
static double get_time_ms(void) {
    static mach_timebase_info_data_t tb;
    if (tb.denom == 0) mach_timebase_info(&tb);
    return (double)mach_absolute_time() * tb.numer / tb.denom / 1e6;
}
#else
#include <time.h>
static double get_time_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000.0 + ts.tv_nsec / 1e6;
}
#endif

/* ---- Custom barrier (macOS lacks pthread_barrier_t) ---- */
typedef struct {
    pthread_mutex_t mutex;
    pthread_cond_t cond;
    int count;
    int trip_count;
    int generation;
} barrier_t;

static void barrier_init(barrier_t *b, int count) {
    pthread_mutex_init(&b->mutex, NULL);
    pthread_cond_init(&b->cond, NULL);
    b->trip_count = count;
    b->count = 0;
    b->generation = 0;
}

static void barrier_wait(barrier_t *b) {
    pthread_mutex_lock(&b->mutex);
    int gen = b->generation;
    if (++b->count == b->trip_count) {
        b->count = 0;
        b->generation++;
        pthread_cond_broadcast(&b->cond);
    } else {
        while (gen == b->generation)
            pthread_cond_wait(&b->cond, &b->mutex);
    }
    pthread_mutex_unlock(&b->mutex);
}

static void barrier_destroy(barrier_t *b) {
    pthread_mutex_destroy(&b->mutex);
    pthread_cond_destroy(&b->cond);
}

/* ---- Shared state ---- */
typedef struct {
    long *input;
    long *output;
    int *mask;
    int *scan;
    int n;          /* working size (n_orig - num_pivots) */
    int n_orig;     /* original size */
    int num_pivots; /* count of elements == pivot */
    long pivot;
    int num_threads;
    barrier_t *barrier;
    int *partial_sums;
    int *offsets;
    int total_less;
} shared_t;

typedef struct {
    int tid;
    shared_t *s;
} thread_arg_t;

static void *worker(void *arg) {
    thread_arg_t *ta = (thread_arg_t *)arg;
    int tid = ta->tid;
    shared_t *s = ta->s;
    int n = s->n;
    int nt = s->num_threads;

    int chunk = (n + nt - 1) / nt;
    int start = tid * chunk;
    int end = start + chunk;
    if (end > n) end = n;

    /* Map: mask[i] = 1 if input[i] < pivot */
    for (int i = start; i < end; i++)
        s->mask[i] = (s->input[i] < s->pivot) ? 1 : 0;
    barrier_wait(s->barrier);

    /* Local exclusive prefix sum */
    int local_sum = 0;
    for (int i = start; i < end; i++) {
        s->scan[i] = local_sum;
        local_sum += s->mask[i];
    }
    s->partial_sums[tid] = local_sum;
    barrier_wait(s->barrier);

    /* Thread 0 computes offsets */
    if (tid == 0) {
        s->offsets[0] = 0;
        for (int t = 1; t < nt; t++)
            s->offsets[t] = s->offsets[t - 1] + s->partial_sums[t - 1];
        s->total_less = s->offsets[nt - 1] + s->partial_sums[nt - 1];
    }
    barrier_wait(s->barrier);

    /* Add offset */
    int off = s->offsets[tid];
    for (int i = start; i < end; i++)
        s->scan[i] += off;
    barrier_wait(s->barrier);

    /* Scatter using single filter formula.
     * All pivot copies have been removed, so working array has only < and > elements.
     * < pivot elements go to output[scan[i]]  (positions 0..total_less-1)
     * > pivot elements go to output[total_less + num_pivots + (i - scan[i])]
     *   (positions total_less+num_pivots .. n_orig-1)
     * Pivot copies fill output[total_less .. total_less+num_pivots-1].
     */
    int np = s->num_pivots;
    int gt_base = s->total_less + np;
    for (int i = start; i < end; i++) {
        if (s->mask[i])
            s->output[s->scan[i]] = s->input[i];
        else
            s->output[gt_base + (i - s->scan[i])] = s->input[i];
    }
    barrier_wait(s->barrier);

    /* Thread 0 fills pivot region */
    if (tid == 0) {
        for (int i = s->total_less; i < gt_base; i++)
            s->output[i] = s->pivot;
    }

    return NULL;
}

static long med3(long a, long b, long c) {
    if ((a <= b && b <= c) || (c <= b && b <= a)) return b;
    if ((b <= a && a <= c) || (c <= a && a <= b)) return a;
    return c;
}

static void init_array(long *arr, int n) {
    for (int i = 0; i < n; i++)
        arr[i] = (i % 2 == 0) ? (long)(i + 1) : -(long)(i + 1);
}

static unsigned long long mix_value(long value) {
    unsigned long long x = (unsigned long long)value;
    x ^= x >> 33;
    x *= 0xff51afd7ed558ccdULL;
    x ^= x >> 33;
    x *= 0xc4ceb9fe1a85ec53ULL;
    x ^= x >> 33;
    return x;
}

static int verify(long *in, long *out, int n, long pivot) {
    int i = 0;
    while (i < n && out[i] < pivot) i++;
    while (i < n && out[i] == pivot) i++;
    while (i < n && out[i] > pivot) i++;
    if (i != n) return 0;

    unsigned long long in_xor = 0, out_xor = 0;
    unsigned long long in_sum = 0, out_sum = 0;
    for (int j = 0; j < n; j++) {
        unsigned long long in_mixed = mix_value(in[j]);
        unsigned long long out_mixed = mix_value(out[j]);
        in_xor ^= in_mixed;
        out_xor ^= out_mixed;
        in_sum += in_mixed;
        out_sum += out_mixed;
    }
    return in_xor == out_xor && in_sum == out_sum;
}

static double run_partition(long *arr_orig, long *out, int n, int num_threads) {
    /* Copy input since we modify it (swap pivot out) */
    long *arr = malloc(n * sizeof(long));
    memcpy(arr, arr_orig, n * sizeof(long));

    long pivot = med3(arr[0], arr[n / 2], arr[n - 1]);

    /* Remove ALL instances of pivot by compacting non-pivot elements to front */
    int n_work = 0;
    for (int i = 0; i < n; i++) {
        if (arr[i] != pivot)
            arr[n_work++] = arr[i];
    }
    int num_pivots = n - n_work;

    int *mask = malloc(n_work * sizeof(int));
    int *scan_arr = malloc(n_work * sizeof(int));
    int *partial_sums = malloc(num_threads * sizeof(int));
    int *offsets = malloc(num_threads * sizeof(int));

    barrier_t bar;
    barrier_init(&bar, num_threads);

    shared_t shared = {
        .input = arr, .output = out, .mask = mask, .scan = scan_arr,
        .n = n_work, .n_orig = n, .num_pivots = num_pivots,
        .pivot = pivot,
        .num_threads = num_threads, .barrier = &bar,
        .partial_sums = partial_sums, .offsets = offsets,
        .total_less = 0
    };

    pthread_t *threads = malloc(num_threads * sizeof(pthread_t));
    thread_arg_t *args = malloc(num_threads * sizeof(thread_arg_t));

    double t0 = get_time_ms();

    for (int t = 0; t < num_threads; t++) {
        args[t].tid = t;
        args[t].s = &shared;
        pthread_create(&threads[t], NULL, worker, &args[t]);
    }
    for (int t = 0; t < num_threads; t++)
        pthread_join(threads[t], NULL);

    double t1 = get_time_ms();

    barrier_destroy(&bar);
    free(arr); free(mask); free(scan_arr);
    free(partial_sums); free(offsets);
    free(threads); free(args);

    return t1 - t0;
}

int main(int argc, char **argv) {
    int sizes[] = {1024, 10240, 102400, 1048576, 10485760};
    int nsizes = 5;
    int tcounts[] = {1, 2, 4, 8, 16, 32};
    int ntcounts = 6;

    if (argc == 3) {
        int n = atoi(argv[1]);
        int nt = atoi(argv[2]);
        long *arr = malloc(n * sizeof(long));
        long *out = malloc(n * sizeof(long));
        init_array(arr, n);
        long pivot = med3(arr[0], arr[n / 2], arr[n - 1]);

        double elapsed = run_partition(arr, out, n, nt);
        if (!verify(arr, out, n, pivot)) {
            fprintf(stderr, "VERIFICATION FAILED n=%d threads=%d\n", n, nt);
            free(arr); free(out);
            return 1;
        }
        printf("%d,%d,%.4f\n", n, nt, elapsed);
        free(arr); free(out);
        return 0;
    }

    printf("n,threads,time_ms\n");
    for (int s = 0; s < nsizes; s++) {
        int n = sizes[s];
        long *arr = malloc(n * sizeof(long));
        long *out = malloc(n * sizeof(long));
        init_array(arr, n);
        long pivot = med3(arr[0], arr[n / 2], arr[n - 1]);

        for (int tc = 0; tc < ntcounts; tc++) {
            int nt = tcounts[tc];

            /* Warmup */
            run_partition(arr, out, n, nt);

            /* Median of 5 */
            double times[5];
            for (int trial = 0; trial < 5; trial++)
                times[trial] = run_partition(arr, out, n, nt);

            for (int i = 0; i < 5; i++)
                for (int j = i + 1; j < 5; j++)
                    if (times[i] > times[j]) {
                        double tmp = times[i]; times[i] = times[j]; times[j] = tmp;
                    }

            if (!verify(arr, out, n, pivot)) {
                fprintf(stderr, "VERIFICATION FAILED n=%d threads=%d\n", n, nt);
                free(arr); free(out);
                return 1;
            }
            printf("%d,%d,%.4f\n", n, tcounts[tc], times[2]);
        }
        free(arr); free(out);
    }
    return 0;
}
