"""PRI Neural Engine offline experimentation package.

Training dependencies are intentionally optional and are not imported by the
production Streamlit application.
"""

from .experiments import run_synthetic_demand_experiment
from .torch_experiments import run_synthetic_torch_demand_experiment

__all__ = [
    "run_synthetic_demand_experiment",
    "run_synthetic_torch_demand_experiment",
]
