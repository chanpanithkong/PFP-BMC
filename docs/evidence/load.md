# Search speed (NFR-01)

22 December 2026, on a 4-core i7-1165G7 laptop that also ran the database, the load client and another project. 100
readers, 10,000 available lots, five minutes, about one second between a reader's searches, directly against the API.

**Passed: p95 185 ms, no failures in 28,602 searches.**

```
{
 "readers": 100,
 "available_lots": 10000,
 "seconds": 300,
 "pause_s": 1.0,
 "searches": 28602,
 "per_second": 95,
 "p50_ms": 18.0,
 "p95_ms": 184.7,
 "p99_ms": 399.8,
 "max_ms": 1166.4,
 "p95_ms_every_30_s": [
  306,
  212,
  78,
  138,
  35,
  84,
  62,
  199,
  105,
  381
 ],
 "answers": {
  "200": 28602
 }
}
```

An earlier five-minute run the same day **failed**: p95 1,857 ms and 33 failures in 20,150 searches. The server
restarted API processes that did not answer within 5 seconds while the laptop was busy, and kept stopping their
replacements. The limit is now 60 seconds. No process was restarted in the run above.

## After the district and commune lists

The formal run above predates the lists. That evening, with another project's database using more than one processor
core, one-minute runs of the code before and after the change took turns:

| Code | p95, first run | p95, second run |
|---|---|---|
| Before the lists | 1,529 ms | 2,590 ms |
| With the lists | 589 ms | 1,528 ms |

**All four missed the target**, so they show only that the lists did not slow search. No search failed with the lists.
One more run was dropped because its API container stopped before the test began; the cause was not found.
**To do:** repeat the five-minute run on a quiet machine, and on the real server.

## Query plans, shortened

```
Query plan, newest first:
          ->  Index Scan using ix_listing_public on listing l (actual time=0.029..0.048 rows=25 loops=1)
                ->  Index Scan using account_pkey on account a (actual time=0.003..0.003 rows=1 loops=25)
                      Index Cond: ((id)::text = (l.owner)::text)
  Execution Time: 0.371 ms
Query plan, word + province:
                ->  Bitmap Heap Scan on listing l (actual time=0.546..1.214 rows=32 loops=1)
                            ->  Bitmap Index Scan on ix_listing_place (actual time=0.053..0.053 rows=494 loops=1)
                                  Index Cond: ((province)::text = 'takeo'::text)
                            ->  Bitmap Index Scan on ix_listing_status (actual time=0.397..0.397 rows=10000 loops=1)
                                  Index Cond: ((status)::text = 'available'::text)
                      ->  Seq Scan on account a (actual time=0.027..0.069 rows=500 loops=1)
  Execution Time: 2.368 ms
Query plan, rare word:
                ->  Bitmap Heap Scan on listing l (actual time=2.245..2.246 rows=1 loops=1)
                      ->  Bitmap Index Scan on ix_listing_search (actual time=2.232..2.232 rows=1 loops=1)
                            Index Cond: (search ~~ '%lot 4321%'::text)
                ->  Seq Scan on account a (actual time=0.009..0.035 rows=335 loops=1)
  Execution Time: 2.471 ms
```
