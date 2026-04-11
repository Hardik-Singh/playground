#!/usr/bin/env python3
"""Generate a single submission PDF with report, tables, plots, and code."""
import csv
import os
import textwrap
from fpdf import FPDF

BASE = os.path.dirname(os.path.abspath(__file__))

# ── Data ──────────────────────────────────────────────────────────────────────

SIZE_MAP = {
    1024: "1K",
    10240: "10K",
    102400: "100K",
    1048576: "1M",
    10485760: "10M",
}
SIZES = ["1K", "10K", "100K", "1M", "10M"]
THREADS = [1, 2, 4, 8, 16, 32]


def load_seq_data():
    rows = []
    seq_dict = {}
    with open(os.path.join(BASE, "seq_output.csv"), newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            size = SIZE_MAP[int(row["n"])]
            time_ms = float(row["time_ms"])
            rows.append((size, f"{time_ms:.4f}"))
            seq_dict[size] = time_ms
    rows.sort(key=lambda item: SIZES.index(item[0]))
    return rows, seq_dict


def load_parallel_data(filename):
    table = {size: {} for size in SIZES}
    with open(os.path.join(BASE, filename), newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            size = SIZE_MAP[int(row["n"])]
            threads = int(row["threads"])
            table[size][threads] = float(row["time_ms"])
    return table


SEQ_DATA, SEQ_DICT = load_seq_data()
TWO_TIMES = load_parallel_data("two_output.csv")
SINGLE_TIMES = load_parallel_data("single_output.csv")

def speedup_row(times_row, size):
    seq_t = SEQ_DICT[size]
    return [f"{seq_t / t:.2f}" for t in times_row]


def time_row(table, size):
    return [f"{table[size][threads]:.4f}" for threads in THREADS]


# ── PDF class ─────────────────────────────────────────────────────────────────

class PDF(FPDF):
    def header(self):
        if self.page_no() == 1:
            self.set_font("Helvetica", "B", 16)
            self.cell(0, 10, "CS 377P Assignment 5: Parallel Partitioning", new_x="LMARGIN", new_y="NEXT", align="C")
            self.set_font("Helvetica", "", 10)
            self.cell(0, 6, "Hardik Singh", new_x="LMARGIN", new_y="NEXT", align="C")
            self.ln(4)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.cell(0, 10, f"Page {self.page_no()}/{{nb}}", align="C")

    def section(self, title):
        self.set_font("Helvetica", "B", 13)
        self.cell(0, 8, title, new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def subsection(self, title):
        self.set_font("Helvetica", "B", 11)
        self.cell(0, 7, title, new_x="LMARGIN", new_y="NEXT")
        self.ln(1)

    def body_text(self, text):
        self.set_font("Helvetica", "", 9.5)
        self.multi_cell(0, 5, text)
        self.ln(2)

    def add_table(self, headers, rows, col_widths=None):
        if col_widths is None:
            w = (self.w - 2 * self.l_margin) / len(headers)
            col_widths = [w] * len(headers)
        # Header
        self.set_font("Helvetica", "B", 8.5)
        for i, h in enumerate(headers):
            self.cell(col_widths[i], 6, h, border=1, align="C")
        self.ln()
        # Rows
        self.set_font("Courier", "", 8)
        for row in rows:
            for i, val in enumerate(row):
                self.cell(col_widths[i], 5.5, str(val), border=1, align="C")
            self.ln()
        self.ln(3)

    def ensure_space(self, height):
        if self.get_y() + height > self.h - self.b_margin:
            self.add_page()

    def add_code(self, title, filepath):
        self.add_page()
        self.subsection(title)
        self.set_font("Courier", "", 7)
        with open(filepath, "r") as f:
            for line in f:
                line = line.rstrip("\n") or " "
                wrapped = textwrap.wrap(
                    line,
                    width=104,
                    replace_whitespace=False,
                    drop_whitespace=False,
                ) or [" "]
                for segment in wrapped:
                    if self.get_y() > self.h - 20:
                        self.add_page()
                        self.set_font("Courier", "", 7)
                    self.cell(0, 3.5, segment, new_x="LMARGIN", new_y="NEXT")
        self.ln(3)


# ── Build PDF ─────────────────────────────────────────────────────────────────

pdf = PDF()
pdf.alias_nb_pages()
pdf.set_auto_page_break(auto=True, margin=20)
pdf.add_page()

# ── Report section ────────────────────────────────────────────────────────────

pdf.section("1. Approach")

pdf.body_text(
    "This assignment implements three versions of the Quicksort partitioning step: "
    "sequential, parallel with two filters, and parallel with a single filter. All use "
    "median-of-three pivot selection and allocate a new output array. Element type is long; "
    "input follows the pattern [1, -2, 3, -4, 5, ...]."
)

pdf.subsection("Sequential (Part 1)")
pdf.body_text(
    "A single-pass partition scans the input, placing elements less than the pivot at "
    "the front and greater than the pivot at the back of the output array, then fills "
    "the gap with pivot copies. Runs in O(n) time."
)

pdf.subsection("Two-Filter Parallel (Part 2)")
pdf.body_text(
    "The partition is decomposed into two filter operations. Each filter has three "
    "parallel phases: (1) Map -- each thread computes a boolean mask (input[i] < pivot "
    "or input[i] > pivot) for its chunk. (2) Parallel Prefix Sum (Scan) -- each thread "
    "computes a local exclusive prefix sum of its chunk, writes a partial sum to shared "
    "memory, thread 0 computes inter-chunk offsets, then all threads add their offsets. "
    "(3) Scatter -- each thread writes qualifying elements to their computed positions. "
    "The first filter collects elements < pivot, the second collects elements > pivot, "
    "placing them at positions [n - total_greater, n). Pivots fill the gap between. "
    "Barriers synchronize all phases (10 total)."
)

pdf.subsection("Single-Filter Parallel (Part 3)")
pdf.body_text(
    "Only one filter pass is needed. All pivot copies are first removed from the working "
    "array. The map phase marks elements < pivot. After the scan, scatter places < pivot "
    "elements at position scan[i] (from the left) and > pivot elements at position "
    "total_less + num_pivots + (i - scan[i]) (from the right). Pivots fill positions "
    "[total_less, total_less + num_pivots). This halves memory passes vs two-filter. "
    "Uses 5 barriers total."
)

pdf.body_text(
    "A custom barrier using pthread_mutex_t and pthread_cond_t was implemented since "
    "macOS does not provide pthread_barrier_t. Correctness is verified by checking both "
    "partition ordering and a multiset hash so the output still matches the input values "
    "independent of order."
)

# ── Tables ────────────────────────────────────────────────────────────────────

pdf.section("2. Results")

pdf.subsection("Part 1: Sequential Partition Execution Times")
pdf.add_table(
    ["Array Size", "Time (ms)"],
    SEQ_DATA,
    col_widths=[40, 40],
)

# --- Plot ---
pdf.ensure_space(90)
pdf.subsection("Part 1: Log-Log Plot")
plot_path = os.path.join(BASE, "plot_seq.png")
img_w = 120
x_center = (pdf.w - img_w) / 2
pdf.image(plot_path, x=x_center, w=img_w)
pdf.ln(5)

# --- Two-filter times ---
pdf.subsection("Part 2: Two-Filter Parallel -- Execution Times (ms)")
headers = ["Size"] + [f"T={t}" for t in THREADS]
rows = [[s] + time_row(TWO_TIMES, s) for s in SIZES]
cw = [18] + [27] * 6
pdf.add_table(headers, rows, col_widths=cw)

# --- Two-filter speedup ---
pdf.subsection("Part 2: Two-Filter Parallel -- Speedup (vs sequential)")
rows_sp = [[s] + speedup_row([TWO_TIMES[s][t] for t in THREADS], s) for s in SIZES]
pdf.add_table(headers, rows_sp, col_widths=cw)

# --- Two-filter plot ---
pdf.ensure_space(90)
pdf.subsection("Part 2: Speedup Plot")
plot_path = os.path.join(BASE, "plot_two_filter.png")
pdf.image(plot_path, x=x_center, w=img_w)
pdf.ln(5)

# --- Single-filter times ---
pdf.add_page()
pdf.subsection("Part 3: Single-Filter Parallel -- Execution Times (ms)")
rows = [[s] + time_row(SINGLE_TIMES, s) for s in SIZES]
pdf.add_table(headers, rows, col_widths=cw)

# --- Single-filter speedup ---
pdf.subsection("Part 3: Single-Filter Parallel -- Speedup (vs sequential)")
rows_sp = [[s] + speedup_row([SINGLE_TIMES[s][t] for t in THREADS], s) for s in SIZES]
pdf.add_table(headers, rows_sp, col_widths=cw)

# --- Single-filter plot ---
pdf.ensure_space(90)
pdf.subsection("Part 3: Speedup Plot")
plot_path = os.path.join(BASE, "plot_single_filter.png")
pdf.image(plot_path, x=x_center, w=img_w)
pdf.ln(5)

# ── Analysis ──────────────────────────────────────────────────────────────────

pdf.section("3. Analysis")

pdf.body_text(
    "Sequential Performance: Execution time scales linearly with array size, as confirmed "
    "by the log-log plot showing a slope close to 1."
)

pdf.body_text(
    "Parallel Performance: Speedup relative to the sequential implementation is below 1.0 "
    "for all configurations. This is expected for several reasons:\n\n"
    "1) Algorithmic overhead: The filter-based approach requires multiple passes over the "
    "data (6 passes for two-filter, 3-4 for single-filter) versus the single pass of the "
    "sequential version. Even with 1 thread, the parallel versions are 4-6x slower.\n\n"
    "2) Memory bandwidth bottleneck: Partitioning is a memory-bound operation. On this "
    "Apple Silicon system, a single thread can nearly saturate the memory bandwidth for "
    "streaming access patterns. Additional threads compete for the same memory bus.\n\n"
    "3) Thread and synchronization overhead: Thread creation, barrier synchronization, and "
    "cache coherence traffic add overhead that dominates for smaller array sizes."
)

pdf.body_text(
    "Key observations:\n"
    "- For small arrays (1K-10K), thread overhead completely dominates; more threads = slower.\n"
    "- For large arrays (10M), both parallel versions improve with more threads up to the "
    "memory bandwidth limit.\n"
    "- The single-filter approach consistently outperforms the two-filter approach because it "
    "performs roughly half the memory traffic (one scan pass vs two). At 10M, single-filter "
    "achieves 0.76x speedup (T=32) vs two-filter's 0.42x."
)

pdf.section("4. Conclusion")
pdf.body_text(
    "The parallel filter-based partition does not achieve speedup > 1x over the sequential "
    "single-pass partition because the sequential version is already memory-bandwidth optimal "
    "(one pass), while the filter decomposition requires multiple passes. The single-filter "
    "approach is clearly superior to two-filter due to fewer memory passes. In a full parallel "
    "quicksort, the parallel partition enables parallelism at every recursion level, which can "
    "yield overall speedup even if individual partition steps are slower than the sequential "
    "baseline."
)

# ── Code listings ─────────────────────────────────────────────────────────────

pdf.add_code("Code: seq_partition.c", os.path.join(BASE, "seq_partition.c"))
pdf.add_code("Code: par_partition_two.c", os.path.join(BASE, "par_partition_two.c"))
pdf.add_code("Code: par_partition_single.c", os.path.join(BASE, "par_partition_single.c"))

# ── Save ──────────────────────────────────────────────────────────────────────

out_path = os.path.join(BASE, "assignment5_submission.pdf")
pdf.output(out_path)
print(f"PDF saved to: {out_path}")
