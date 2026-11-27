#!/usr/bin/env python
"""Run the frequency-coded continuous SSVEP experiment.

Example: uv run python frequency_online_experiment.py --task-m 4
"""
import multiprocessing as mp

from online_experiment import main


if __name__ == "__main__":
    mp.freeze_support()
    raise SystemExit(main())
