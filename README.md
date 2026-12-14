# Towards Fully Automated Peer Review?

Code for the quantitative analysis of the paper:

> Juni Schindler, Goda Klumbytė, Matthew Fuller and Alexandre Bovet (2026). Towards Fully Automated Peer Review? Evidence from ICLR 2026 on How LLM Use Is Reshaping the Knowledge Politics of Peer Review Processes. arXiv: [2612.18410](https://arxiv.org/abs/2612.18410)

## Data

The data is not part of this repository. The notebooks read the following files from `data/`:

| File | Source |
|---|---|
| `submissions_pangram.csv`, `reviews_pangram.csv` | EditLens AI-detection labels of all ICLR 2026 submissions and reviews, provided by [Pangram Labs](https://www.pangram.com/). They can only be shared with the consent of Pangram Labs. |
| `decisions_papercopilot.csv` | `python scripts/fetch_decisions.py` |
| `openreview_replies.jsonl` | `python scripts/fetch_threads.py` (needs an OpenReview account, see below) |

`fetch_threads.py` logs in to OpenReview with the credentials in a `.env` file in the root of the repository (gitignored).

## Analysis

Install the requirements (Python 3.12, `pip install -r requirements.txt`) and run the notebooks from the root of the repository:

0. `0_dictionary_expansion.ipynb`: expands the concept dictionaries with LGDE. The candidate words checked by hand are in `results/lgde_candidates_review.xlsx`.
1. `1_iclr2026_review_analysis.ipynb`: all quantitative results of the paper. Saves the figures to `results/figures/` and the LaTeX tables to `results/tables/`.

## Citation

```bibtex
@misc{schindlerFullyAutomatedPeer2026,
  title         = {Towards Fully Automated Peer Review? Evidence from {ICLR} 2026 on How {LLM} Use Is Reshaping the Knowledge Politics of Peer Review Processes},
  author        = {Schindler, Juni and Klumbytė, Goda and Fuller, Matthew and Bovet, Alexandre},
  year          = {2026},
  eprint        = {2612.18410},
  archivePrefix = {arXiv},
  primaryClass  = {cs.CY},
}
```

## License

The code is licensed under the [MIT License](LICENSE).
