# Assignment 5: Parallel Partitioning Report

## Approach

This assignment implements three versions of the Quicksort partitioning step: sequential, parallel with two filters, and parallel with a single filter. All use median-of-three pivot selection and allocate a new output array. Element type is `long`; input follows the pattern [1, -2, 3, -4, 5, ...].

**Sequential (Part 1):** A single-pass partition scans the input, placing elements less than the pivot at the front and greater than the pivot at the back of the output array, then fills the gap with pivot copies. This runs in O(n) time.

**Two-Filter Parallel (Part 2):** The partition is decomposed into two filter operations. Each filter consists of three parallel phases: (1) **Map** -- each thread computes a boolean mask (`input[i] < pivot` or `input[i] > pivot`) for its chunk. (2) **Parallel Prefix Sum (Scan)** -- each thread computes a local exclusive prefix sum of its chunk, writes a partial sum to shared memory, thread 0 computes inter-chunk offsets, then all threads add their offsets. (3) **Scatter** -- each thread writes qualifying elements to their computed positions in the output. The first filter collects elements less than the pivot, the second collects elements greater than the pivot, placing them at positions [n - total_greater, n). Pivots fill the gap. Barriers synchronize all phases.

**Single-Filter Parallel (Part 3):** Only one filter pass is needed. All pivot copies are first removed from the working array. The map phase marks elements less than the pivot. After the scan, the scatter places `< pivot` elements at position `scan[i]` (from the left) and `> pivot` elements at position `total_less + num_pivots + (i - scan[i])` (from the right). Pivots fill positions [total_less, total_less + num_pivots). This halves the number of passes over the data compared to the two-filter approach.

A custom barrier implementation using `pthread_mutex_t` and `pthread_cond_t` was used since macOS does not provide `pthread_barrier_t`. Correctness is verified by checking both partition ordering and a multiset hash so the output still matches the input values independent of order.

## Results

### Part 1: Sequential Partition Execution Times

| Array Size | Time (ms) |
|------------|-----------|
| 1K         | 0.0008    |
| 10K        | 0.0079    |
| 100K       | 0.0783    |
| 1M         | 0.8700    |
| 10M        | 8.2428    |

### Part 2: Two-Filter Parallel -- Execution Times (ms)

| Size | T=1    | T=2    | T=4    | T=8    | T=16   | T=32   |
|------|--------|--------|--------|--------|--------|--------|
| 1K   | 0.0384 | 0.0840 | 0.2252 | 0.3703 | 0.6910 | 1.3462 |
| 10K  | 0.0868 | 0.1060 | 0.2773 | 0.4378 | 1.0147 | 1.6203 |
| 100K | 0.4398 | 0.2973 | 0.3617 | 0.5696 | 0.7695 | 1.2689 |
| 1M   | 4.3968 | 2.6614 | 5.7411 | 3.4985 | 2.5747 | 3.4097 |
| 10M  | 45.033 | 24.877 | 22.332 | 25.976 | 22.433 | 19.665 |

### Part 2: Two-Filter Parallel -- Speedup (vs sequential)

| Size | T=1  | T=2  | T=4  | T=8  | T=16 | T=32 |
|------|------|------|------|------|------|------|
| 1K   | 0.02 | 0.01 | 0.00 | 0.00 | 0.00 | 0.00 |
| 10K  | 0.09 | 0.07 | 0.03 | 0.02 | 0.01 | 0.00 |
| 100K | 0.18 | 0.26 | 0.22 | 0.14 | 0.10 | 0.06 |
| 1M   | 0.20 | 0.33 | 0.15 | 0.25 | 0.34 | 0.26 |
| 10M  | 0.18 | 0.33 | 0.37 | 0.32 | 0.37 | 0.42 |

### Part 3: Single-Filter Parallel -- Execution Times (ms)

| Size | T=1    | T=2    | T=4    | T=8    | T=16   | T=32   |
|------|--------|--------|--------|--------|--------|--------|
| 1K   | 0.0309 | 0.0680 | 0.1133 | 0.3442 | 0.7025 | 1.2860 |
| 10K  | 0.0783 | 0.1581 | 0.1510 | 0.2416 | 0.4490 | 0.8393 |
| 100K | 0.2126 | 0.1525 | 0.2961 | 0.3931 | 0.5323 | 0.9390 |
| 1M   | 2.1310 | 1.5297 | 3.1847 | 2.2470 | 1.7199 | 2.3897 |
| 10M  | 21.185 | 17.268 | 11.879 | 18.782 | 13.955 | 10.911 |

### Part 3: Single-Filter Parallel -- Speedup (vs sequential)

| Size | T=1  | T=2  | T=4  | T=8  | T=16 | T=32 |
|------|------|------|------|------|------|------|
| 1K   | 0.03 | 0.01 | 0.01 | 0.00 | 0.00 | 0.00 |
| 10K  | 0.10 | 0.05 | 0.05 | 0.03 | 0.02 | 0.01 |
| 100K | 0.37 | 0.51 | 0.26 | 0.20 | 0.15 | 0.08 |
| 1M   | 0.41 | 0.57 | 0.27 | 0.39 | 0.51 | 0.36 |
| 10M  | 0.39 | 0.48 | 0.69 | 0.44 | 0.59 | 0.76 |

## Analysis

**Sequential Performance:** Execution time scales linearly with array size, as confirmed by the log-log plot showing a slope close to 1.

**Parallel Performance:** Speedup relative to the sequential implementation is below 1.0 for all configurations. This is expected for several reasons:

1. **Algorithmic overhead:** The filter-based approach requires multiple passes over the data (6 passes for two-filter, 3-4 for single-filter) versus the single pass of the sequential version. Even with 1 thread, the parallel versions are 4-6x slower.

2. **Memory bandwidth bottleneck:** Partitioning is a memory-bound operation. On this Apple Silicon system, a single thread can nearly saturate the memory bandwidth for streaming access patterns. Additional threads compete for the same memory bus.

3. **Thread and synchronization overhead:** Thread creation, barrier synchronization (10 barriers for two-filter, 5 for single-filter), and cache coherence traffic all add overhead that dominates for smaller array sizes.

**Key observations:**
- For small arrays (1K-10K), thread overhead completely dominates; more threads = slower.
- For large arrays (10M), both parallel versions show improvement with more threads up to the memory bandwidth limit.
- The single-filter approach consistently outperforms the two-filter approach because it performs roughly half the memory traffic (one scan pass vs two). At 10M, single-filter achieves 0.76x speedup (T=32) vs two-filter's 0.42x (T=32).

## Conclusion

The parallel filter-based partition does not achieve speedup > 1x over the sequential single-pass partition because the sequential version is already memory-bandwidth optimal (one pass), while the filter decomposition requires multiple passes. The single-filter approach is clearly superior to two-filter due to fewer memory passes. In a full parallel quicksort, the parallel partition enables parallelism at every recursion level, which can yield overall speedup even if individual partition steps are slower than the sequential baseline.
