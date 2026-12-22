import json
import sys
from pathlib import Path
from collections import defaultdict

import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns
import yaml

sns.set_theme(context='paper',
              style='ticks',
              palette='deep',
              font='sans-serif',
              font_scale=1.25,
              color_codes=True,
              rc={
                  "axes.spines.right": False,
                  "axes.spines.top": False,
                  "figure.constrained_layout.use": True,
                  "figure.dpi": 300,
                  "font.sans-serif": ["Helvetica"],
                  "legend.frameon": True,
                  "legend.fancybox": True,
                  "lines.linewidth": 2.0,
                  "savefig.transparent": True,
                  "text.usetex": True
                 }
             )


def load_chains(
    graph_name: str,
    data_dir: Path,
    model: str,
    order: int,
    chains_cfg: dict,
    initial_assortativity: float,
) -> dict[float, list[np.ndarray]] | None:
    """
    Load all chains for a given (model, order), prepend the initial
    assortativity, and group them by fraction-to-shuffle.

    Returns a dict mapping each distinct fraction-to-shuffle value to the
    list of chain arrays sharing that value, or None if no files were found.
    """
    groups: dict[float, list[np.ndarray]] = defaultdict(list)

    for chain, chain_cfg in chains_cfg.items():
        fname = (
            data_dir / "mixing-times" / "assortativity"
            / f"{graph_name}-mixing-times-samples-{model}-k{order:02}-{chain:02}-assortativity.txt"
        )
        if not fname.exists():
            print(f"Warning: file not found, skipping: {fname}")
            continue
        values = np.insert(np.loadtxt(fname), 0, initial_assortativity)
        fts = chain_cfg["fraction-to-shuffle"]
        groups[fts].append(values)

    if not groups:
        return None

    return dict(groups)


def gelman_rubin(chains: np.ndarray) -> float:
    """
    Compute the Gelman-Rubin statistic (R-hat).

    Parameters
    ----------
    chains : ndarray, shape (m, n)
        m chains of length n.

    Returns
    -------
    Rhat : float
    """
    m, n = chains.shape
    chain_means = np.mean(chains, axis=1)
    chain_vars  = np.var(chains, axis=1, ddof=1)
    grand_mean  = np.mean(chain_means)
    B           = n * np.var(chain_means, ddof=1)
    W           = np.mean(chain_vars)
    var_hat     = ((n - 1) / n) * W + B / n
    return np.sqrt(var_hat / W)


def compute_rhat_vs_fraction(
    series: list[np.ndarray],
    fts: float,
    start: int = 20,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Compute R-hat for a group of chains sharing the same fraction-to-shuffle
    `fts`, at each iteration t = start, ..., max_length, using only the
    chains long enough to provide t samples.

    Returns (x_rhat, rhats) where both arrays have one entry per iteration.
    Stops early if fewer than 2 chains remain available at iteration t.
    """
    max_len = max(len(s) for s in series)

    x_out = []
    rhats  = []

    for t in range(start, max_len + 1):
        active = np.array([s[:t] for s in series if len(s) >= t])
        if active.shape[0] < 2:
            break
        x_out.append(fts * (t - 1))
        rhats.append(gelman_rubin(active))

    return np.array(x_out), np.array(rhats)


if __name__ == "__main__":

    graph_name = sys.argv[1]

    root       = Path(__file__).parent.parent.parent
    base_dir   = root / "data" / "graphs" / graph_name
    data_dir   = root / "data" / "raw-results" / graph_name

    params_path = base_dir / f"{graph_name}-params.yml"
    if not params_path.exists():
        raise FileNotFoundError(f"File not found: {params_path}")
    with open(params_path, "r") as params_f:
        params = yaml.safe_load(params_f)

    info_path = base_dir / f"{graph_name}-info.json"
    if not info_path.exists():
        raise FileNotFoundError(f"File not found: {info_path}")
    with open(info_path, "r") as info_f:
        info = json.load(info_f)

    initial_assortativity = info["properties"]["assortativity"]

    pdf_dir = Path(f"../../data/graphs/{graph_name}/mixing-times/figures/pdf")
    pdf_dir.mkdir(parents=True, exist_ok=True)

    models_cfg = params["mixing-times"]["simulations"]["models"]
    figures_cfg = params["mixing-times"]["figures"]["assortativity-each-model-all-chains"]["models"]

    for model, orders in models_cfg.items():
        for order, cfg in orders.items():
            burn_in = figures_cfg[model][order]["burn-in"]
            end     = figures_cfg[model][order]["plot-right-limit"]

            groups = load_chains(
                graph_name, data_dir, model, order,
                cfg["chains"], initial_assortativity,
            )
            if groups is None:
                print(f"Warning: no chain data found for ({model}, {order}), skipping.")
                continue

            fig, ax = plt.subplots(figsize=(12, 6))

            palette = sns.color_palette()
            for i, (fts, series) in enumerate(sorted(groups.items())):
                x_rhat, rhats = compute_rhat_vs_fraction(series, fts)

                mask = x_rhat <= end
                x_rhat, rhats = x_rhat[mask], rhats[mask]

                if len(x_rhat) == 0:
                    print(f"Warning: no R-hat values within plot limits for "
                          f"({model}, {order}), fts={fts}. Skipping curve.")
                    continue

                color = palette[i % len(palette)]
                label = fr"{model.upper()} ($k = {order}$, $\delta = {fts}$)"
                ax.plot(x_rhat, rhats, c=color, lw=1.0, label=label)

            ax.axhline(1.01, c="red",    lw=1.0, ls="--", label=r"$\hat{R} = 1.01$")
            ax.axhline(1.05, c="orange", lw=1.0, ls="--", label=r"$\hat{R} = 1.05$")

            label = rf"burn in ({burn_in})"
            ax.axvline(burn_in, c="#636363", lw=1.5, ls="--", label=label)

            ax.legend()
            ax.set_xlabel(r"number of attempted swaps (as a fraction of the number of edges)")
            ax.set_ylabel(r"Gelman-Rubin $\hat{R}$")

            fig.savefig(pdf_dir / f"{graph_name}-gelman-rubin-{model}-{order:02}.pdf")
            plt.close(fig)
