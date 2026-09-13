import pandas as pd
import numpy as np

class Backtester:

    def __init__(self, data):
        self.data = data

    def run(self, strategy_fn):
        trades = []

        for i in range(50, len(self.data)):
            df_slice = self.data.iloc[:i]

            signal = strategy_fn(df_slice)

            if signal == "BUY":
                entry = self.data.iloc[i]["close"]
                sl = entry * 0.98
                target = entry * 1.04

                future = self.data.iloc[i:i+10]

                outcome = self._simulate_trade(future, entry, sl, target)
                trades.append(outcome)

        return self._metrics(trades)

    def _simulate_trade(self, future, entry, sl, target):
        for _, row in future.iterrows():
            if row["low"] <= sl:
                return -1
            if row["high"] >= target:
                return 2
        return 0

    def _metrics(self, trades):
        trades = np.array(trades)
        return {
            "win_rate": np.mean(trades > 0),
            "expectancy": np.mean(trades),
            "max_dd": np.min(trades),
            "total_trades": len(trades)
        }