export type OptionsTab =
  | 'CHAIN'
  | 'OI_PCR'
  | 'MAX_PAIN'
  | 'SUPPORT_RESISTANCE'
  | 'GREEKS_VOLATILITY'
  | 'STRATEGY_SIMULATOR'
  | 'REGIME_VWAP'
  | 'MONITOR_ALERTS';

export type AnalysisInterval = '1m' | '5m' | '15m' | '30m' | 'prev_close';
export type VolumeTimeframe = '1m' | '5m' | '15m' | '30m' | 'full';
export type RvolMode = 'time_adjusted' | 'full_day';

export interface OptionLeg {
  instrument_key: string | null;
  ltp: number | null;
  change: number | null;
  change_pct: number | null;
  previous_close: number | null;
  oi: number | null;
  previous_oi: number | null;
  oi_change: number | null;
  volume: number | null;
  iv: number | null;
  delta: number | null;
  gamma: number | null;
  theta: number | null;
  vega: number | null;
  classification: 'ITM' | 'OTM' | 'ATM';
  buildup: string;
  pattern_code: string;
  score: number;
}

export interface OptionStrikeRow {
  strike_price: number;
  is_atm: boolean;
  ce: OptionLeg;
  pe: OptionLeg;
  quant_score: number;
  total_score: number;
  market_view: string;
  ce_pattern_code: string;
  ce_score: number;
  pe_pattern_code: string;
  pe_score: number;
}

export interface SRCardData {
  strike: number;
  total_oi: number | null;
  oi_change: number | null;
  ltp: number | null;
  price_change: number | null;
  volume: number | null;
  buildup: string;
  pattern_code: string;
  strength_score: number;
  last_updated_ist: string;
  reason: string;
}

export interface MarketSessionInfo {
  session_state: string;
  display_label: string;
  is_market_open: boolean;
  is_pre_open_window: boolean;
  is_holiday: boolean;
  holiday_name: string | null;
  is_weekend: boolean;
  current_ist_formatted: string;
  active_or_latest_session_iso: string;
  next_open_ist: string;
}

export interface FeedStatus {
  status: string;
  connection_state: string;
  authentication_status: string;
  protobuf_status: string;
  active_subscriptions: number;
  desired_subscriptions: number;
  live_instrument_count: number;
  ws_messages_received: number;
  reconnect_attempts: number;
  last_feed_received_at: string | null;
  last_feed_received_ist: string | null;
  last_exchange_ts_ist: string | null;
  last_server_ts_ist: string | null;
  data_age_seconds: number | null;
  last_error: string | null;
  market_session?: MarketSessionInfo;
}

export interface OptionChainPayload {
  symbol: string;
  instrument_key: string;
  expiry: string;
  available_expiries: string[];
  spot_price: number;
  atm_strike: number;
  lot_size: number | null;
  strike_step: number;
  analysis_interval: AnalysisInterval;
  comparison_source: string;
  rows: OptionStrikeRow[];
  totals: {
    total_call_oi: number;
    total_put_oi: number;
    total_call_volume: number;
    total_put_volume: number;
    total_call_oi_change: number;
    total_put_oi_change: number;
    oi_pcr: number | null;
    vol_pcr: number | null;
    atm_quant_score: number;
    market_direction: string;
  };
  exposures: {
    atm_iv_pct: number | null;
    net_gex_cr: number | null;
  };
  max_pain: {
    max_pain_strike: number | null;
    payout_table: Array<{
      hypothetical_expiry_price: number;
      ce_payout: number;
      pe_payout: number;
      total_payout: number;
    }>;
    observed_oi: number;
  };
  support_resistance: {
    r2: SRCardData | null;
    r1: SRCardData | null;
    s1: SRCardData | null;
    s2: SRCardData | null;
    disclaimer: string;
  };
  data_status: string;
  snapshot_time?: string;
  server_timestamp_ist: string;
  received_timestamp: string;
  session_info: MarketSessionInfo;
  feed_status: FeedStatus;
}

export interface VolumeBar {
  date: string;
  volume: number | null;
  price_change_pct: number | null;
  relative_to_avg: number | null;
  is_today: boolean;
}

export interface StockRecord {
  rank: number;
  symbol: string;
  company_name: string;
  sector: string;
  instrument_key: string;
  weight_pct: number;
  ltp: number | null;
  previous_close: number | null;
  price_change: number | null;
  price_change_pct: number | null;
  session_volume: number | null;
  interval_volumes: Record<string, number | null>;
  six_session_avg_volume: number | null;
  time_adjusted_avg_volume: number | null;
  full_day_rvol: number | null;
  time_adjusted_rvol: number | null;
  rvol_unavailable_reason: string | null;
  volume_bars: VolumeBar[];
  weighted_contribution_pct_pts: number | null;
  index_point_contribution: number | null;
  last_updated_ist: string;
  source: string;
  pre_open: {
    previous_close: number | null;
    indicative_open: number | null;
    pre_open_change_pct: number | null;
    matched_volume: number | null;
    last_updated_ist: string;
  } | null;
}

export interface StocksGroup {
  combined_weight_pct: number;
  combined_index_point_contribution: number | null;
  stocks: StockRecord[];
}

export interface StocksDashboardPayload {
  timestamp_ist: string;
  previous_nifty_close: number | null;
  weight_source_date: string;
  weight_source_label: string;
  session_info: MarketSessionInfo;
  top7: StocksGroup;
  banking: StocksGroup;
}

export interface SnapshotItem {
  captured_at: string;
  display_time: string;
  expiry: string;
  spot_price: number;
  oi_pcr: number | null;
}

export interface LiveTick {
  ltp?: number | null;
  close_price?: number | null;
  oi?: number | null;
  volume?: number | null;
  iv?: number | null;
  greeks?: Record<string, number>;
  interval_volumes?: Record<string, number | null>;
  exchange_timestamp_ist?: string | null;
  server_timestamp_ist?: string | null;
  received_at_ist?: string | null;
}
