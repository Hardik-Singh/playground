CC = gcc
CFLAGS = -O2 -Wall -Wextra -pthread
LDFLAGS = -pthread

all: seq_partition par_partition_two par_partition_single

seq_partition: seq_partition.c
	$(CC) $(CFLAGS) -o $@ $<

par_partition_two: par_partition_two.c
	$(CC) $(CFLAGS) -o $@ $<

par_partition_single: par_partition_single.c
	$(CC) $(CFLAGS) -o $@ $<

clean:
	rm -f seq_partition par_partition_two par_partition_single

.PHONY: all clean
