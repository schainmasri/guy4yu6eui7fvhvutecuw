import time
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
import requests
from datetime import datetime

# ================= CONFIGURATION =================
TELEGRAM_BOT_TOKEN = "8618295536:AAFteWf1EHHy1IdlajYRHVcb6fFMYoTCfls"  # Get from @BotFather
TELEGRAM_CHAT_ID = "6651334825"     # Get from @userinfobot

SYMBOLS = [
    "AUS200",      # Australia 200 Index
    "JPN225",      # Japan 225 Index
    "SPX500",      # S&P500 Stock Index
    "FRA40",       # CAC40 Stock Index
    "DEU40",       # DAX40 Stock Index
    "NAS100",      # NASDAQ100 Stock index
]
TIMEFRAME = mt5.TIMEFRAME_M5
BB_PERIOD = 20
BB_DEVIATION = 2

# Track last touched band AND the time of the bar to prevent spamming within the same bar
# Format: { symbol: { "band": None/'UPPER'/'LOWER', "bar_time": 0 } }
last_signal_state = {symbol: {"band": None, "bar_time": 0} for symbol in SYMBOLS}

# ================= HELPER FUNCTIONS =================
def send_telegram(message):
    """Send message via Telegram bot"""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML"
    }
    try:
        response = requests.post(url, json=payload, timeout=5)
        if response.status_code != 200:
            print(f"Telegram API Error: {response.text}")
    except Exception as e:
        print(f"Telegram connection error: {e}")

def calculate_bb_percent(df, period=20, dev=2):
    """Calculate Bollinger Band % (BB%) using TMA"""
    w1 = period // 2 + 1
    
    # TMA implementation: SMA of SMA
    tma = df['close'].rolling(window=w1).mean()
    tma = tma.rolling(window=w1).mean()
    
    # Standard deviation calculated using closing prices over the main period
    std = df['close'].rolling(window=period).std()
    
    upper_band = tma + (std * dev)
    lower_band = tma - (std * dev)
    
    # BB% = (Price - Lower) / (Upper - Lower)
    bb_percent = (df['close'] - lower_band) / (upper_band - lower_band)
    return bb_percent

def check_signals(symbol, rates):
    """Check for buy/sell signals with corrected logic and bar-locking"""
    global last_signal_state
    
    # Convert numpy record array safely to DataFrame
    df = pd.DataFrame(rates)
    df['close'] = df['close'].astype(float)
    
    # Calculate Bollinger Bands %
    bb_percent = calculate_bb_percent(df, BB_PERIOD, BB_DEVIATION)
    
    # Check if we have enough clean data at the end of the series
    if bb_percent.iloc[-2:].isna().any():
        return
    
    # We evaluate the CURRENT forming bar (index -1) and the PREVIOUS closed bar (index -2)
    current_bbp = bb_percent.iloc[-1]
    prev_bbp = bb_percent.iloc[-2]
    current_bar_time = int(df['time'].iloc[-1]) # Unique timestamp of the current candle
    
    # Detect Band crossings
    upper_touched = current_bbp >= 1.0 and prev_bbp < 1.0
    lower_touched = current_bbp <= 0.0 and prev_bbp > 0.0
    
    state = last_signal_state[symbol]
    
    # --- CORRECTED STRATEGY LOGIC ---
    # Upper Band touch = Overbought = SELL
    if upper_touched and (state["band"] != 'UPPER' or state["bar_time"] != current_bar_time):
        message = (
            f"🔴 <b>SELL Signal (Overbought)</b>\n"
            f"Symbol: {symbol}\n"
            f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"BB%: {current_bbp:.2f} (Upper Band crossed)\n"
            f"Price: {df['close'].iloc[-1]:.2f}"
        )
        send_telegram(message)
        print(f"SELL signal sent for {symbol}")
        
        # Update tracking state
        last_signal_state[symbol] = {"band": 'UPPER', "bar_time": current_bar_time}
        
    # Lower Band touch = Oversold = BUY
    elif lower_touched and (state["band"] != 'LOWER' or state["bar_time"] != current_bar_time):
        message = (
            f"🔵 <b>BUY Signal (Oversold)</b>\n"
            f"Symbol: {symbol}\n"
            f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"BB%: {current_bbp:.2f} (Lower Band crossed)\n"
            f"Price: {df['close'].iloc[-1]:.2f}"
        )
        send_telegram(message)
        print(f"BUY signal sent for {symbol}")
        
        # Update tracking state
        last_signal_state[symbol] = {"band": 'LOWER', "bar_time": current_bar_time}

# ================= MAIN LOOP =================
def main():
    if not mt5.initialize():
        print("MT5 initialization failed")
        return
    
    print("Starting FnO Trading Strategy with Telegram notifications...")
    send_telegram("🤖 FnO Trading Bot Started\nMonitoring Indices on M5 timeframe")
    
    try:
        while True:
            for symbol in SYMBOLS:
                # Ensure MT5 symbol is available and visible in MarketWatch
                if not mt5.symbol_select(symbol, True):
                    print(f"Symbol {symbol} not found or couldn't be selected, skipping...")
                    continue
                
                # Fetch 100 bars to ensure TMA/StdDev indicators calculate flawlessly
                rates = mt5.copy_rates_from_pos(symbol, TIMEFRAME, 0, 100)
                if rates is None or len(rates) < 50:
                    continue
                
                check_signals(symbol, rates)
            
            # Sleep for 10 seconds before checking again
            time.sleep(10)
            
    except KeyboardInterrupt:
        print("\nBot stopped by user.")
    finally:
        mt5.shutdown()
        print("MT5 Connection closed.")

if __name__ == "__main__":
    main()