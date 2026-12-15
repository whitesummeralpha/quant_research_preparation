# Harsh’s study log

## Day 1 · Chapter 1 · Example 1.1

Start with the preface and pp. 1–21. Compare Example 6.1 on p. 138.

A signal calculated from a close cannot earn the return that ended at that close. Under the book exercise’s close-fill assumption, it first participates in the following interval. In live trading, verify whether that fill is feasible.

With a two-bar lookback, compare each close with the close two rows earlier. A rise contributes +0.5 and a fall contributes −0.5 to exposure for the next two intervals. A tie contributes zero. Add the active contributions.

| Close | Signal | Exposure after close | Gross return earned into close |
| --- | --- | --- | --- |
| 100 | 0 | 0 | 0 |
| 103 | 0 | 0 | 0 |
| 102 | ? | ? | ? |
| 106 | ? | ? | ? |
| 105 | ? | ? | ? |

Predict the table before running the [accounting test](tests/test_example_01_01.py). Then follow the [demo](README.md) and compare the three p-values at zero and five basis points.

## Record for each example

- Pages and textbook claim
- Input data, dates, parameters and code revision
- MATLAB operation and Python equivalent
- Hand calculation and test result
- Observed result, historical comparison and outstanding differences
- Explain from memory and record the next exercise
