"""Public SwapBound API. Numerical dependencies are loaded on first use."""

from .api import VARIANTS, compute, initialize, load_projection, lower_bound

__version__ = "1.0.0"
__all__ = ["VARIANTS", "compute", "lower_bound", "initialize", "load_projection"]
