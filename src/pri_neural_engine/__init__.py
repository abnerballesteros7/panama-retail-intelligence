"""PRI Neural Engine offline experimentation package.

Training dependencies are intentionally optional and are not imported by the
production Streamlit application.
"""

from .demand_training import run_demand_model_experiment
from .experiments import run_synthetic_demand_experiment
from .torch_experiments import run_synthetic_torch_demand_experiment

__all__ = [
    "run_demand_model_experiment",
    "run_synthetic_demand_experiment",
    "run_synthetic_torch_demand_experiment",
]
