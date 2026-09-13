export interface CandleData {
  time: number; // Unix timestamp in seconds
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
}

export interface HoverData {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  change: number;
  changePercent: number;
  lastDayChange?: number;
  lastDayChangePercent?: number;
}

export interface SymbolMeta {
  symbol: string;
  fullName: string;
  timeframe: string;
  exchange: string;
  lastDayClose: number;
}

export interface ChartBridgeAPI {
  loadChartData: (data: CandleData[], symbol?: string, timeframe?: string, fullName?: string, exchange?: string) => void;
  updateCurrentCandle: (candle: CandleData) => void;
  addDataPoint: (candle: CandleData) => void;
  resetChart: () => void;
  updateLiveIndicator: (active: boolean) => void;
  setSymbol: (symbol: string, timeframe?: string, fullName?: string, exchange?: string) => void;
  showNoData?: (symbol?: string, timeframe?: string, message?: string) => void;
  analyzeElliottWaves?: (candles?: CandleData[], options?: any) => any;
  toggleElliottWaves?: (enabled?: boolean) => void;
  clearElliottWaves?: () => void;
  openElliottDebugModal?: () => void;
  setElliottConfig?: (newConfig: any) => void;
  getElliottStatus?: () => any;
  analyzeDowTheory?: (candles?: CandleData[], options?: any) => any;
  toggleDowTheory?: (enabled?: boolean) => void;
  clearDowTheory?: () => void;
  openDowDebugModal?: () => void;
  openDowConfigModal?: () => void;
  setDowConfig?: (newConfig: any) => void;
  getDowStatus?: () => any;
  fitContent?: () => void;
  chartReady?: boolean;
}

declare global {
  interface Window extends ChartBridgeAPI {}
}


