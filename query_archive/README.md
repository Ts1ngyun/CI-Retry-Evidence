# Choosing what to retain for known test-selection comparisons

The producer already has rich outcomes. Both sides know the exact recovery count, terminal XML inventory, feature semantics and the same policy masks for every job. The question is the incremental message for nine known comparisons (six basis coordinates), and what remains identifiable when one budget is withheld. These conventions follow the earlier fixed-list cost study, which scores binary failure/recovery and lets all nonfailed XML rows be potential recovery sites. The engineer CLI separately treats unsupported/partial chains as uncertain and uses a different pair of lists.

| Code | Sum of per-job bound (bits) | Byte-aligned payload | Total raw packet bytes | Total per-job zlib level 6 |
|---|---:|---:|---:|---:|
| Joint answer | 40 | 7 | 1,407 | 1,617 |
| Enumerated recovery identities | 95 | 18 | 1,418 | 1,628 |
| Six independently packed coordinate ranks | 108 | 18 | 1,418 | 1,628 |

The per-job 70-byte header includes version, mode, count, base digest and selection-table digest. A fixed-format six-byte direct answer for each nonzero-count job uses 42 payload bytes across seven such jobs. Its simplicity helps explain the timing: local median CPU for encoding and decoding the complete panel after parsing was 0.029 ms for direct, 0.052 ms for identities and 0.933 ms for joint enumeration (15 trials). Allocations peaked at 3,612, 4,756 and 37,198 Python bytes respectively. Parsing, acquisition and transfer are excluded. The identity code supports future arbitrary lists. A single global answer for a window or a mixed streaming code would have different costs.

All nine held-out intervals narrowed, but every interval allowed at least two decisions under the original convention. Fixing the same 975 structural skips to zero (their rich rows contained no recorded failure) certified three of nine strictly negative comparisons and yielded 35 joint, 91 identity and 80 coordinate bits. This extra assumption is configuration-dependent. See the [sensitivity](skip_zero/results.json); append `--skip-zero` and change the output directory when extracting its inputs. An identity-only archive without separate policy-table attestation needs no selection-table digest. Omitting that field from each identity packet reduces 1,418 bytes to 778; compare like authentication contracts. The transfer criterion and its assumptions are in [the proof](theorem.md). Separate the general existence of two incompatible completions from the actual observed answer. See the [frozen design](protocol.md), [all queries](results.json) and [packet lengths](packet_sizes.json).

From the archive root use Python 3.12:
```sh
python3 query_archive/check.py
python3 query_archive/study.py
out_dir=$(mktemp -d)
python3 query_archive/extract.py "$nightly_work" "$out_dir"
cmp "$out_dir/histograms.json" query_archive/histograms.json
cmp "$out_dir/packet_sizes.json" query_archive/packet_sizes.json
python3 query_archive/benchmark.py "$nightly_work"
```

The optional source replay takes the populated scratch directory made by the nightly study, or the extracted private baseline. Timings may vary across machines. Use the source-pinned acquisition instructions in [Data availability](../DATA-AVAILABILITY.md).

**Can the XML itself supply the answer?** A producer can check a configuration-specific marker against the rich recovery identities. If the two sets agree, one of the existing mode values tells the reader to reconstruct from XML. Otherwise the producer stores a normal identity payload. Both paths recover arbitrary future queries. On the 20 paired jobs the marker matched all 11 recoveries, yielding 1,400 bytes and zero additional payload, also attainable with verified-marker joint coding. The eleven-byte fixed-code difference disappears in this adaptive comparison. Backfilling still reads the rich files, and the decoder must retain the full XML. The marker alone can fail in other configurations. Run `python3 query_archive/marker_baseline.py "$nightly_work"` for the source comparison, or omit the directory for the 512 round-trip controls (480 fallback). [Packet experiment](marker_results.json)

Of the three negative held-out signs under the skip-zero assumption, the exact count alone establishes one. The other two also require the stored answers for the other budgets.

All 27 preselected two-contrast bases were also enumerated. The best coordinate basis required 91 bits and 15 byte-aligned payload bytes. Allowing a single codeword across jobs changes the joint worst-case width to 38 bits and removes independent per-job decoding. [Basis comparison](basis.json) · [Enumerator](basis.py)
