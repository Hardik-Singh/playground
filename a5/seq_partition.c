#include <stdio.h>
#include <stdlib.h>
#include <string.h>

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

static long med3(long a, long b, long c) {
    if ((a <= b && b <= c) || (c <= b && b <= a)) return b;
    if ((b <= a && a <= c) || (c <= a && a <= b)) return a;
    return c;
}

static void init_array(long *arr, int n) {
    for (int i = 0; i < n; i++)
        arr[i] = (i % 2 == 0) ? (long)(i + 1) : -(long)(i + 1);
}

/* Sequential partition into new array. Returns pivot position. */
static int seq_partition(long *in, int n, long *out) {
    long pivot = med3(in[0], in[n / 2], in[n - 1]);
    int lo = 0, hi = n - 1;

    for (int i = 0; i < n; i++) {
        if (in[i] < pivot)
            out[lo++] = in[i];
        else if (in[i] > pivot)
            out[hi--] = in[i];
    }
    /* Fill pivot(s) in the gap */
    for (int i = lo; i <= hi; i++)
        out[i] = pivot;

    return lo; /* pivot position */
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
    /* Check ordering: < pivot, then == pivot, then > pivot */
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

int main(int argc, char **argv) {
    int sizes[] = {1024, 10240, 102400, 1048576, 10485760};
    int nsizes = 5;

    if (argc == 2) {
        /* Single size mode for benchmarking */
        int n = atoi(argv[1]);
        long *arr = malloc(n * sizeof(long));
        long *out = malloc(n * sizeof(long));
        init_array(arr, n);

        long pivot = med3(arr[0], arr[n / 2], arr[n - 1]);
        double t0 = get_time_ms();
        seq_partition(arr, n, out);
        double t1 = get_time_ms();

        if (!verify(arr, out, n, pivot)) {
            fprintf(stderr, "VERIFICATION FAILED for n=%d\n", n);
            free(arr); free(out);
            return 1;
        }
        printf("%d,%.4f\n", n, t1 - t0);
        free(arr); free(out);
        return 0;
    }

    /* Run all sizes */
    printf("n,time_ms\n");
    for (int s = 0; s < nsizes; s++) {
        int n = sizes[s];
        long *arr = malloc(n * sizeof(long));
        long *out = malloc(n * sizeof(long));
        init_array(arr, n);

        long pivot = med3(arr[0], arr[n / 2], arr[n - 1]);

        /* Warmup */
        seq_partition(arr, n, out);

        /* Timed run (median of 5) */
        double times[5];
        for (int t = 0; t < 5; t++) {
            double t0 = get_time_ms();
            seq_partition(arr, n, out);
            double t1 = get_time_ms();
            times[t] = t1 - t0;
        }
        /* Simple sort for median */
        for (int i = 0; i < 5; i++)
            for (int j = i + 1; j < 5; j++)
                if (times[i] > times[j]) {
                    double tmp = times[i]; times[i] = times[j]; times[j] = tmp;
                }

        if (!verify(arr, out, n, pivot)) {
            fprintf(stderr, "VERIFICATION FAILED for n=%d\n", n);
            free(arr); free(out);
            return 1;
        }
        printf("%d,%.4f\n", n, times[2]);
        free(arr); free(out);
    }
    return 0;
}
