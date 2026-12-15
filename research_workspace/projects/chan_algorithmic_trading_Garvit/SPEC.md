# Study specification

## Scope and evidence

Use the eight chapters and 26 numbered examples in the 2013 Wiley edition of Ernest P. Chan's *Algorithmic Trading*. Implement the numerical examples independently in Python and compare their behavior with the printed MATLAB and reported results. The [checklist](EXAMPLES.md) records the validation target for each example. [Book on Drive](https://drive.google.com/file/d/1M3gF2DNeqx8qBnZb9-7nhmoBcStZWciz/view)

## Method and portfolio accounting

For each example, identify the required data, when each input is available, how the position is sized, and which price interval earns P&L. Keep any adjustments for trading costs or alternative statistical assumptions explicit. Use project-local code for the book calculations and check their accounting on small cases with hand-computed answers.

## Validation

Run exercises with deterministic fixtures before attempting historical reproduction. Record sample dates, parameters, costs, data sources and any discrepancies with the book. For the final comparison, freeze parameters before the holdout period and report gross and net performance.

## Feasibility

The [data notes](data/README.md) record source and access information. Historical comparisons depend on access to matching inputs. The Example 1.1 synthetic demo uses IID empirical resampling for the second test. The book's fitted Pearson null is a separate replication item.
