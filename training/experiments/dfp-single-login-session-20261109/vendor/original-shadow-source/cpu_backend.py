"""Bridge for an ALREADY loaded model. No pickle/file loader or fit operation exists here."""
from adapter_core import FEATURES, need


class CPUModelAdapter:
    """Caller must verify model/source provenance separately before supplying the object."""
    def __init__(self, model):
        need(str(getattr(model, 'device', None)) == 'cpu', 'CPU_MODEL_REQUIRED')
        need(set(getattr(model, 'numeric_fts', {})) == set(FEATURES), 'MODEL_FEATURE_MISMATCH')
        need(callable(getattr(model, 'get_anomaly_score', None)), 'MODEL_SCORE_API_REQUIRED')
        self.model = model

    def __call__(self, matrix):
        import numpy as np
        import pandas as pd
        frame = pd.DataFrame(matrix, columns=FEATURES, dtype=np.float64)
        result = np.asarray(self.model.get_anomaly_score(frame), dtype=np.float64)
        need(result.shape == (len(matrix),) and np.isfinite(result).all()
             and (result >= 0).all(), 'MODEL_SCORE_SHAPE_OR_VALUE_INVALID')
        return result.tolist()
