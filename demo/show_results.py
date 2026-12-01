"""Replay the two held-out result summaries; this does not run a simulation."""

from __future__ import annotations

import matplotlib.pyplot as plt

if __package__:
    from .results_data import CASES, CANDIDATE_CROSSING_SECONDS, RESULTS, WARNING_COUNTS
else:
    from results_data import CASES, CANDIDATE_CROSSING_SECONDS, RESULTS, WARNING_COUNTS


def main() -> None:
    print("Offline replay of the two values summarized in README.md.")
    print("No API call or MATLAB/Simulink run is performed.")
    for metric, series in RESULTS.items():
        print(f"\n{metric}")
        for index, case in enumerate(CASES):
            print(
                f"  {case}: candidate={series['candidate'][index]:.5f}, "
                f"NNLS={series['NNLS'][index]:.5f}"
            )
    print("\nCandidate first 1% crossing (s):")
    for index, case in enumerate(CASES):
        print(f"  {case}: {CANDIDATE_CROSSING_SECONDS[index]:.6f}")
    print("Warning counts (candidate / NNLS):")
    for index, case in enumerate(CASES):
        print(
            f"  {case}: {WARNING_COUNTS['candidate'][index]} / "
            f"{WARNING_COUNTS['NNLS'][index]}"
        )

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8), constrained_layout=True)
    colors = {"candidate": "#1BA6A6", "NNLS": "#F3A64A"}
    x = list(range(len(CASES)))
    width = 0.34
    for ax, (metric, series) in zip(axes, RESULTS.items()):
        for offset, (name, values) in enumerate(series.items()):
            ax.bar(
                [item + (offset - 0.5) * width for item in x],
                values,
                width,
                label=name,
                color=colors[name],
                zorder=3,
            )
        ax.set_title(metric, fontsize=11, weight="bold")
        ax.set_xticks(x, CASES)
        ax.grid(axis="y", alpha=0.25, zorder=0)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Value as reported (unit scaling unverified)")
    axes[1].set_ylabel("Value as reported; not energy loss")
    axes[1].legend(frameon=False)
    fig.suptitle("Two held-out Simulink cases — project summary values", weight="bold")
    fig.text(
        0.5,
        -0.02,
        "Pilot only (n=2). Raw run files are absent; evaluator outputs fractional SOC differences.",
        ha="center",
        fontsize=8,
    )
    if "agg" in plt.get_backend().lower():
        plt.close(fig)
    else:
        plt.show()


if __name__ == "__main__":
    main()
