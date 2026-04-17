"""
Jesko Attack — Breakout Bracket Scalper
Direction-neutral: places buy and sell limits around every 1-min candle open.
Whichever triggers first takes the trade. TP and SL are fixed.

Data: NinjaTrader writes candle data to nt_bridge/candles.csv
      NinjaTrader writes tick prices to nt_bridge/tick.csv
Orders: Sent to NinjaTrader via ATI socket (localhost:36222)
"""

import os, sys
os.environ["PYTHONIOENCODING"] = "utf-8"
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)

import json, time, csv, socket
from datetime import datetime, timedelta
from pathlib import Path
from collections import deque

BASE_DIR = Path(__file__).parent
TRADES_DIR = BASE_DIR / "trades"
TRADES_DIR.mkdir(exist_ok=True)
BRIDGE_DIR = BASE_DIR / "nt_bridge"
BRIDGE_DIR.mkdir(exist_ok=True)
TICK_LOG_DIR = BASE_DIR / "tick_data"
TICK_LOG_DIR.mkdir(exist_ok=True)

CANDLE_FILE = BRIDGE_DIR / "candles.csv"
TICK_FILE = BRIDGE_DIR / "tick.csv"

# MES/MGC monitoring (data collection only)
MES_BRIDGE_DIR = BASE_DIR / "nt_bridge_mes"
MES_BRIDGE_DIR.mkdir(exist_ok=True)
MES_TICK_FILE = MES_BRIDGE_DIR / "tick.csv"

MGC_BRIDGE_DIR = BASE_DIR / "nt_bridge_mgc"
MGC_BRIDGE_DIR.mkdir(exist_ok=True)
MGC_TICK_FILE = MGC_BRIDGE_DIR / "tick.csv"

# System clock is Pacific — offset to Mountain Time
MT_OFFSET = timedelta(hours=1)
def mt_now():
    return datetime.now() + MT_OFFSET


def load_config():
    with open(BASE_DIR / "config.json") as f:
        return json.load(f)


# ---- CANDLE ----

class Candle:
    def __init__(self, timestamp, o, h, l, c, v):
        self.timestamp = timestamp
        self.open = o
        self.high = h
        self.low = l
        self.close = c
        self.volume = v


# ---- DATA READER ----

class NTDataReader:
    def __init__(self):
        self.last_candle_line = 0

    def read_new_candles(self):
        candles = []
        if not CANDLE_FILE.exists():
            return candles
        try:
            with open(CANDLE_FILE, "r") as f:
                lines = f.readlines()
            for line in lines[self.last_candle_line:]:
                line = line.strip()
                if not line or line.startswith("timestamp"):
                    self.last_candle_line += 1
                    continue
                parts = line.split(",")
                if len(parts) >= 6:
                    candles.append(Candle(
                        timestamp=parts[0],
                        o=float(parts[1]),
                        h=float(parts[2]),
                        l=float(parts[3]),
                        c=float(parts[4]),
                        v=float(parts[5]),
                    ))
                self.last_candle_line += 1
        except Exception as e:
            print(f"  Candle read error: {e}", flush=True)
        return candles

    def read_tick(self):
        if not TICK_FILE.exists():
            return None
        try:
            with open(TICK_FILE, "r") as f:
                lines = f.readlines()
            if lines:
                last = lines[-1].strip()
                if last and not last.startswith("price"):
                    parts = last.split(",")
                    return float(parts[0])
        except:
            pass
        return None


# ---- NINJATRADER CONNECTION ----

class NTConnection:
    def __init__(self, host="localhost", port=36222, account="Sim101"):
        self.host = host
        self.port = port
        self.account = account
        self.sock = None
        self._oco_counter = 0

    def connect(self):
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(5)
            self.sock.connect((self.host, self.port))
            print(f"  Connected to NinjaTrader ATI @ {self.host}:{self.port}", flush=True)
            return True
        except Exception as e:
            print(f"  NT connection failed: {e}", flush=True)
            self.sock = None
            return False

    def _send(self, cmd):
        if not self.sock:
            return False
        try:
            self.sock.sendall((cmd + "\n").encode())
            return True
        except Exception as e:
            print(f"  NT send failed: {e}", flush=True)
            return False

    def _next_oco_id(self):
        self._oco_counter += 1
        return f"JESKO_OCO_{int(time.time())}_{self._oco_counter}"

    def place_bracket(self, instrument, qty, buy_limit, sell_limit):
        """Place OCO bracket: buy limit above + sell limit below.
        Whichever fills first, the other gets cancelled by NT."""
        oco_id = self._next_oco_id()
        buy_oid = f"JESKO_BUY_{int(time.time()*1000)}"
        sell_oid = f"JESKO_SELL_{int(time.time()*1000)}"

        # ATI PLACE format:
        # PLACE;account;instrument;action;qty;order_type;limit_price;stop_price;tif;oco;oid;
        buy_cmd = (f"PLACE;{self.account};{instrument};BUY;{qty};"
                   f"LIMIT;{buy_limit};0;GTC;{oco_id};{buy_oid};;")
        sell_cmd = (f"PLACE;{self.account};{instrument};SELL;{qty};"
                    f"LIMIT;{sell_limit};0;GTC;{oco_id};{sell_oid};;")

        ok1 = self._send(buy_cmd)
        ok2 = self._send(sell_cmd)

        if ok1 and ok2:
            print(f"  NT BRACKET: BUY limit {buy_limit:.2f} / SELL limit {sell_limit:.2f} | OCO={oco_id}", flush=True)
        else:
            print(f"  NT BRACKET FAILED", flush=True)

        return oco_id if (ok1 and ok2) else None

    def place_order(self, instrument, action, qty, order_type="MARKET",
                    limit_price=0, stop_price=0, tif="GTC"):
        """Place a single order (for closing positions, TP, SL)."""
        oid = f"JESKO_{int(time.time()*1000)}"
        cmd = (f"PLACE;{self.account};{instrument};{action};{qty};"
               f"{order_type};{limit_price};{stop_price};{tif};;{oid};;")
        ok = self._send(cmd)
        if ok:
            print(f"  NT ORDER: {action} {qty}x {instrument} @ {order_type} {limit_price if limit_price else ''}", flush=True)
        return ok

    def cancel_all(self, instrument):
        """Cancel all pending orders for an instrument."""
        cmd = f"CANCELALLORDERS;{self.account};{instrument};"
        ok = self._send(cmd)
        if ok:
            print(f"  NT CANCEL ALL: {instrument}", flush=True)
        return ok

    def flatten(self, instrument):
        """Flatten all positions for an instrument."""
        cmd = f"CLOSEPOSITION;{self.account};{instrument};"
        ok = self._send(cmd)
        if ok:
            print(f"  NT FLATTEN: {instrument}", flush=True)
        return ok

    def close(self):
        if self.sock:
            self.sock.close()
            self.sock = None


# ---- JESKO (BREAKOUT BRACKET) ----

class Jesko:
    def __init__(self, config):
        strat = config["strategy"]
        self.entry_dist = strat["entry_distance"]
        self.tp = strat["take_profit"]
        self.sl = strat["stop_loss"]
        self.max_hold = strat["max_hold_seconds"]
        self.point_value = config["instrument"]["point_value"]
        self.contracts = config["contracts"]

        self.pending = None
        self.position = None
        self.last_candle_time = None
        self.start_time = time.time()

        self.wins = 0
        self.losses = 0
        self.time_exits = 0
        self.total_profit = 0.0
        self.daily_profit = 0.0
        self.trade_count = 0
        self.consecutive_losses = 0

        self._recorder_date = None
        self._update_log_file()

    def _update_log_file(self):
        today = mt_now().strftime("%Y-%m-%d")
        if today == self._recorder_date:
            return
        self._recorder_date = today
        self.log_file = TRADES_DIR / f"jesko_{today}.csv"
        if not self.log_file.exists():
            with open(self.log_file, "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["timestamp", "direction", "entry_price", "exit_price",
                             "points", "profit", "reason", "candle_open",
                             "hold_seconds"])

    def on_candle(self, candle):
        # Skip historical candles on restart
        if time.time() - self.start_time < 60:
            return

        candle_time = candle.timestamp
        if candle_time == self.last_candle_time:
            return
        self.last_candle_time = candle_time
        self._update_log_file()

        if self.position:
            return

        self.pending = {
            "candle_open": candle.open,
            "buy_level": candle.open + self.entry_dist,
            "sell_level": candle.open - self.entry_dist,
            "candle_time": candle_time,
            "set_time": time.time(),
        }

    def on_tick(self, price):
        if time.time() - self.start_time < 60:
            return None

        # Check pending bracket
        if self.pending and not self.position:
            if price >= self.pending["buy_level"]:
                self._enter("BUY", self.pending["buy_level"], self.pending["candle_open"])
                self.pending = None
            elif price <= self.pending["sell_level"]:
                self._enter("SELL", self.pending["sell_level"], self.pending["candle_open"])
                self.pending = None

        # Check active position
        if self.position:
            return self._check_exit(price)
        return None

    def _enter(self, direction, entry_price, candle_open):
        self.position = {
            "direction": direction,
            "entry": entry_price,
            "candle_open": candle_open,
            "time": time.time(),
            "timestamp": mt_now().strftime("%Y-%m-%d %H:%M:%S"),
        }

        if direction == "BUY":
            tp_p = entry_price + self.tp
            sl_p = entry_price - self.sl
        else:
            tp_p = entry_price - self.tp
            sl_p = entry_price + self.sl

        print(f"  ENTRY {direction} @ {entry_price:.2f} | "
              f"TP={tp_p:.2f} SL={sl_p:.2f} | "
              f"Open={candle_open:.2f}", flush=True)

    def _check_exit(self, price):
        pos = self.position
        entry = pos["entry"]
        d = pos["direction"]
        pts = (price - entry) if d == "BUY" else (entry - price)

        if pts >= self.tp:
            tp_price = (entry + self.tp) if d == "BUY" else (entry - self.tp)
            return self._close(tp_price, "tp")
        if pts <= -self.sl:
            sl_price = (entry - self.sl) if d == "BUY" else (entry + self.sl)
            return self._close(sl_price, "sl")

        held = time.time() - pos["time"]
        if held >= self.max_hold:
            return self._close(price, "time")
        return None

    def _close(self, price, reason):
        pos = self.position
        entry = pos["entry"]
        d = pos["direction"]
        pts = (price - entry) if d == "BUY" else (entry - price)
        profit = pts * self.point_value * self.contracts

        self.total_profit += profit
        self.daily_profit += profit
        self.trade_count += 1

        if reason == "time":
            self.time_exits += 1
            tag = "TE"
        elif profit > 0:
            self.wins += 1
            self.consecutive_losses = 0
            tag = "WIN"
        else:
            self.losses += 1
            self.consecutive_losses += 1
            tag = "LOSS"

        held = time.time() - pos["time"]
        wr = self.wins / max(self.wins + self.losses, 1) * 100
        te_str = f"/{self.time_exits}TE" if self.time_exits else ""

        print(f"  [{tag}] {d} {pts:+.2f}pts ${profit:+.2f} | {reason} | "
              f"held {held:.0f}s | "
              f"{self.wins}W/{self.losses}L{te_str} ({wr:.0f}%) | "
              f"Total: ${self.total_profit:+.2f}", flush=True)

        try:
            with open(self.log_file, "a", newline="") as f:
                w = csv.writer(f)
                w.writerow([
                    pos["timestamp"], d, f"{entry:.2f}", f"{price:.2f}",
                    f"{pts:.2f}", f"{profit:.2f}", reason,
                    f"{pos['candle_open']:.2f}", f"{held:.0f}",
                ])
        except:
            pass

        self.position = None
        return {
            "direction": d,
            "entry_price": entry,
            "exit_price": price,
            "profit": profit,
            "reason": reason,
        }


# ---- TICK LOGGING ----

_last_mnq = [None]
_last_mes = [None]
_last_mgc = [None]

def log_tick(price):
    if price == _last_mnq[0]:
        return
    _last_mnq[0] = price
    today = mt_now().strftime("%Y-%m-%d")
    f = TICK_LOG_DIR / f"ticks_MNQ_{today}.csv"
    exists = f.exists()
    try:
        with open(f, "a", newline="") as fp:
            if not exists:
                fp.write("timestamp,price\n")
            fp.write(f"{mt_now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]},{price:.2f}\n")
    except:
        pass

def _log_external_tick(tick_file, last_ref, symbol):
    if not tick_file.exists():
        return
    try:
        with open(tick_file, "r") as f:
            lines = f.readlines()
        if lines:
            last = lines[-1].strip()
            if last:
                price = float(last)
                if price == last_ref[0]:
                    return
                last_ref[0] = price
                today = mt_now().strftime("%Y-%m-%d")
                fp_path = TICK_LOG_DIR / f"ticks_{symbol}_{today}.csv"
                exists = fp_path.exists()
                with open(fp_path, "a", newline="") as fp:
                    if not exists:
                        fp.write("timestamp,price\n")
                    fp.write(f"{mt_now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]},{price:.2f}\n")
    except:
        pass

def log_mes_tick():
    _log_external_tick(MES_TICK_FILE, _last_mes, "MES")

def log_mgc_tick():
    _log_external_tick(MGC_TICK_FILE, _last_mgc, "MGC")


# ---- MAIN ----

def run(config):
    mode = config["mode"]
    is_live = mode == "live"
    nt = None

    strat = config["strategy"]
    contracts = config["contracts"]
    pv = config["instrument"]["point_value"]

    print("=" * 60, flush=True)
    print(f"  JESKO ATTACK — {'LIVE' if is_live else 'PAPER'} MODE", flush=True)
    print(f"  Entry: {strat['entry_distance']}pts | "
          f"TP: {strat['take_profit']}pts (+${strat['take_profit']*pv*contracts:.0f}) | "
          f"SL: {strat['stop_loss']}pts (-${strat['stop_loss']*pv*contracts:.0f}) | "
          f"Contracts: {contracts}", flush=True)
    print("=" * 60, flush=True)

    if is_live:
        nt_cfg = config["ninjatrader"]
        nt = NTConnection(nt_cfg["host"], nt_cfg["port"], nt_cfg["account"])
        if not nt.connect():
            print("  WARNING: Running without NT connection (paper fallback)", flush=True)
            nt = None

    jesko = Jesko(config)
    reader = NTDataReader()

    print(f"\n  Waiting for data from NinjaTrader bridge...", flush=True)
    print(f"    Candles: {CANDLE_FILE}", flush=True)
    print(f"    Ticks:   {TICK_FILE}", flush=True)
    print(f"\n  Load MicroScalperBridge indicator on your MNQ 1-min chart.\n", flush=True)

    instrument = config["instrument"]["symbol"] + " 06-26"  # e.g. "MNQ 06-26"
    entry_dist = strat["entry_distance"]
    tp_pts = strat["take_profit"]
    sl_pts = strat["stop_loss"]

    scan = 0
    start_time = time.time()
    nt_bracket_active = False  # track if we have live orders in NT

    try:
        while True:
            scan += 1

            # Read candles
            new_candles = reader.read_new_candles()
            for candle in new_candles:
                had_pending = jesko.pending is not None
                jesko.on_candle(candle)

                # New candle = new bracket. Send OCO to NT if live.
                if is_live and nt and jesko.pending and not had_pending:
                    # Cancel any existing orders first
                    if nt_bracket_active:
                        nt.cancel_all(instrument)
                    # Place OCO bracket
                    nt.place_bracket(
                        instrument, contracts,
                        buy_limit=jesko.pending["buy_level"],
                        sell_limit=jesko.pending["sell_level"],
                    )
                    nt_bracket_active = True

            # Read tick
            tick = reader.read_tick()
            if tick:
                log_tick(tick)

                had_position = jesko.position is not None
                result = jesko.on_tick(tick)

                # Position just opened — NT OCO should have filled one side
                # Cancel remaining side and place TP + SL
                if not had_position and jesko.position and is_live and nt:
                    pos = jesko.position
                    if "nt_sent" not in pos:
                        # OCO already filled in NT, cancel remaining side
                        nt.cancel_all(instrument)
                        nt_bracket_active = False

                        # Place TP (limit) and SL (stop) as OCO
                        if pos["direction"] == "BUY":
                            tp_price = pos["entry"] + tp_pts
                            sl_price = pos["entry"] - sl_pts
                            tp_action = "SELL"
                        else:
                            tp_price = pos["entry"] - tp_pts
                            sl_price = pos["entry"] + sl_pts
                            tp_action = "BUY"

                        oco_id = nt._next_oco_id()
                        nt._send(f"PLACE;{nt.account};{instrument};{tp_action};{contracts};"
                                 f"LIMIT;{tp_price};0;GTC;{oco_id};JESKO_TP_{int(time.time()*1000)};;")
                        nt._send(f"PLACE;{nt.account};{instrument};{tp_action};{contracts};"
                                 f"STOPMARKET;0;{sl_price};GTC;{oco_id};JESKO_SL_{int(time.time()*1000)};;")
                        print(f"  NT TP/SL: TP={tp_price:.2f} SL={sl_price:.2f}", flush=True)
                        pos["nt_sent"] = True

                # Position closed — clean up NT orders
                if result and is_live and nt:
                    if result.get("reason") == "time":
                        # Time exit — flatten position and cancel orders
                        nt.flatten(instrument)
                        nt.cancel_all(instrument)
                    # TP/SL exits are handled by NT's OCO automatically
                    nt_bracket_active = False

            # Log MES/MGC ticks
            log_mes_tick()
            log_mgc_tick()

            # Status line
            if scan % 60 == 0:
                elapsed = (time.time() - start_time) / 60
                wr = jesko.wins / max(jesko.wins + jesko.losses, 1) * 100
                te_str = f"/{jesko.time_exits}TE" if jesko.time_exits else ""
                pos_str = ""
                if jesko.position:
                    p = jesko.position
                    pos_str = f" | IN: {p['direction']} @ {p['entry']:.2f}"
                elif jesko.pending:
                    pos_str = f" | PENDING: B={jesko.pending['buy_level']:.2f} S={jesko.pending['sell_level']:.2f}"
                print(f"  [{elapsed:.0f}m] {jesko.trade_count} trades | "
                      f"{jesko.wins}W/{jesko.losses}L{te_str} ({wr:.0f}%) | "
                      f"${jesko.daily_profit:+.2f}{pos_str}", flush=True)

            # Kill switch
            if jesko.daily_profit < -config["risk"]["max_daily_loss"]:
                print(f"\n  KILL SWITCH: ${jesko.daily_profit:.2f}", flush=True)
                break

            time.sleep(0.5)

    except KeyboardInterrupt:
        print("\n\nStopping...", flush=True)

    if nt:
        nt.close()

    # Session summary
    elapsed = (time.time() - start_time) / 60
    wr = jesko.wins / max(jesko.wins + jesko.losses, 1) * 100
    te_str = f"/{jesko.time_exits}TE" if jesko.time_exits else ""
    print(f"\n{'=' * 60}", flush=True)
    print(f"  JESKO SESSION: {elapsed:.0f}min | {jesko.trade_count} trades", flush=True)
    print(f"  {jesko.wins}W/{jesko.losses}L{te_str} ({wr:.1f}%) | ${jesko.total_profit:+.2f}", flush=True)
    print(f"{'=' * 60}", flush=True)

    session = {
        "minutes": round(elapsed, 1),
        "trades": jesko.trade_count,
        "wins": jesko.wins,
        "losses": jesko.losses,
        "time_exits": jesko.time_exits,
        "win_rate": round(wr, 1),
        "profit": round(jesko.total_profit, 2),
    }
    sf = TRADES_DIR / f"session_{mt_now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(sf, "w") as f:
        json.dump(session, f, indent=2)
    print(f"  Session saved: {sf}", flush=True)


if __name__ == "__main__":
    config = load_config()
    run(config)
