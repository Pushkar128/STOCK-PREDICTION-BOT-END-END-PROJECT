# core/paper_trader.py

from datetime import datetime
from sqlalchemy import Column, Integer, String, Float
from sqlalchemy.orm import DeclarativeBase, sessionmaker

class Base(DeclarativeBase):
    pass

class PaperAccount(Base):
    __tablename__ = "paper_account"
    id                 = Column(Integer, primary_key=True)
    cash_balance       = Column(Float, default=100000.0)
    initial_capital    = Column(Float, default=100000.0)
    total_realized_pnl = Column(Float, default=0.0) # Gross P&L
    total_charges      = Column(Float, default=0.0) # Brokerage & Taxes
    total_net_pnl      = Column(Float, default=0.0) # Net P&L after fees
    auto_trade         = Column(Integer, default=1)  # 1 = True, 0 = False
    active_symbols     = Column(String, default="SBIN") # Comma-separated list of enabled assets

class PaperPosition(Base):
    __tablename__ = "paper_positions"
    id            = Column(Integer, primary_key=True, autoincrement=True)
    stock         = Column(String, default="SBIN")
    quantity      = Column(Integer, default=0)
    avg_price     = Column(Float, default=0.0)
    position_type = Column(String, default="LONG") # "LONG" or "SHORT"
    target        = Column(Float, nullable=True)
    stop_loss     = Column(Float, nullable=True)
    entry_time    = Column(String, nullable=True)
    entry_cost    = Column(Float, default=0.0)

class PaperTradeOrder(Base):
    __tablename__ = "paper_trade_orders"
    id            = Column(Integer, primary_key=True, autoincrement=True)
    time          = Column(String)
    stock         = Column(String)
    action        = Column(String)  # BUY, SELL, BUY_TO_COVER, SELL_SHORT
    position_type = Column(String, default="LONG")
    price         = Column(Float)
    quantity      = Column(Integer)
    total_val     = Column(Float)
    charges       = Column(Float, default=0.0) # Brokerage + STT + GST + Stamp
    pnl           = Column(Float, default=0.0) # Gross P&L
    net_pnl       = Column(Float, default=0.0) # Net P&L after all charges
    pnl_pct       = Column(Float, default=0.0)
    reason        = Column(String)  # SIGNAL_BUY, SIGNAL_SELL, TARGET_HIT, STOP_LOSS, MANUAL_BUY, MANUAL_SELL, AUTO_SQUARE_OFF


def calculate_nse_charges(turnover: float, is_buy: bool) -> float:
    """
    Computes realistic Indian Equity Intraday charges:
    - Brokerage: ₹20 or 0.03% (lower of two)
    - STT: 0.025% on SELL only
    - Exchange Txn Charge: 0.00345%
    - SEBI Turnover Fee: 0.0001%
    - Stamp Duty: 0.003% on BUY only
    - GST: 18% on (Brokerage + Exchange Txn + SEBI)
    """
    brokerage    = min(20.0, turnover * 0.0003)
    stt          = (turnover * 0.00025) if not is_buy else 0.0
    exchange_fee = turnover * 0.0000345
    sebi_fee     = turnover * 0.000001
    stamp_duty   = (turnover * 0.00003) if is_buy else 0.0
    gst          = 0.18 * (brokerage + exchange_fee + sebi_fee)
    return round(brokerage + stt + exchange_fee + sebi_fee + stamp_duty + gst, 2)


def apply_slippage(price: float, is_buy: bool, slippage_pct: float = 0.0003) -> float:
    """Simulates realistic micro-market slippage on order fill (0.03%)."""
    if is_buy:
        return round(price * (1.0 + slippage_pct), 2)
    return round(price * (1.0 - slippage_pct), 2)


class PaperTradingEngine:
    def __init__(self, engine):
        self.engine = engine
        self.Session = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        Base.metadata.create_all(bind=self.engine)
        self._migrate_db()
        self._ensure_account()

    def _migrate_db(self):
        """Safely alters SQLite tables to add new columns if upgrading an existing database."""
        with self.engine.connect() as conn:
            for col, col_type in [
                ("total_charges", "FLOAT DEFAULT 0.0"),
                ("total_net_pnl", "FLOAT DEFAULT 0.0"),
                ("auto_trade", "INTEGER DEFAULT 1"),
                ("active_symbols", "TEXT DEFAULT 'SBIN'")
            ]:
                try:
                    conn.exec_driver_sql(f"ALTER TABLE paper_account ADD COLUMN {col} {col_type}")
                    conn.commit()
                except Exception:
                    pass

            for col, col_type in [
                ("charges", "FLOAT DEFAULT 0.0"),
                ("net_pnl", "FLOAT DEFAULT 0.0")
            ]:
                try:
                    conn.exec_driver_sql(f"ALTER TABLE paper_trade_orders ADD COLUMN {col} {col_type}")
                    conn.commit()
                except Exception:
                    pass

            for col, col_type in [
                ("target", "FLOAT"),
                ("stop_loss", "FLOAT"),
                ("entry_time", "TEXT"),
                ("entry_cost", "FLOAT DEFAULT 0.0"),
                ("position_type", "TEXT DEFAULT 'LONG'")
            ]:
                try:
                    conn.exec_driver_sql(f"ALTER TABLE paper_positions ADD COLUMN {col} {col_type}")
                    conn.commit()
                except Exception:
                    pass

            try:
                conn.exec_driver_sql("ALTER TABLE paper_trade_orders ADD COLUMN position_type TEXT DEFAULT 'LONG'")
                conn.commit()
            except Exception:
                pass

            # Automatically tighten legacy wide targets / stop-losses for 2-minute intraday trading
            try:
                conn.exec_driver_sql(
                    "UPDATE paper_positions "
                    "SET target = ROUND(avg_price * 1.006, 2), "
                    "    stop_loss = ROUND(avg_price * 0.997, 2) "
                    "WHERE avg_price > 0 AND (target > avg_price * 1.01 OR stop_loss < avg_price * 0.99)"
                )
                conn.commit()
            except Exception:
                pass

    def _ensure_account(self):
        db = self.Session()
        try:
            account = db.query(PaperAccount).filter(PaperAccount.id == 1).first()
            if not account:
                account = PaperAccount(
                    id=1,
                    cash_balance=100000.0,
                    initial_capital=100000.0,
                    total_realized_pnl=0.0,
                    total_charges=0.0,
                    total_net_pnl=0.0,
                    auto_trade=1
                )
                db.add(account)
                db.commit()
        finally:
            db.close()

    def get_portfolio(self, current_price: float = None, stock: str = "SBIN") -> dict:
        db = self.Session()
        try:
            account = db.query(PaperAccount).filter(PaperAccount.id == 1).first()
            if not account:
                return {
                    "cash_balance": 100000.0,
                    "initial_capital": 100000.0,
                    "realized_pnl": 0.0,
                    "total_charges": 0.0,
                    "net_pnl": 0.0,
                    "unrealized_pnl": 0.0,
                    "total_portfolio_value": 100000.0,
                    "total_pnl": 0.0,
                    "total_pnl_pct": 0.0,
                    "position": None,
                    "all_positions": [],
                    "auto_trade": True,
                    "total_trades": 0,
                    "win_rate": 0,
                    "profit_factor": 0.0
                }

            all_positions = db.query(PaperPosition).filter(PaperPosition.quantity > 0).all()
            closed_trades = db.query(PaperTradeOrder).filter(PaperTradeOrder.action == "SELL").all()

            # Active position for currently selected stock ONLY
            active_pos = next((p for p in all_positions if p.stock == stock), None)
            pos_dict = None

            if active_pos and active_pos.quantity > 0:
                pos_type = getattr(active_pos, "position_type", "LONG") or "LONG"
                calc_price = current_price if (current_price and current_price > 0) else active_pos.avg_price
                invested = active_pos.quantity * active_pos.avg_price
                cur_val = active_pos.quantity * calc_price

                if pos_type == "SHORT":
                    unrealized_pnl = invested - cur_val
                    unrealized_pnl_pct = (unrealized_pnl / invested * 100) if invested > 0 else 0.0
                    t_gain = round((active_pos.avg_price - active_pos.target) * active_pos.quantity, 2) if active_pos.target else None
                    t_gain_pct = round(((active_pos.avg_price - active_pos.target) / active_pos.avg_price * 100), 2) if (active_pos.target and active_pos.avg_price > 0) else None
                    sl_loss = round((active_pos.avg_price - active_pos.stop_loss) * active_pos.quantity, 2) if active_pos.stop_loss else None
                    sl_loss_pct = round(((active_pos.avg_price - active_pos.stop_loss) / active_pos.avg_price * 100), 2) if (active_pos.stop_loss and active_pos.avg_price > 0) else None
                else:
                    unrealized_pnl = cur_val - invested
                    unrealized_pnl_pct = (unrealized_pnl / invested * 100) if invested > 0 else 0.0
                    t_gain = round((active_pos.target - active_pos.avg_price) * active_pos.quantity, 2) if active_pos.target else None
                    t_gain_pct = round(((active_pos.target - active_pos.avg_price) / active_pos.avg_price * 100), 2) if (active_pos.target and active_pos.avg_price > 0) else None
                    sl_loss = round((active_pos.stop_loss - active_pos.avg_price) * active_pos.quantity, 2) if active_pos.stop_loss else None
                    sl_loss_pct = round(((active_pos.stop_loss - active_pos.avg_price) / active_pos.avg_price * 100), 2) if (active_pos.stop_loss and active_pos.avg_price > 0) else None

                pos_dict = {
                    "id": active_pos.id,
                    "stock": active_pos.stock,
                    "position_type": pos_type,
                    "quantity": active_pos.quantity,
                    "avg_price": round(active_pos.avg_price, 2),
                    "current_price": round(calc_price, 2),
                    "invested": round(invested, 2),
                    "market_value": round(cur_val, 2),
                    "unrealized_pnl": round(unrealized_pnl, 2),
                    "unrealized_pnl_pct": round(unrealized_pnl_pct, 2),
                    "target": round(active_pos.target, 2) if active_pos.target else None,
                    "target_profit": t_gain,
                    "target_profit_pct": t_gain_pct,
                    "stop_loss": round(active_pos.stop_loss, 2) if active_pos.stop_loss else None,
                    "stop_loss_amount": sl_loss,
                    "stop_loss_pct": sl_loss_pct,
                    "entry_time": active_pos.entry_time
                }

            # Accurately compute total portfolio value across all held assets
            total_market_val = 0.0
            total_unrealized_pnl = 0.0
            held_summary_list = []

            for p in all_positions:
                pos_type = getattr(p, "position_type", "LONG") or "LONG"
                p_price = current_price if (p.stock == stock and current_price and current_price > 0) else p.avg_price
                inv = p.quantity * p.avg_price
                mv = p.quantity * p_price

                if pos_type == "SHORT":
                    u_pnl = inv - mv
                    p_t_gain = round((p.avg_price - p.target) * p.quantity, 2) if p.target else None
                    p_t_gain_pct = round(((p.avg_price - p.target) / p.avg_price * 100), 2) if (p.target and p.avg_price > 0) else None
                    p_sl_loss = round((p.avg_price - p.stop_loss) * p.quantity, 2) if p.stop_loss else None
                    p_sl_loss_pct = round(((p.avg_price - p.stop_loss) / p.avg_price * 100), 2) if (p.stop_loss and p.avg_price > 0) else None
                else:
                    u_pnl = mv - inv
                    p_t_gain = round((p.target - p.avg_price) * p.quantity, 2) if p.target else None
                    p_t_gain_pct = round(((p.target - p.avg_price) / p.avg_price * 100), 2) if (p.target and p.avg_price > 0) else None
                    p_sl_loss = round((p.stop_loss - p.avg_price) * p.quantity, 2) if p.stop_loss else None
                    p_sl_loss_pct = round(((p.stop_loss - p.avg_price) / p.avg_price * 100), 2) if (p.stop_loss and p.avg_price > 0) else None

                total_market_val += mv
                total_unrealized_pnl += u_pnl

                held_summary_list.append({
                    "id": p.id,
                    "stock": p.stock,
                    "position_type": pos_type,
                    "quantity": p.quantity,
                    "avg_price": round(p.avg_price, 2),
                    "current_price": round(p_price, 2),
                    "invested": round(inv, 2),
                    "market_value": round(mv, 2),
                    "unrealized_pnl": round(u_pnl, 2),
                    "unrealized_pnl_pct": round((u_pnl / inv * 100) if inv > 0 else 0.0, 2),
                    "target": round(p.target, 2) if p.target else None,
                    "target_profit": p_t_gain,
                    "target_profit_pct": p_t_gain_pct,
                    "stop_loss": round(p.stop_loss, 2) if p.stop_loss else None,
                    "stop_loss_amount": p_sl_loss,
                    "stop_loss_pct": p_sl_loss_pct,
                    "entry_time": p.entry_time
                })

            total_portfolio_val = account.cash_balance + total_market_val
            total_pnl = (account.total_net_pnl or 0.0) + total_unrealized_pnl
            total_pnl_pct = (total_pnl / account.initial_capital * 100) if account.initial_capital > 0 else 0.0

            total_closed = len(closed_trades)
            winning = sum(1 for t in closed_trades if (t.net_pnl or t.pnl or 0) > 0)
            win_rate = round((winning / total_closed * 100), 1) if total_closed > 0 else 0.0

            gross_profit = sum(t.pnl for t in closed_trades if (t.pnl or 0) > 0)
            gross_loss = abs(sum(t.pnl for t in closed_trades if (t.pnl or 0) < 0))
            profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else (round(gross_profit, 2) if gross_profit > 0 else 0.0)

            active_syms = [s.strip().upper() for s in (account.active_symbols or "").split(",") if s.strip()]

            return {
                "cash_balance": round(account.cash_balance, 2),
                "initial_capital": round(account.initial_capital, 2),
                "realized_pnl": round(account.total_realized_pnl or 0.0, 2),
                "total_charges": round(account.total_charges or 0.0, 2),
                "net_pnl": round(account.total_net_pnl or (account.total_realized_pnl or 0.0), 2),
                "unrealized_pnl": round(total_unrealized_pnl, 2),
                "total_portfolio_value": round(total_portfolio_val, 2),
                "total_pnl": round(total_pnl, 2),
                "total_pnl_pct": round(total_pnl_pct, 2),
                "position": pos_dict,
                "all_positions": held_summary_list,
                "auto_trade": bool(account.auto_trade),
                "is_stock_enabled": stock.strip().upper() in active_syms,
                "active_symbols": active_syms,
                "total_trades": total_closed,
                "win_rate": win_rate,
                "profit_factor": profit_factor
            }
        finally:
            db.close()

    def get_trade_history(self, limit: int = 50) -> list:
        db = self.Session()
        try:
            trades = db.query(PaperTradeOrder).order_by(PaperTradeOrder.id.desc()).limit(limit).all()
            return [
                {
                    "id": t.id,
                    "time": t.time,
                    "stock": t.stock,
                    "action": t.action,
                    "price": t.price,
                    "quantity": t.quantity,
                    "total_val": round(t.total_val, 2) if t.total_val else 0,
                    "charges": round(t.charges, 2) if t.charges is not None else 0.0,
                    "pnl": round(t.pnl, 2) if t.pnl is not None else 0.0,
                    "net_pnl": round(t.net_pnl if t.net_pnl is not None else t.pnl, 2),
                    "pnl_pct": round(t.pnl_pct, 2) if t.pnl_pct is not None else 0.0,
                    "reason": t.reason
                }
                for t in trades
            ]
        finally:
            db.close()

    def add_funds(self, amount: float) -> dict:
        if amount <= 0:
            return {"success": False, "message": "Amount must be greater than 0"}

        db = self.Session()
        try:
            account = db.query(PaperAccount).filter(PaperAccount.id == 1).first()
            if not account:
                account = PaperAccount(id=1, cash_balance=100000.0, initial_capital=100000.0)
                db.add(account)

            account.cash_balance += amount
            account.initial_capital += amount
            db.commit()
            return {
                "success": True,
                "message": f"Successfully added ₹{amount:,.2f} virtual funds!",
                "new_cash": round(account.cash_balance, 2)
            }
        except Exception as e:
            db.rollback()
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    def reset_account(self, starting_amount: float = 100000.0) -> dict:
        db = self.Session()
        try:
            account = db.query(PaperAccount).filter(PaperAccount.id == 1).first()
            if not account:
                account = PaperAccount(id=1)
                db.add(account)

            account.cash_balance = starting_amount
            account.initial_capital = starting_amount
            account.total_realized_pnl = 0.0
            account.total_charges = 0.0
            account.total_net_pnl = 0.0

            # Clear open positions
            db.query(PaperPosition).delete()
            db.commit()
            return {
                "success": True,
                "message": f"Paper trading account reset to ₹{starting_amount:,.2f}!",
                "cash_balance": starting_amount
            }
        except Exception as e:
            db.rollback()
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    def set_auto_trade(self, enabled: bool) -> dict:
        db = self.Session()
        try:
            account = db.query(PaperAccount).filter(PaperAccount.id == 1).first()
            if account:
                account.auto_trade = 1 if enabled else 0
                db.commit()
            return {"success": True, "auto_trade": enabled}
        finally:
            db.close()

    def is_stock_enabled(self, stock: str) -> bool:
        """Checks if a stock has paper trading explicitly enabled."""
        if not stock:
            return False
        db = self.Session()
        try:
            account = db.query(PaperAccount).filter(PaperAccount.id == 1).first()
            if not account or not account.active_symbols:
                return False
            symbols = [s.strip().upper() for s in account.active_symbols.split(",") if s.strip()]
            return stock.strip().upper() in symbols
        finally:
            db.close()

    def toggle_stock_trading(self, stock: str, enable: bool = None) -> dict:
        """Enables or disables paper trading for a specific stock."""
        if not stock:
            return {"success": False, "message": "Invalid stock symbol"}
        stock = stock.strip().upper()
        db = self.Session()
        try:
            account = db.query(PaperAccount).filter(PaperAccount.id == 1).first()
            if not account:
                return {"success": False, "message": "Account not found"}
            current_syms = [s.strip().upper() for s in (account.active_symbols or "").split(",") if s.strip()]
            if enable is None:
                enable = stock not in current_syms

            if enable:
                if stock not in current_syms:
                    current_syms.append(stock)
            else:
                if stock in current_syms:
                    current_syms.remove(stock)

            account.active_symbols = ",".join(current_syms)
            db.commit()
            return {"success": True, "stock": stock, "enabled": enable, "active_symbols": current_syms}
        except Exception as e:
            db.rollback()
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    def square_off_stock(self, stock: str, current_price: float = None) -> dict:
        """Manually squares off an open position (LONG or SHORT) for a given stock."""
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db = self.Session()
        try:
            position = db.query(PaperPosition).filter(PaperPosition.stock == stock).first()
            if not position or position.quantity <= 0:
                return {"success": False, "message": f"No active open position for {stock}"}

            pos_type = getattr(position, "position_type", "LONG") or "LONG"
            is_short = (pos_type == "SHORT")
            fill_price = current_price if (current_price and current_price > 0) else position.avg_price
            fill_price = apply_slippage(fill_price, is_buy=is_short)
            qty = position.quantity

            if is_short:
                cost_to_cover = qty * fill_price
                initial_val = qty * position.avg_price
                exit_charges = calculate_nse_charges(cost_to_cover, is_buy=True)
                gross_pnl = initial_val - cost_to_cover
                net_pnl = gross_pnl - exit_charges
                pnl_pct = (net_pnl / initial_val * 100) if initial_val > 0 else 0.0
                order_action = "BUY_TO_COVER"
                cash_adjust = initial_val + net_pnl
            else:
                proceeds = qty * fill_price
                invested = qty * position.avg_price
                exit_charges = calculate_nse_charges(proceeds, is_buy=False)
                gross_pnl = proceeds - invested
                net_pnl = gross_pnl - exit_charges
                pnl_pct = (net_pnl / invested * 100) if invested > 0 else 0.0
                order_action = "SELL"
                cash_adjust = proceeds - exit_charges

            account = db.query(PaperAccount).filter(PaperAccount.id == 1).first()
            if account:
                account.cash_balance += cash_adjust
                account.total_realized_pnl = (account.total_realized_pnl or 0.0) + gross_pnl
                account.total_charges = (account.total_charges or 0.0) + exit_charges
                account.total_net_pnl = (account.total_net_pnl or 0.0) + net_pnl

            order = PaperTradeOrder(
                time=now_str,
                stock=stock,
                action=order_action,
                position_type=pos_type,
                price=fill_price,
                quantity=qty,
                total_val=qty * fill_price,
                charges=exit_charges,
                pnl=gross_pnl,
                net_pnl=net_pnl,
                pnl_pct=pnl_pct,
                reason="MANUAL_SQUARE_OFF"
            )
            db.add(order)
            db.delete(position)
            db.commit()
            return {
                "success": True,
                "message": f"Squared off {pos_type} position ({qty} shares of {stock} at ₹{fill_price:,.2f}) | Net P&L: ₹{net_pnl:,.2f}",
                "stock": stock,
                "net_pnl": round(net_pnl, 2)
            }
        except Exception as e:
            db.rollback()
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    def check_exits(self, current_price: float, stock: str = "SBIN", timestamp: str = None) -> list:
        """
        Checks open positions for target price or stop-loss hits for the given stock.
        Works for both LONG and SHORT positions.
        """
        if not current_price or current_price <= 0:
            return []

        now_str = timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        exits = []

        db = self.Session()
        try:
            position = db.query(PaperPosition).filter(PaperPosition.stock == stock).first()
            if not position or position.quantity <= 0:
                return []

            reason = None
            pos_type = getattr(position, "position_type", "LONG") or "LONG"
            is_short = (pos_type == "SHORT")

            if is_short:
                if position.target and current_price <= position.target:
                    reason = "TARGET_HIT"
                elif position.stop_loss and current_price >= position.stop_loss:
                    reason = "STOP_LOSS"
            else:
                if position.target and current_price >= position.target:
                    reason = "TARGET_HIT"
                elif position.stop_loss and current_price <= position.stop_loss:
                    reason = "STOP_LOSS"

            if reason:
                fill_price = apply_slippage(current_price, is_buy=is_short)
                account = db.query(PaperAccount).filter(PaperAccount.id == 1).first()
                qty = position.quantity

                if is_short:
                    cost_to_cover = qty * fill_price
                    initial_val = qty * position.avg_price
                    exit_charges = calculate_nse_charges(cost_to_cover, is_buy=True)
                    gross_pnl = initial_val - cost_to_cover
                    net_pnl = gross_pnl - exit_charges
                    pnl_pct = (net_pnl / initial_val * 100) if initial_val > 0 else 0.0
                    order_action = "BUY_TO_COVER"
                    cash_adjust = initial_val + net_pnl
                else:
                    proceeds = qty * fill_price
                    invested = qty * position.avg_price
                    exit_charges = calculate_nse_charges(proceeds, is_buy=False)
                    gross_pnl = proceeds - invested
                    net_pnl = gross_pnl - exit_charges
                    pnl_pct = (net_pnl / invested * 100) if invested > 0 else 0.0
                    order_action = "SELL"
                    cash_adjust = proceeds - exit_charges

                if account:
                    account.cash_balance += cash_adjust
                    account.total_realized_pnl = (account.total_realized_pnl or 0.0) + gross_pnl
                    account.total_charges = (account.total_charges or 0.0) + exit_charges
                    account.total_net_pnl = (account.total_net_pnl or 0.0) + net_pnl

                order = PaperTradeOrder(
                    time=now_str,
                    stock=position.stock,
                    action=order_action,
                    position_type=pos_type,
                    price=fill_price,
                    quantity=qty,
                    total_val=qty * fill_price,
                    charges=exit_charges,
                    pnl=gross_pnl,
                    net_pnl=net_pnl,
                    pnl_pct=pnl_pct,
                    reason=reason
                )
                db.add(order)
                db.delete(position)
                db.commit()

                exits.append({
                    "action": order_action,
                    "position_type": pos_type,
                    "stock": position.stock,
                    "price": fill_price,
                    "quantity": qty,
                    "gross_pnl": round(gross_pnl, 2),
                    "charges": round(exit_charges, 2),
                    "net_pnl": round(net_pnl, 2),
                    "reason": reason
                })
        except Exception as e:
            db.rollback()
            print(f"🚨 PaperTrader Exit Check Error: {e}")
        finally:
            db.close()

        return exits

    def auto_square_off_intraday(self, current_price: float = None, stock: str = None, timestamp: str = None) -> list:
        """Forces 3:15 PM MIS Intraday Auto Square-Off for all open positions (LONG and SHORT)."""
        now_str = timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        exits = []

        db = self.Session()
        try:
            query = db.query(PaperPosition)
            if stock:
                query = query.filter(PaperPosition.stock == stock)
            positions = query.all()

            for position in positions:
                if position.quantity <= 0:
                    continue
                pos_type = getattr(position, "position_type", "LONG") or "LONG"
                is_short = (pos_type == "SHORT")
                pos_price = current_price if (current_price and current_price > 0 and position.stock == stock) else position.avg_price
                fill_price = apply_slippage(pos_price, is_buy=is_short)
                account = db.query(PaperAccount).filter(PaperAccount.id == 1).first()
                qty = position.quantity

                if is_short:
                    cost_to_cover = qty * fill_price
                    initial_val = qty * position.avg_price
                    exit_charges = calculate_nse_charges(cost_to_cover, is_buy=True)
                    gross_pnl = initial_val - cost_to_cover
                    net_pnl = gross_pnl - exit_charges
                    pnl_pct = (net_pnl / initial_val * 100) if initial_val > 0 else 0.0
                    order_action = "BUY_TO_COVER"
                    cash_adjust = initial_val + net_pnl
                else:
                    proceeds = qty * fill_price
                    invested = qty * position.avg_price
                    exit_charges = calculate_nse_charges(proceeds, is_buy=False)
                    gross_pnl = proceeds - invested
                    net_pnl = gross_pnl - exit_charges
                    pnl_pct = (net_pnl / invested * 100) if invested > 0 else 0.0
                    order_action = "SELL"
                    cash_adjust = proceeds - exit_charges

                if account:
                    account.cash_balance += cash_adjust
                    account.total_realized_pnl = (account.total_realized_pnl or 0.0) + gross_pnl
                    account.total_charges = (account.total_charges or 0.0) + exit_charges
                    account.total_net_pnl = (account.total_net_pnl or 0.0) + net_pnl

                order = PaperTradeOrder(
                    time=now_str,
                    stock=position.stock,
                    action=order_action,
                    position_type=pos_type,
                    price=fill_price,
                    quantity=qty,
                    total_val=qty * fill_price,
                    charges=exit_charges,
                    pnl=gross_pnl,
                    net_pnl=net_pnl,
                    pnl_pct=pnl_pct,
                    reason="AUTO_SQUARE_OFF"
                )
                db.add(order)
                db.delete(position)

                exits.append({
                    "action": order_action,
                    "position_type": pos_type,
                    "stock": position.stock,
                    "price": fill_price,
                    "quantity": qty,
                    "gross_pnl": round(gross_pnl, 2),
                    "charges": round(exit_charges, 2),
                    "net_pnl": round(net_pnl, 2),
                    "reason": "AUTO_SQUARE_OFF"
                })
            db.commit()
        except Exception as e:
            db.rollback()
            print(f"🚨 3:15 PM Square-Off Error: {e}")
        finally:
            db.close()

        return exits

    def execute_signal(self, signal: str, stock: str, current_price: float, target: float = None, timestamp: str = None) -> dict:
        """
        Executes paper trade based on bot's final_signal (BUY / SELL).
        Uses live stock market price, slippage, and charges simulation.
        """
        if not current_price or current_price <= 0 or signal not in ["BUY", "SELL"]:
            return {"status": "SKIPPED", "message": "Invalid signal or price"}

        # Check if paper trading is explicitly enabled for this stock
        if not self.is_stock_enabled(stock):
            return {
                "status": "WATCH_ONLY",
                "message": f"Paper trading is OFF for {stock}. Click 'Start Paper Trading {stock}' to activate."
            }

        now_str = timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        db = self.Session()
        try:
            account = db.query(PaperAccount).filter(PaperAccount.id == 1).first()
            if not account:
                return {"status": "ERROR", "message": "Account not found"}

            if not account.auto_trade:
                return {"status": "SKIPPED", "message": "Auto trade is disabled"}

            position = db.query(PaperPosition).filter(PaperPosition.stock == stock).first()
            pos_type = getattr(position, "position_type", "LONG") if position else None

            if signal == "BUY":
                # 1. If currently holding SHORT, BUY covers the short!
                if position and position.quantity > 0 and pos_type == "SHORT":
                    fill_price = apply_slippage(current_price, is_buy=True)
                    qty = position.quantity
                    cost_to_cover = qty * fill_price
                    initial_val = qty * position.avg_price
                    exit_charges = calculate_nse_charges(cost_to_cover, is_buy=True)
                    gross_pnl = initial_val - cost_to_cover
                    net_pnl = gross_pnl - exit_charges
                    pnl_pct = (net_pnl / initial_val * 100) if initial_val > 0 else 0.0

                    account.cash_balance += (initial_val + net_pnl)
                    account.total_realized_pnl = (account.total_realized_pnl or 0.0) + gross_pnl
                    account.total_charges = (account.total_charges or 0.0) + exit_charges
                    account.total_net_pnl = (account.total_net_pnl or 0.0) + net_pnl

                    order = PaperTradeOrder(
                        time=now_str,
                        stock=stock,
                        action="BUY_TO_COVER",
                        position_type="SHORT",
                        price=fill_price,
                        quantity=qty,
                        total_val=cost_to_cover,
                        charges=exit_charges,
                        pnl=gross_pnl,
                        net_pnl=net_pnl,
                        pnl_pct=pnl_pct,
                        reason="SIGNAL_BUY_COVER"
                    )
                    db.add(order)
                    db.delete(position)
                    db.commit()
                    return {
                        "status": "EXECUTED",
                        "action": "BUY_TO_COVER",
                        "stock": stock,
                        "quantity": qty,
                        "price": fill_price,
                        "net_pnl": round(net_pnl, 2)
                    }

                elif position and position.quantity > 0 and pos_type == "LONG":
                    return {"status": "HOLDING", "message": f"Already holding {position.quantity} shares of {stock} LONG"}

                # 2. If flat, open LONG position
                fill_price = apply_slippage(current_price, is_buy=True)
                max_capital_per_trade = max(account.cash_balance * 0.25, 10000.0)
                alloc_cash = min(account.cash_balance, max_capital_per_trade)

                qty = int(alloc_cash // fill_price)
                if qty < 1:
                    qty = 1 if account.cash_balance >= fill_price else 0
                if qty < 1:
                    return {
                        "status": "INSUFFICIENT_FUNDS",
                        "message": f"Not enough cash (₹{account.cash_balance:,.2f}) to buy 1 share of {stock} at ₹{fill_price}"
                    }

                cost = qty * fill_price
                entry_charges = calculate_nse_charges(cost, is_buy=True)
                total_deduction = cost + entry_charges

                if total_deduction > account.cash_balance:
                    return {"status": "INSUFFICIENT_FUNDS", "message": "Insufficient cash balance"}

                stop_loss = round(fill_price * 0.997, 2) # Tight 0.3% stop-loss
                calc_target = round(target if (target and fill_price < target <= fill_price * 1.008) else fill_price * 1.006, 2) # Tight 0.6% target

                account.cash_balance -= total_deduction
                account.total_charges = (account.total_charges or 0.0) + entry_charges

                new_pos = PaperPosition(
                    stock=stock,
                    quantity=qty,
                    avg_price=fill_price,
                    position_type="LONG",
                    target=calc_target,
                    stop_loss=stop_loss,
                    entry_time=now_str,
                    entry_cost=cost
                )
                db.add(new_pos)

                order = PaperTradeOrder(
                    time=now_str,
                    stock=stock,
                    action="BUY",
                    position_type="LONG",
                    price=fill_price,
                    quantity=qty,
                    total_val=cost,
                    charges=entry_charges,
                    pnl=0.0,
                    net_pnl=0.0,
                    pnl_pct=0.0,
                    reason="SIGNAL_BUY"
                )
                db.add(order)
                db.commit()

                return {
                    "status": "EXECUTED",
                    "action": "BUY",
                    "stock": stock,
                    "quantity": qty,
                    "price": fill_price,
                    "total_cost": round(cost, 2),
                    "charges": entry_charges,
                    "target": calc_target,
                    "stop_loss": stop_loss
                }

            elif signal == "SELL":
                # 1. If currently holding LONG, SELL exits the long!
                if position and position.quantity > 0 and pos_type == "LONG":
                    fill_price = apply_slippage(current_price, is_buy=False)
                    qty = position.quantity
                    proceeds = qty * fill_price
                    invested = qty * position.avg_price

                    exit_charges = calculate_nse_charges(proceeds, is_buy=False)
                    gross_pnl = proceeds - invested
                    net_pnl = gross_pnl - exit_charges
                    pnl_pct = (net_pnl / invested * 100) if invested > 0 else 0.0

                    account.cash_balance += (proceeds - exit_charges)
                    account.total_realized_pnl = (account.total_realized_pnl or 0.0) + gross_pnl
                    account.total_charges = (account.total_charges or 0.0) + exit_charges
                    account.total_net_pnl = (account.total_net_pnl or 0.0) + net_pnl

                    order = PaperTradeOrder(
                        time=now_str,
                        stock=stock,
                        action="SELL",
                        position_type="LONG",
                        price=fill_price,
                        quantity=qty,
                        total_val=proceeds,
                        charges=exit_charges,
                        pnl=gross_pnl,
                        net_pnl=net_pnl,
                        pnl_pct=pnl_pct,
                        reason="SIGNAL_SELL_EXIT"
                    )
                    db.add(order)
                    db.delete(position)
                    db.commit()

                    return {
                        "status": "EXECUTED",
                        "action": "SELL",
                        "stock": stock,
                        "quantity": qty,
                        "price": fill_price,
                        "proceeds": round(proceeds, 2),
                        "charges": exit_charges,
                        "gross_pnl": round(gross_pnl, 2),
                        "net_pnl": round(net_pnl, 2),
                        "pnl_pct": round(pnl_pct, 2)
                    }

                elif position and position.quantity > 0 and pos_type == "SHORT":
                    return {"status": "HOLDING", "message": f"Already holding {position.quantity} shares of {stock} SHORT"}

                # 2. If flat, open SHORT position (reverse trade on breakdown below PDL/VWAP)!
                fill_price = apply_slippage(current_price, is_buy=False)
                max_capital_per_trade = max(account.cash_balance * 0.25, 10000.0)
                alloc_cash = min(account.cash_balance, max_capital_per_trade)

                qty = int(alloc_cash // fill_price)
                if qty < 1:
                    qty = 1 if account.cash_balance >= fill_price else 0
                if qty < 1:
                    return {
                        "status": "INSUFFICIENT_FUNDS",
                        "message": f"Not enough cash (₹{account.cash_balance:,.2f}) for margin to short 1 share of {stock}"
                    }

                cost = qty * fill_price
                entry_charges = calculate_nse_charges(cost, is_buy=False)

                if (cost + entry_charges) > account.cash_balance:
                    return {"status": "INSUFFICIENT_FUNDS", "message": "Insufficient cash balance for short margin"}

                # For SHORT: target is LOWER (-0.6%), stop-loss is HIGHER (+0.3%)
                calc_target = round(target if (target and fill_price * 0.992 <= target < fill_price) else fill_price * 0.994, 2)
                stop_loss = round(fill_price * 1.003, 2)

                account.cash_balance -= entry_charges
                account.total_charges = (account.total_charges or 0.0) + entry_charges

                new_pos = PaperPosition(
                    stock=stock,
                    quantity=qty,
                    avg_price=fill_price,
                    position_type="SHORT",
                    target=calc_target,
                    stop_loss=stop_loss,
                    entry_time=now_str,
                    entry_cost=cost
                )
                db.add(new_pos)

                order = PaperTradeOrder(
                    time=now_str,
                    stock=stock,
                    action="SELL_SHORT",
                    position_type="SHORT",
                    price=fill_price,
                    quantity=qty,
                    total_val=cost,
                    charges=entry_charges,
                    pnl=0.0,
                    net_pnl=0.0,
                    pnl_pct=0.0,
                    reason="SIGNAL_SHORT_BREAKDOWN"
                )
                db.add(order)
                db.commit()

                return {
                    "status": "EXECUTED",
                    "action": "SELL_SHORT",
                    "stock": stock,
                    "quantity": qty,
                    "price": fill_price,
                    "target": calc_target,
                    "stop_loss": stop_loss
                }

        except Exception as e:
            db.rollback()
            return {"status": "ERROR", "message": str(e)}
        finally:
            db.close()

    def manual_order(self, action: str, stock: str, quantity: int, current_price: float) -> dict:
        """Allows direct manual paper order placement with realistic charges."""
        if action not in ["BUY", "SELL"] or quantity <= 0 or current_price <= 0:
            return {"success": False, "message": "Invalid order parameters"}

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        db = self.Session()
        try:
            account = db.query(PaperAccount).filter(PaperAccount.id == 1).first()
            if not account:
                return {"success": False, "message": "Account not initialized"}

            position = db.query(PaperPosition).filter(PaperPosition.stock == stock).first()

            if action == "BUY":
                fill_price = apply_slippage(current_price, is_buy=True)
                cost = quantity * fill_price
                charges = calculate_nse_charges(cost, is_buy=True)
                total_needed = cost + charges

                if total_needed > account.cash_balance:
                    return {"success": False, "message": f"Insufficient paper funds (Need ₹{total_needed:,.2f}, Have ₹{account.cash_balance:,.2f})"}

                account.cash_balance -= total_needed
                account.total_charges = (account.total_charges or 0.0) + charges

                if position:
                    new_qty = position.quantity + quantity
                    new_avg = ((position.quantity * position.avg_price) + cost) / new_qty
                    position.quantity = new_qty
                    position.avg_price = new_avg
                else:
                    target = round(fill_price * 1.006, 2) # Tight 0.6% target
                    stop_loss = round(fill_price * 0.997, 2) # Tight 0.3% stop-loss
                    position = PaperPosition(
                        stock=stock,
                        quantity=quantity,
                        avg_price=fill_price,
                        target=target,
                        stop_loss=stop_loss,
                        entry_time=now_str,
                        entry_cost=cost
                    )
                    db.add(position)

                order = PaperTradeOrder(
                    time=now_str,
                    stock=stock,
                    action="BUY",
                    price=fill_price,
                    quantity=quantity,
                    total_val=cost,
                    charges=charges,
                    pnl=0.0,
                    net_pnl=0.0,
                    pnl_pct=0.0,
                    reason="MANUAL_BUY"
                )
                db.add(order)
                db.commit()
                return {"success": True, "message": f"Bought {quantity} shares of {stock} @ ₹{fill_price} (Fee: ₹{charges})"}

            elif action == "SELL":
                # If holding LONG, exit/reduce long
                if position and position.quantity > 0 and getattr(position, "position_type", "LONG") == "LONG":
                    sell_qty = min(quantity, position.quantity)
                    fill_price = apply_slippage(current_price, is_buy=False)
                    proceeds = sell_qty * fill_price
                    cost_basis = sell_qty * position.avg_price
                    charges = calculate_nse_charges(proceeds, is_buy=False)
                    gross_pnl = proceeds - cost_basis
                    net_pnl = gross_pnl - charges
                    pnl_pct = (net_pnl / cost_basis * 100) if cost_basis > 0 else 0.0

                    account.cash_balance += (proceeds - charges)
                    account.total_realized_pnl = (account.total_realized_pnl or 0.0) + gross_pnl
                    account.total_charges = (account.total_charges or 0.0) + charges
                    account.total_net_pnl = (account.total_net_pnl or 0.0) + net_pnl

                    position.quantity -= sell_qty
                    if position.quantity <= 0:
                        db.delete(position)

                    order = PaperTradeOrder(
                        time=now_str,
                        stock=stock,
                        action="SELL",
                        position_type="LONG",
                        price=fill_price,
                        quantity=sell_qty,
                        total_val=proceeds,
                        charges=charges,
                        pnl=gross_pnl,
                        net_pnl=net_pnl,
                        pnl_pct=pnl_pct,
                        reason="MANUAL_SELL"
                    )
                    db.add(order)
                    db.commit()
                    return {"success": True, "message": f"Sold {sell_qty} shares of {stock} @ ₹{fill_price} (Net P&L: ₹{net_pnl:+,.2f})"}

                # If flat, open SHORT position manually
                fill_price = apply_slippage(current_price, is_buy=False)
                cost = quantity * fill_price
                charges = calculate_nse_charges(cost, is_buy=False)
                total_needed = cost + charges

                if total_needed > account.cash_balance:
                    return {"success": False, "message": f"Insufficient margin to short (Need ₹{total_needed:,.2f})"}

                account.cash_balance -= charges
                account.total_charges = (account.total_charges or 0.0) + charges

                target = round(fill_price * 0.994, 2)
                stop_loss = round(fill_price * 1.003, 2)
                pos = PaperPosition(
                    stock=stock,
                    quantity=quantity,
                    avg_price=fill_price,
                    position_type="SHORT",
                    target=target,
                    stop_loss=stop_loss,
                    entry_time=now_str,
                    entry_cost=cost
                )
                db.add(pos)
                order = PaperTradeOrder(
                    time=now_str,
                    stock=stock,
                    action="SELL_SHORT",
                    position_type="SHORT",
                    price=fill_price,
                    quantity=quantity,
                    total_val=cost,
                    charges=charges,
                    pnl=0.0,
                    net_pnl=0.0,
                    pnl_pct=0.0,
                    reason="MANUAL_SHORT"
                )
                db.add(order)
                db.commit()
                return {"success": True, "message": f"Short sold {quantity} shares of {stock} @ ₹{fill_price} (Target: ₹{target}, SL: ₹{stop_loss})"}

        except Exception as e:
            db.rollback()
            return {"success": False, "message": str(e)}
        finally:
            db.close()
