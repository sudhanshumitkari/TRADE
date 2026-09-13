import numpy as np
import pandas as pd
import numexpr as ne

class AlphaEngine:
    """Evaluates dynamic mathematical formulas to calculate invented indicators."""
    
    def __init__(self, df: pd.DataFrame):
        self.df = df.copy()
        self._prepare_data()
        
    def _prepare_data(self):
        """Prepare raw primitives for the Alpha Factory."""
        d = self.df
        self.data = {
            'open': d['open'].values,
            'high': d['high'].values,
            'low': d['low'].values,
            'close': d['close'].values,
            'volume': d['volume'].values,
        }
        # Add basic indicators as primitives
        if 'atr' in d.columns: self.data['atr'] = d['atr'].values
        if 'vwap' in d.columns: self.data['vwap'] = d['vwap'].values
        
    def calculate_alpha(self, formula: str) -> np.ndarray:
        """Evaluate a custom math formula string."""
        try:
            # Clean formula and evaluate using high-performance numexpr
            res = ne.evaluate(formula, local_dict=self.data)
            return res
        except Exception as e:
            return np.zeros(len(self.df))

def implant_alphas(df: pd.DataFrame, alpha_list: list) -> pd.DataFrame:
    """Automatically implants discovered Alpha indicators into the DataFrame."""
    engine = AlphaEngine(df)
    for alpha in alpha_list:
        name = alpha.get('name', 'alpha_unnamed')
        formula = alpha.get('formula')
        if formula:
            df[name] = engine.calculate_alpha(formula)
    return df
