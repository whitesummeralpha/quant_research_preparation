"""Walk-forward pilot for small-shareholder category demand."""
import csv
from math import exp, log
from pathlib import Path
from statistics import mean, median, pstdev


def features(row):
    return log(float(row["offer_price"])), log(int(row["offered_shares"]))


def target(row):
    return log(int(row["small_tendered"]) / int(row["offered_shares"]))


def fit_ridge(rows, penalty=4.0):
    """Fit ridge with two standardized features and an unpenalized intercept."""
    columns = list(zip(*(features(row) for row in rows)))
    centers = [mean(col) for col in columns]
    scales = [pstdev(col) or 1.0 for col in columns]
    x, z = [[(v - c) / s for v in col] for col, c, s in zip(columns, centers, scales)]
    y = [target(row) for row in rows]
    intercept = mean(y)
    yy = [v - intercept for v in y]
    dot = lambda a, b: sum(v * w for v, w in zip(a, b))
    a, b, d = dot(x, x) + penalty, dot(x, z), dot(z, z) + penalty
    u, v = dot(x, yy), dot(z, yy)
    determinant = a * d - b * b
    coefficients = [(d * u - b * v) / determinant, (a * v - b * u) / determinant]

    def predict(row):
        return intercept + sum(
            weight * (value - center) / scale
            for weight, value, center, scale in zip(coefficients, features(row), centers, scales)
        )

    return predict


def walk_forward(rows, minimum_train=4):
    for row in sorted(rows, key=lambda item: item["record_date"]):
        train = [past for past in rows if past["results_date"] < row["record_date"]]
        if len(train) < minimum_train:
            continue
        predicted = fit_ridge(train)(row)
        yield row, len(train), target(row), predicted, median(map(target, train))


def main():
    path = Path(__file__).parent / "data/acceptance_pilot.csv"
    with path.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    results = list(walk_forward(rows))
    print("Small-shareholder valid tenders / total offer shares (demand multiples)")
    for row, n, actual, model, baseline in results:
        print(f"{row['symbol']:12s} train={n} actual={exp(actual):.3f}x "
              f"ridge={exp(model):.3f}x historical median={exp(baseline):.3f}x")
    print(f"MAE in log demand | ridge={mean(abs(a-m) for _, _, a, m, _ in results):.3f} "
          f"| median={mean(abs(a-b) for _, _, a, _, b in results):.3f}")


if __name__ == "__main__":
    main()
