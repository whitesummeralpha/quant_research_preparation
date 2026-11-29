# Deep Learning Statistical Arbitrage replication

Independent research project based on Guijarro-Ordonez, Pelger and Zanotti's *Deep Learning Statistical Arbitrage*. The question is whether their learned trading policy adds net value over a simple mean-reversion rule when both use the same rolling PCA residuals and tradeable universe.

## Project layout

| Path | Purpose |
| --- | --- |
| [SPEC.md](SPEC.md) | Research question, replication scope and validation criteria |
| [reference/](reference/README.md) | Upstream provenance and pinned authors' code |
| [configs/](configs/README.md) | Experiment parameters and reproducibility requirements |
| [data/](data/README.md) | Input contract, provenance and local datasets |
| [notebooks/](notebooks/README.md) | Exploratory analysis and review |
| [src/dlsa_replication/](src/dlsa_replication/README.md) | Our independent implementation |
| [tests/](tests/README.md) | Statistical and financial correctness checks |
| [results/](results/README.md) | Reproducible summaries and diagnostics |

## Start here

From the repository root, fetch the authors' code into this project:

```sh
git submodule update --init -- research_workspace/projects/dlsa_replication/reference/dlsa-public
```

Use the [project specification](SPEC.md) to scope our first pass. The scaffold is in place. Implementation begins with the data contract and PCA residual baseline.
