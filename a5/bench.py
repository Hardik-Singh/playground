#!/usr/bin/env python3
"""
Generate tables and plots for Assignment 5.
Reads CSV output from the three partitioning programs.
"""
import subprocess
import sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

SIZES = [1024, 10240, 102400, 1048576, 10485760]
SIZE_LABELS = ['1K', '10K', '100K', '1M', '10M']
THREADS = [1, 2, 4, 8, 16, 32]

def run_and_parse_seq():
    out = subprocess.check_output(['./seq_partition']).decode().strip().split('\n')
    results = {}
    for line in out[1:]:  # skip header
        parts = line.split(',')
        n = int(parts[0])
        t = float(parts[1])
        results[n] = t
    return results

def run_and_parse_par(prog):
    out = subprocess.check_output([f'./{prog}']).decode().strip().split('\n')
    results = {}
    for line in out[1:]:  # skip header
        parts = line.split(',')
        n, threads, t = int(parts[0]), int(parts[1]), float(parts[2])
        results[(n, threads)] = t
    return results

def parse_csv(text):
    """Parse CSV text (from pre-collected output)."""
    lines = text.strip().split('\n')
    results = {}
    for line in lines:
        if line.startswith('n,') or line.startswith('==='):
            continue
        parts = line.split(',')
        if len(parts) == 2:
            results[int(parts[0])] = float(parts[1])
        elif len(parts) == 3:
            results[(int(parts[0]), int(parts[1]))] = float(parts[2])
    return results

def print_seq_table(seq):
    print("\n=== Part 1: Sequential Partition Times ===")
    print(f"{'Size':<12} {'Time (ms)':<12}")
    print("-" * 24)
    for n, label in zip(SIZES, SIZE_LABELS):
        print(f"{label:<12} {seq[n]:<12.4f}")

def print_par_table(par, seq, title):
    print(f"\n=== {title}: Execution Times (ms) ===")
    header = f"{'Size':<10}" + "".join(f"{'T=' + str(t):<10}" for t in THREADS)
    print(header)
    print("-" * len(header))
    for n, label in zip(SIZES, SIZE_LABELS):
        row = f"{label:<10}"
        for t in THREADS:
            row += f"{par[(n, t)]:<10.4f}"
        print(row)

    print(f"\n=== {title}: Speedup (vs sequential) ===")
    print(header)
    print("-" * len(header))
    for n, label in zip(SIZES, SIZE_LABELS):
        row = f"{label:<10}"
        for t in THREADS:
            speedup = seq[n] / par[(n, t)]
            row += f"{speedup:<10.2f}"
        print(row)

def plot_seq(seq):
    fig, ax = plt.subplots(figsize=(8, 5))
    ns = SIZES
    times = [seq[n] for n in ns]
    ax.loglog(ns, times, 'bo-', linewidth=2, markersize=8)
    ax.set_xlabel('Array Size (n)', fontsize=12)
    ax.set_ylabel('Execution Time (ms)', fontsize=12)
    ax.set_title('Part 1: Sequential Partition - Log-Log Plot', fontsize=14)
    ax.grid(True, which='both', linestyle='--', alpha=0.5)
    ax.set_xticks(ns)
    ax.set_xticklabels(SIZE_LABELS)
    plt.tight_layout()
    plt.savefig('plot_seq.png', dpi=150)
    print("\nSaved plot_seq.png")

def plot_speedup(par, seq, title, filename):
    fig, ax = plt.subplots(figsize=(8, 5))
    for n, label in zip(SIZES, SIZE_LABELS):
        speedups = [seq[n] / par[(n, t)] for t in THREADS]
        ax.plot(THREADS, speedups, 'o-', label=label, linewidth=2, markersize=6)

    ax.plot(THREADS, THREADS, 'k--', alpha=0.3, label='Linear speedup')
    ax.set_xlabel('Thread Count', fontsize=12)
    ax.set_ylabel('Speedup', fontsize=12)
    ax.set_title(f'{title}: Speedup vs Thread Count', fontsize=14)
    ax.legend(fontsize=10)
    ax.grid(True, linestyle='--', alpha=0.5)
    ax.set_xticks(THREADS)
    plt.tight_layout()
    plt.savefig(filename, dpi=150)
    print(f"Saved {filename}")

def main():
    if len(sys.argv) > 1 and sys.argv[1] == '--from-files':
        # Read from saved output files
        with open('seq_output.csv') as f:
            seq = parse_csv(f.read())
        with open('two_output.csv') as f:
            two = parse_csv(f.read())
        with open('single_output.csv') as f:
            single = parse_csv(f.read())
    else:
        print("Running benchmarks (this may take a few minutes)...")
        seq = run_and_parse_seq()
        two = run_and_parse_par('par_partition_two')
        single = run_and_parse_par('par_partition_single')

    print_seq_table(seq)
    print_par_table(two, seq, "Part 2: Two-Filter Parallel")
    print_par_table(single, seq, "Part 3: Single-Filter Parallel")

    plot_seq(seq)
    plot_speedup(two, seq, "Part 2: Two-Filter Parallel", "plot_two_filter.png")
    plot_speedup(single, seq, "Part 3: Single-Filter Parallel", "plot_single_filter.png")

if __name__ == '__main__':
    main()
